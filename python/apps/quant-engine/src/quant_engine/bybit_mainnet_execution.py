"""Mainnet IOC entry from the account owner, through independent risk and Nautilus."""

import asyncio
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from time import time_ns
from typing import Literal, Protocol

from nautilus_trader.model.enums import TimeInForce
from nautilus_trader.model.orders import LimitOrder
from quant_data.commands import (
    CommandRecord,
    CommandState,
    Environment,
    InvalidTransition,
    LedgerConflict,
    OrderCommand,
    RiskCode,
    fingerprint,
)
from quant_data.mainnet_authorization import MainnetAuthorization
from quant_data.mainnet_authorization_contracts import MainnetActivationReceipt
from quant_data.mainnet_dispatch_ledger import MainnetDispatchLedger, MainnetRiskInput
from quant_data.mainnet_emergency import MainnetCancellationPermit, MainnetEmergencyStore
from quant_data.mainnet_position_exit import MainnetExitPermit, MainnetPositionExit
from quant_data.native_admission_record import NativeRiskRecord
from quant_data.native_position_exit import require_position_exit
from quant_data.reconciliation_contracts import encode_reconciliation_json
from quant_execution.bybit_account import BybitCredentialMaterial
from quant_execution.bybit_mainnet_preflight import BybitMainnetReconciliationReader, MainnetPreflight
from quant_execution.bybit_native_node import NativeBybitRuntime, NativeNodeHealth, build_mainnet_node
from quant_execution.bybit_preflight import BybitRestEndpoint, PreflightStatus, ProfileBinding
from quant_risk.evaluator import evaluate_mainnet
from quant_risk.models import RiskPolicy
from quant_risk.position_exit import PositionExitLimits, evaluate_position_exit
from sqlalchemy.exc import SQLAlchemyError

from .admission import _RISK_CODE_BY_REASON, RiskContextSource, _fingerprint_context, _fingerprint_policy
from .bybit_position_exit_risk import ExitVenueInputs, exit_prices
from .bybit_private_stream import PrivateStreamHealth
from .bybit_risk_estimates import BybitRiskEstimates, NativeMarketSource
from .bybit_session import BybitAccountSession, BybitSessionUnavailable, order_intent
from .native_handoff import NativeOrderSink
from .native_risk_context import bind_native_context

type MainnetNativeAuthority = MainnetAuthorization | MainnetEmergencyStore | MainnetPositionExit
type MainnetNativeLease = MainnetActivationReceipt | MainnetCancellationPermit | MainnetExitPermit


def native_generation(lease: MainnetNativeLease) -> int:
    return lease.generation if isinstance(lease, MainnetCancellationPermit) else lease.preview.generation


class MainnetNativeSink(NativeOrderSink, NativeMarketSource, Protocol):
    @property
    def environment(self) -> Literal[Environment.DEMO, Environment.TESTNET, Environment.MAINNET]: ...

    def health(self) -> NativeNodeHealth: ...

    def require_exit_position(self, command: OrderCommand) -> None: ...


@dataclass(frozen=True)
class MainnetOrderReceipt:
    outcome: Literal["existing", "refused", "handed_off", "uncertain"]
    command: CommandRecord | None
    reasons: tuple[str, ...] = ()


