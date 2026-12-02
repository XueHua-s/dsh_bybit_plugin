"""Protected owner-loop execution for one operator-approved position exit."""

import asyncio
import json
from collections.abc import Callable
from contextlib import nullcontext
from dataclasses import asdict, dataclass
from decimal import Decimal
from time import time_ns
from typing import Literal, Protocol

from quant_data.commands import Environment, LedgerConflict, OrderCommand, OrderType, RiskCode, Side, fingerprint
from quant_data.ledger import CommandLedger
from quant_data.native_entry_control import EntryControlState
from quant_data.native_position_exit import require_position_exit
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_http_provider import BybitDemoReconciliationReader, BybitReadOnlyProvider
from quant_execution.bybit_native_market import NativeStressMarket, wait_for_stress_market
from quant_execution.bybit_preflight import ProfileBinding, require_testnet_trade_key
from quant_execution.bybit_projection import InstrumentEvidence
from quant_risk.position_exit import PositionExitLimits, evaluate_position_exit

from .admission import NativeDispatchClaim
from .bybit_entry_gate import BybitEntryGate, EntryWindow
from .bybit_operator_frame import OperatorReceipt, decimal_string, parse_operator_frame
from .bybit_operator_order import OrderRuntime
from .bybit_position_exit_risk import ExitVenueInputs, exit_prices
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitAccountSession, order_intent
from .native_handoff import NativeHandoff

_MS = 1_000_000
_LIMIT_FIELDS = {"max_notional", "max_slippage_fraction", "max_spread_fraction", "max_liquidity_participation"}
_FIELDS = {"action", "request_id", "symbol", "position_side", "position_quantity", "limit_price"} | _LIMIT_FIELDS


class ExitRuntime(OrderRuntime, Protocol):
    def require_exit_position(self, command: OrderCommand) -> None: ...


@dataclass(frozen=True)
class OperatorExit:
    command: OrderCommand
    expires_at_ns: int
    limits: PositionExitLimits
    demo_fee_ceiling: Decimal | None = None

    @classmethod
    def parse(
        cls,
        frame: bytes,
        *,
        session_id: str,
        account_ref: str,
        profile_ref: str,
        symbols: tuple[str, ...],
        environment: Literal["demo", "testnet"] = "testnet",
    ) -> "OperatorExit":
        fields = _FIELDS | {"taker_fee_ceiling"} if environment == "demo" else _FIELDS
        data, expires = parse_operator_frame(
            frame,
            fields,
            session_id=session_id,
            account_ref=account_ref,
            profile_ref=profile_ref,
            optional=frozenset({"quantity", "trigger_price"}),
            environment=environment,
        )
        action = data["action"]
        has_trigger = "trigger_price" in data
        if action in ("stop_loss", "take_profit"):
            if not has_trigger or "quantity" not in data:
                raise ValueError("operator_conditional_exit_scope")
            order_type = OrderType.STOP_LIMIT if action == "stop_loss" else OrderType.LIMIT_IF_TOUCHED
        elif not has_trigger and action == ("reduce_only" if "quantity" in data else "close_position"):
            order_type = OrderType.LIMIT
        else:
            raise ValueError("operator_exit_action_scope")
        symbol, request, side = data["symbol"], data["request_id"], data["position_side"]
        if (
            not isinstance(symbol, str)
            or symbol not in symbols
            or not isinstance(request, str)
            or side not in ("long", "short")
        ):
            raise ValueError("operator_exit_scope")
        expected = decimal_string(data["position_quantity"])
        quantity = decimal_string(data["quantity"]) if "quantity" in data else expected
        if action == "reduce_only" and quantity >= expected:
            raise ValueError("operator_reduce_requires_partial_quantity")
        command = OrderCommand(
            Environment(environment),
            account_ref,
            request,
            symbol,
            Side.SELL if side == "long" else Side.BUY,
            order_type,
            quantity,
            decimal_string(data["limit_price"]),
            reduce_only=True,
            immediate_or_cancel=order_type is OrderType.LIMIT,
            expected_position_quantity=expected,
            trigger_price=decimal_string(data["trigger_price"]) if has_trigger else None,
        )
        fee = decimal_string(data["taker_fee_ceiling"]) if environment == "demo" else None
        if fee is not None and not 0 < fee < 1:
            raise ValueError("operator_demo_exit_fee_ceiling_invalid")
        return cls(
            command,
            expires,
            PositionExitLimits(
                max_notional=decimal_string(data["max_notional"]),
                max_slippage_fraction=decimal_string(data["max_slippage_fraction"]),
                max_spread_fraction=decimal_string(data["max_spread_fraction"]),
                max_liquidity_participation=decimal_string(data["max_liquidity_participation"]),
            ),
            fee,
        )