class MainnetNativeExecution:
    """Owned by one Mainnet account loop. Each call uses the latest durable grant."""

    def __init__(
        self,
        session: BybitAccountSession,
        ledger: MainnetDispatchLedger,
        policy: RiskPolicy,
        symbols: tuple[str, ...],
        native: MainnetNativeSink,
        private_health: Callable[[], PrivateStreamHealth],
        stopping: Callable[[], bool],
        *,
        clock_ns: Callable[[], int] = time_ns,
        proposal_scope: tuple[int, int, int] | None = None,
    ) -> None:
        if (
            not BybitRestEndpoint.MAINNET.matches(session.binding())
            or policy.environment != "mainnet"
            or policy.account_id != session.account_ref
            or not symbols
            or native.environment is not Environment.MAINNET
        ):
            raise ValueError("Mainnet execution policy is outside the owner scope")
        self._session = session
        self._ledger = ledger
        self._policy = policy
        self._policy_digest = _fingerprint_policy(policy)
        self._symbols = symbols
        self._native = native
        self._private_health = private_health
        self._stopping = stopping
        self._clock = clock_ns
        self._proposal_scope = proposal_scope

    async def submit(self, command: OrderCommand, reader: BybitMainnetReconciliationReader) -> MainnetOrderReceipt:
        """Read signed current risk references before entering the synchronous native boundary."""
        prior = self._lookup(command)
        if prior is not None:
            return prior
        if command.reduce_only:
            return await self._submit_reduction(command, reader)
        try:
            evidence = await asyncio.to_thread(reader.preflight, self._session.binding(), self._symbols)
            _require_preflight(evidence, self._session.binding(), self._symbols, self._clock())
            risk = await BybitRiskEstimates.acquire(self._session, reader, self._symbols, self._native)
        except BybitSessionUnavailable:
            return MainnetOrderReceipt("refused", None, ("mainnet_risk_reference_unavailable",))
        return self.submit_with_reference(command, risk, preflight=evidence)

    async def _submit_reduction(
        self, command: OrderCommand, reader: BybitMainnetReconciliationReader
    ) -> MainnetOrderReceipt:
        """Verify a reduction against the current signed position and bounded exit costs."""
        try:
            profile = self._session.binding()
            preflight = await asyncio.to_thread(reader.preflight, profile, self._symbols)
            _require_preflight(preflight, profile, self._symbols, self._clock())
            instrument = next((rule for rule in preflight.instrument_rules if rule.symbol == command.symbol), None)
            if instrument is None:
                raise BybitSessionUnavailable("mainnet_reduction_instrument_unavailable")
            fee = await asyncio.to_thread(reader.position_exit_fee, profile, command.symbol)
            source = self._risk_input(command)
            now = source.observed_at_ns
            snapshot = source.book.reconciliation
            require_position_exit(source.book, command, now)
            if not self._live_ready(snapshot.generation, snapshot.revision, source.grant.expires_at_ns):
                return MainnetOrderReceipt("refused", None, ("mainnet_reduction_transport_unavailable",))
            market = self._native.stress_market(command.symbol, now)
            prices, deadline = exit_prices(command, snapshot, market, ExitVenueInputs(instrument, fee, now))
            expires_at_ns = min(deadline, source.grant.expires_at_ns)
            if expires_at_ns <= now:
                raise BybitSessionUnavailable("mainnet_reduction_evidence_stale")
            limits = PositionExitLimits(
                min(self._policy.max_order_notional, source.grant.preview.limits.max_order_notional_usdt),
                self._policy.max_slippage_fraction,
                self._policy.max_spread_fraction,
                self._policy.max_liquidity_participation,
            )
            reasons = evaluate_position_exit(order_intent(command), prices, limits)
            context_digest = fingerprint(
                encode_reconciliation_json(
                    {
                        "command": command.canonical(),
                        "book": source.book.version,
                        "prices": {key: str(value) for key, value in asdict(prices).items()},
                        "preflight_checked_at_ms": preflight.checked_at_ms,
                    },
                    "Mainnet autonomous reduction risk",
                )
            )
            decision = NativeRiskRecord(
                not reasons,
                RiskCode.APPROVED if not reasons else RiskCode.LIMIT,
                source.book.version,
                self._policy_digest,
                context_digest,
                now,
                expires_at_ns,
                max(prices.ask, prices.mark, command.limit_price or prices.ask),
            )
            record = self._ledger.claim(command, source, decision)
            if reasons:
                return MainnetOrderReceipt("refused", record, reasons)
            return self._send(record)
        except (BybitSessionUnavailable, InvalidTransition, ValueError, RuntimeError, SQLAlchemyError):
            return self._lookup(command) or MainnetOrderReceipt(
                "refused", None, ("mainnet_reduction_evidence_unavailable",)
            )

    def submit_with_reference(
        self, command: OrderCommand, risk: RiskContextSource, *, preflight: MainnetPreflight
    ) -> MainnetOrderReceipt:
        """Use owner-provided evidence on the native event loop, including in the sandbox."""
        prior = self._lookup(command)
        if prior is not None:
            return prior
        try:
            _require_preflight(preflight, self._session.binding(), self._symbols, self._clock())
            current = self._risk_input(command)
            candidate, reasons = self._evaluate(command, current, risk, preflight)
            claimed = self._ledger.claim(command, current, candidate)
        except (ValueError, RuntimeError, SQLAlchemyError):
            return self._lookup(command) or MainnetOrderReceipt("refused", None, ("mainnet_admission_unavailable",))
        if not candidate.allowed:
            return MainnetOrderReceipt("refused", claimed, reasons)
        return self._send(claimed)

    def _risk_input(self, command: OrderCommand) -> MainnetRiskInput:
        source = self._ledger.risk_input(command)
        book = source.book.reconciliation
        if self._proposal_scope is not None and self._proposal_scope != (
            source.grant.sequence,
            book.generation,
            book.revision,
        ):
            raise InvalidTransition("mainnet_strategy_evidence_changed")
        return source

    def _lookup(self, command: OrderCommand) -> MainnetOrderReceipt | None:
        if (
            command.environment is not Environment.MAINNET
            or command.account_ref != self._session.account_ref
            or command.symbol not in self._symbols
        ):
            return MainnetOrderReceipt("refused", None, ("mainnet_owner_scope_mismatch",))
        try:
            prior = self._ledger.existing(command)
        except LedgerConflict:
            return MainnetOrderReceipt("refused", None, ("mainnet_request_conflict",))
        except ValueError:
            return MainnetOrderReceipt("refused", None, ("mainnet_order_shape_unsupported",))
        return None if prior is None else MainnetOrderReceipt("existing", prior)

    def _evaluate(
        self, command: OrderCommand, current: MainnetRiskInput, source: RiskContextSource, preflight: MainnetPreflight
    ) -> tuple[NativeRiskRecord, tuple[str, ...]]:
        evidence, grant, now = current.book.reconciliation, current.grant, current.observed_at_ns
        limits = grant.preview.limits
        if (
            evidence.session_id != self._session.session_id
            or tuple(sorted(self._symbols)) != limits.symbols
            or limits.risk_policy_digest != self._policy_digest
            or not self._live_ready(evidence.generation, evidence.revision, grant.expires_at_ns)
        ):
            raise InvalidTransition("Mainnet authorization or transport scope changed")
        context = bind_native_context(source.context_for(command, current.book, now_ns=now), current.book)
        assert command.limit_price is not None
        intent = order_intent(command)
        market = context.market
        instrument = next((rule for rule in preflight.instrument_rules if rule.symbol == command.symbol), None)
        if (
            instrument is None
            or context.snapshot_id != f"{evidence.session_id}:{evidence.generation}:{evidence.revision}"
            or (market.price_tick, market.quantity_step, market.min_quantity, market.min_notional, market.max_quantity)
            != (
                instrument.tick_size,
                instrument.quantity_step,
                instrument.minimum_quantity,
                instrument.minimum_notional_usdt,
                instrument.maximum_limit_quantity,
            )
        ):
            raise InvalidTransition("Mainnet risk and venue facts differ")
        context = replace(context, now_ms=now // 1_000_000)
        policy = replace(
            self._policy,
            max_order_notional=min(self._policy.max_order_notional, limits.max_order_notional_usdt),
            max_account_exposure=min(self._policy.max_account_exposure, limits.max_total_notional_usdt),
        )
        result = evaluate_mainnet(intent, context, policy)
        reasons = result.reasons
        code = RiskCode.APPROVED if result.approved else _RISK_CODE_BY_REASON.get(reasons[0], RiskCode.LIMIT)
        deadline = (
            now + 1
            if result.approved_plan is None
            else min(
                result.approved_plan.expires_at_ms * 1_000_000,
                grant.expires_at_ns,
                (preflight.checked_at_ms + 30_000) * 1_000_000 if preflight.checked_at_ms is not None else now,
            )
        )
        return NativeRiskRecord(
            result.approved,
            code,
            current.book.version,
            self._policy_digest,
            _fingerprint_context(context),
            now,
            deadline,
            max(market.executable_price, intent.price_limit) if result.approved else intent.price_limit,
        ), reasons

    def _live_ready(self, generation: int, _revision: int, before_ns: int) -> bool:
        private = self._private_health()
        health = self._native.health()
        return (
            not self._stopping()
            and private.healthy
            and private.generation == generation
            and private.queued_events == 0
            and health.state == "connected"
            and health.market_queue == 0
            and health.execution_event_queue == 0
            and self._clock() < before_ns
        )

    def _send(self, record: CommandRecord) -> MainnetOrderReceipt:
        attempted = False
        try:
            if record.command.reduce_only:
                self._native.require_exit_position(record.command)
            order = self._native.prepare(record, self._clock())
            if (
                not isinstance(order, LimitOrder)
                or order.client_order_id.value != record.native_client_order_id
                or order.time_in_force is not TimeInForce.IOC
                or order.is_reduce_only != record.command.reduce_only
                or order.quantity.as_decimal() != record.command.quantity
                or order.price.as_decimal() != record.command.limit_price
            ):
                raise InvalidTransition("Mainnet native order identity differs")

            def enqueue() -> None:
                nonlocal attempted
                if record.command.reduce_only:
                    self._native.require_exit_position(record.command)
                self._session.require_owner()
                attempted = True
                self._native.send(order)

            with self._session.execution_window():
                result = self._ledger.handoff(record.id, self._live_ready, enqueue)
            if result.state is not CommandState.RECONCILIATION_REQUIRED:
                return MainnetOrderReceipt("handed_off", result)
            return MainnetOrderReceipt("uncertain", result, ("mainnet_reconciliation_required",))
        except (ValueError, TypeError, RuntimeError, SQLAlchemyError):
            if not attempted:
                retired = self._ledger.discard_unsent(record.id)
                return MainnetOrderReceipt("refused", retired, ("mainnet_final_fence_closed",))
            self._session.protect("mainnet_enqueue_uncertain")
            return MainnetOrderReceipt("uncertain", record, ("mainnet_reconciliation_required",))


async def build_verified_mainnet_runtime(
    session: BybitAccountSession,
    reader: BybitMainnetReconciliationReader,
    authority: MainnetNativeAuthority,
    symbols: tuple[str, ...],
    *,
    proxy_url: str | None = None,
) -> NativeBybitRuntime:
    """Construct the native node only while a scoped Mainnet authority is active."""
    lease = await asyncio.to_thread(authority.current)
    if (
        lease is None
        or (
            isinstance(lease, MainnetActivationReceipt)
            and (
                lease.preview.session_id != session.session_id or lease.preview.limits.symbols != tuple(sorted(symbols))
            )
        )
        or (
            isinstance(lease, MainnetExitPermit)
            and (lease.preview.session_id != session.session_id or lease.preview.command.symbol not in symbols)
        )
    ):
        raise BybitSessionUnavailable("mainnet_native_authority_missing")
    profile = session.binding()
    preflight = await asyncio.to_thread(reader.preflight, profile, symbols)
    _require_preflight(
        preflight, profile, symbols, time_ns(), protection_only=not isinstance(lease, MainnetActivationReceipt)
    )
    credential = await asyncio.to_thread(reader.verified_stream_credential, profile)
    if await asyncio.to_thread(authority.current) != lease:
        raise BybitSessionUnavailable("mainnet_native_authority_changed")
    node, strategy = build_mainnet_node(
        profile,
        BybitCredentialMaterial(credential.api_key, credential.api_secret.decode("ascii")),
        symbols,
        loop=asyncio.get_running_loop(),
        proxy_url=proxy_url,
    )
    return NativeBybitRuntime(node, strategy)


def _require_preflight(
    evidence: MainnetPreflight,
    profile: ProfileBinding,
    symbols: tuple[str, ...],
    now_ns: int,
    *,
    protection_only: bool = False,
) -> None:
    accepted = (
        evidence.verified_for_protection
        if protection_only
        else (evidence.status is PreflightStatus.ELIGIBLE_FOR_RECONCILIATION)
    )
    if (
        not accepted
        or evidence.profile_ref != profile.profile_ref
        or evidence.checked_at_ms is None
        or not 0 <= now_ns // 1_000_000 - evidence.checked_at_ms <= 30_000
        or tuple(sorted(rule.symbol for rule in evidence.instrument_rules)) != tuple(sorted(symbols))
    ):
        raise BybitSessionUnavailable("mainnet_preflight_unavailable")