class OperatorExitExecution:
    status_field = "operator_exit"

    def __init__(
        self,
        action: OperatorExit,
        session: BybitAccountSession,
        ledger: CommandLedger,
        *,
        entry_guard: tuple[BybitEntryGate, EntryControlState] | None = None,
        validate_target: Callable[[ReconciliationRecord, NativeStressMarket, int], None] | None = None,
    ) -> None:
        if (
            action.command.environment.value != session.binding().environment
            or action.command.account_ref != session.account_ref
        ):
            raise ValueError("operator_exit_environment_or_account_mismatch")
        self._action = action
        self._session = session
        self._ledger = ledger
        self._entry_guard = entry_guard
        self._validate_target = validate_target

    def prior_receipt(self, symbols: tuple[str, ...], *, stopping: Callable[[], bool]) -> OperatorReceipt | None:
        action = self._action
        try:
            prior = self._ledger.find(action.command)
        except LedgerConflict:
            return OperatorReceipt("refused", ("operator_exit_request_conflict",))
        if prior is not None:
            return OperatorReceipt("existing", command_id=prior.id)
        if action.command.symbol not in symbols or stopping() or time_ns() >= action.expires_at_ns:
            return OperatorReceipt("refused", ("operator_exit_authority_unavailable",))
        return None

    async def attempt(
        self,
        snapshot: ReconciliationRecord | None,
        stream: BybitPrivateStream,
        native: ExitRuntime,
        provider: BybitReadOnlyProvider | BybitDemoReconciliationReader,
        symbols: tuple[str, ...],
        *,
        stopping: Callable[[], bool],
    ) -> OperatorReceipt | None:
        action = self._action
        command = action.command
        receipt = self.prior_receipt(symbols, stopping=stopping)
        if receipt is not None:
            return receipt
        if not _ready(snapshot, stream, native):
            return None
        generation = stream.health().generation
        try:
            inputs, current = await asyncio.gather(
                asyncio.to_thread(_venue_inputs, self._session.binding(), provider, action),
                stream.reconcile(),
                return_exceptions=True,
            )
            if isinstance(inputs, BaseException):
                raise inputs
            if isinstance(current, BaseException):
                raise current
            market = await wait_for_stress_market(
                lambda now: native.stress_market(command.symbol, now),
                expires_at_ns=action.expires_at_ns,
                stopping=stopping,
            )
            if market is None:
                return None
            if (
                generation != current.generation
                or not _ready(current, stream, native)
                or stopping()
                or time_ns() >= action.expires_at_ns
            ):
                return OperatorReceipt("refused", ("operator_exit_evidence_changed",))
            native.require_exit_position(command)
            scope = (
                nullcontext()
                if self._entry_guard is None
                else self._entry_guard[0].opening_window(self._entry_guard[1])
            )
            with self._session.execution_window(), scope as window:
                return self._dispatch(current, native, inputs, window)
        except (ValueError, RuntimeError):
            record = self._ledger.find(command)
            if record is not None:
                return OperatorReceipt("reconciliation_pending", ("operator_exit_dispatch_unconfirmed",), record.id)
            return OperatorReceipt("refused", ("operator_exit_evidence_unavailable",))

    def _dispatch(
        self,
        current: ReconciliationRecord,
        native: ExitRuntime,
        inputs: ExitVenueInputs,
        window: EntryWindow | None,
    ) -> OperatorReceipt:
        action = self._action
        command = action.command
        now = time_ns()
        market = native.stress_market(command.symbol, now)
        if self._validate_target is not None:
            self._validate_target(current, market, now)
        prices, expires = exit_prices(command, current, market, inputs)
        expires = min(expires, action.expires_at_ns)
        if expires <= now:
            raise ValueError("operator_exit_evidence_stale")
        book = self._ledger.native_risk_book(
            current.session_id,
            command.account_ref,
            current.generation,
            current.revision,
            now,
            position_exit=True,
            environment=command.environment,
        )
        require_position_exit(book, command, now)
        intent = order_intent(command)
        reasons = evaluate_position_exit(intent, prices, action.limits, trigger_price=command.trigger_price)
        try:
            record = self._ledger.admit_native(
                command,
                current.session_id,
                current.generation,
                current.revision,
                not reasons,
                RiskCode.LIMIT if reasons else RiskCode.APPROVED,
                risk_book_version=book.version,
                policy_fingerprint=_digest(asdict(action.limits)),
                context_fingerprint=_digest({"book": book.version, "inputs": asdict(inputs), "market": asdict(market)}),
                evaluated_at_ns=now,
                expires_at_ns=expires,
                reservation_price=max(
                    prices.ask, prices.mark, intent.price_limit, command.trigger_price or intent.price_limit
                ),
            )
            if reasons:
                return OperatorReceipt("risk_rejected", reasons, record.id)
            won, record = self._ledger.claim_native_dispatch(
                record.id, current.session_id, current.generation, current.revision, time_ns()
            )
            if not won:
                raise RuntimeError("operator_exit_dispatch_unavailable")
            claim = NativeDispatchClaim(
                record.id, record.native_client_order_id, current.generation, current.revision, expires
            )
            NativeHandoff(self._session, self._ledger, native).submit(claim, window)
            return OperatorReceipt("handed_off", command_id=record.id)
        finally:
            self._session.protect("operator_exit_window_closed")


def _venue_inputs(
    binding: ProfileBinding, provider: BybitReadOnlyProvider | BybitDemoReconciliationReader, action: OperatorExit
) -> ExitVenueInputs:
    symbol = action.command.symbol
    demo = isinstance(provider, BybitDemoReconciliationReader)
    if demo:
        provider.verified_trade_credential(binding)
    else:
        require_testnet_trade_key(binding, provider, time_ns() // _MS)
    now = time_ns()
    fee = (
        provider.position_exit_fee(binding, symbol, taker_fee_ceiling=action.demo_fee_ceiling)
        if demo
        else provider.position_exit_fee(binding, symbol)
    )
    instrument = InstrumentEvidence.parse(
        provider.get_linear_instrument_evidence(binding, symbol, 5, require_active=demo), symbol
    )
    return ExitVenueInputs(instrument, fee, now)


def _ready(snapshot: ReconciliationRecord | None, stream: BybitPrivateStream, native: ExitRuntime) -> bool:
    private, node = stream.health(), native.health()
    return (
        snapshot is not None
        and snapshot.complete
        and snapshot.generation == private.generation
        and private.healthy
        and private.queued_events == 0
        and node.state == "connected"
        and node.market_queue == 0
        and node.execution_event_queue == 0
    )


def _digest(value: object) -> str:
    return fingerprint(json.dumps(value, sort_keys=True, default=str))
