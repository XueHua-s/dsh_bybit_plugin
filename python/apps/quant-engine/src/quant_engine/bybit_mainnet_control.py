"""Owner-loop authorization and lifecycle for explicitly configured Mainnet trading."""

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from decimal import Decimal
from time import time_ns
from typing import Literal, Protocol

from quant_data.commands import (
    CommandRecord,
    Environment,
    InvalidTransition,
    LedgerConflict,
    OrderCommand,
    OrderType,
)
from quant_data.mainnet_authorization import MainnetAuthorization
from quant_data.mainnet_authorization_contracts import NANOSECONDS, MainnetActivationPreview, MainnetActivationReceipt
from quant_data.mainnet_authorization_evidence import MAINNET_EVIDENCE_MAX_AGE_NS
from quant_data.mainnet_dispatch_ledger import MainnetDispatchLedger
from quant_data.mainnet_emergency import MainnetCancellationPermit, MainnetEmergencyProgress, MainnetEmergencyStore
from quant_data.mainnet_position_exit import MainnetExitPermit, MainnetExitPreview, MainnetPositionExit
from quant_data.mainnet_strategy_store import MainnetStrategyRequest, MainnetStrategyStore
from quant_data.reconciliation_store import ReconciliationRecord
from quant_execution.bybit_mainnet_preflight import BybitMainnetReconciliationReader
from sqlalchemy.orm import Session, sessionmaker

from .bybit_mainnet_emergency import MainnetEmergencyDrain
from .bybit_mainnet_execution import (
    MainnetNativeAuthority,
    MainnetNativeExecution,
    MainnetNativeLease,
    MainnetOrderReceipt,
    native_generation,
)
from .bybit_mainnet_exit import MainnetExitExecution, MainnetExitRuntime, exit_policy_digest, mainnet_exit_limits
from .bybit_mainnet_policy import MainnetControlPolicy
from .bybit_mainnet_strategy import (
    MainnetStrategyChoice,
    MainnetStrategyPlan,
    MainnetStrategyReceipt,
    MainnetStrategyRequestInput,
    project_strategy_receipt,
)
from .bybit_mainnet_target import strategy_command
from .bybit_operator_cancel import CancelRuntime
from .bybit_owner_supervisor import OwnerLifecycle
from .bybit_private_stream import BybitPrivateStream
from .bybit_session import BybitAccountSession


class MainnetOwnedRuntime(MainnetExitRuntime, CancelRuntime, Protocol):
    def start(self) -> None: ...

    async def close(self) -> None: ...


type MainnetRuntimeFactory = Callable[
    [BybitAccountSession, BybitMainnetReconciliationReader, MainnetNativeAuthority, tuple[str, ...]],
    Coroutine[object, object, MainnetOwnedRuntime],
]
type MainnetNativeState = Literal["disabled", "protected", "starting", "connected", "stopping", "failed"]


@dataclass(frozen=True)
class MainnetControlState:
    native_state: MainnetNativeState
    active: bool = False
    expires_at_ns: int | None = None
    market_queue: int | None = None
    execution_event_queue: int | None = None
    acceptance_latency_ms: float | None = None
    emergency: MainnetEmergencyProgress | None = None


class MainnetOwnerControl:
    """Start, protect and retire one native node under the owner's existing account lock."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        session: BybitAccountSession,
        reader: BybitMainnetReconciliationReader,
        stream: BybitPrivateStream,
        policy: MainnetControlPolicy,
        lifecycle: OwnerLifecycle,
        factory: MainnetRuntimeFactory,
        emergency: MainnetEmergencyStore,
    ) -> None:
        self._session = session
        self._reader = reader
        self._stream = stream
        self._policy = policy
        self._lifecycle = lifecycle
        self._factory = factory
        self._authority = MainnetAuthorization(sessions, session.session_id, session.account_ref, policy.limits)
        self._ledger = MainnetDispatchLedger(sessions, self._authority)
        self._strategy_store = MainnetStrategyStore(sessions, session.session_id, session.account_ref)
        self._emergency = emergency
        self._drain = MainnetEmergencyDrain(self._emergency, session, stream, policy.limits.symbols)
        exit_limits = mainnet_exit_limits(policy)
        self._exit = MainnetPositionExit(
            sessions, session.session_id, session.account_ref, policy.limits.symbols, exit_policy_digest(exit_limits)
        )
        self._exit_execution = MainnetExitExecution(
            session, reader, stream, self._exit, exit_limits, policy.limits.symbols
        )
        self._exit_task: asyncio.Task[None] | None = None
        self._opening: asyncio.Task[MainnetOwnedRuntime] | None = None
        self._native: MainnetOwnedRuntime | None = None
        self._native_lease: MainnetNativeLease | None = None
        self._retiring = False
        self._closed = False
        self._order_lock = asyncio.Lock()

    def prepare(self, request_id: str, duration_seconds: int) -> MainnetActivationPreview:
        if not self._transport_ready() or time_ns() + duration_seconds * NANOSECONDS > self._policy.expires_at_ns:
            raise InvalidTransition("mainnet_operator_window_unavailable")
        return self._authority.prepare(request_id, duration_seconds)

    def confirm(self, request_id: str, digest: str, approval_ref: str) -> MainnetActivationReceipt:
        if not self._transport_ready():
            raise InvalidTransition("mainnet_private_evidence_unavailable")
        grant = self._authority.confirm(
            request_id, digest, approved_once_ref=approval_ref, not_after_ns=self._policy.expires_at_ns
        )
        if self._authority.current() != grant:
            raise InvalidTransition("mainnet_approval_superseded")
        return grant

    def stop(self, request_id: str) -> int:
        # Finish the durable fence before reporting acknowledgement. The native
        # queue's transaction reads the same authority before touching Nautilus.
        self._session.require_owner()
        return self._authority.revoke(request_id)

    def emergency_stop(self, request_id: str, approval_ref: str) -> MainnetCancellationPermit:
        self._session.require_owner()
        return self._emergency.arm(request_id, approval_ref, self._policy.expires_at_ns)

    def prepare_exit(
        self,
        request_id: str,
        symbol: str,
        quantity: Decimal,
        price: Decimal,
        *,
        order_type: OrderType = OrderType.LIMIT,
        trigger_price: Decimal | None = None,
    ) -> MainnetExitPreview:
        if not self._transport_ready():
            raise InvalidTransition("Mainnet exit evidence unavailable")
        return self._exit.prepare(
            request_id, symbol, quantity, price, order_type=order_type, trigger_price=trigger_price
        )

    def confirm_exit(self, request_id: str, digest: str, approval_ref: str) -> MainnetExitPermit:
        if not self._transport_ready():
            raise InvalidTransition("Mainnet exit evidence unavailable")
        return self._exit.confirm(request_id, digest, approval_ref, self._policy.expires_at_ns)

    def order(self, request_id: str) -> CommandRecord | None:
        return self._ledger.observe(self._session.session_id, self._session.account_ref, request_id)

    def strategy_plan(self) -> MainnetStrategyPlan:
        account = self._session.snapshot()
        grant = self._authority.current()
        active = isinstance(grant, MainnetActivationReceipt) and time_ns() < grant.expires_at_ns
        choices = [
            MainnetStrategyChoice(
                symbol=symbol,
                strategy_id=strategy,
                strategy_version=version,
                evidence_digest=digest,
            )
            for symbol, strategy, version, digest in self._policy.limits.strategy_roster
            if symbol in self._policy.limits.symbols
        ]
        return MainnetStrategyPlan(
            session_id=self._session.session_id,
            generation=account.generation,
            reconciliation_revision=account.reconciliation_revision,
            grant_active=active,
            grant_digest=grant.preview.digest if active and isinstance(grant, MainnetActivationReceipt) else None,
            choices=choices,
        )

    def strategy_request(self, request: MainnetStrategyRequestInput) -> MainnetStrategyReceipt:
        self._session.require_owner()
        if request.session_id != self._session.session_id:
            raise InvalidTransition("mainnet_strategy_session_mismatch")
        prior = self._strategy_store.get(request.request_id)
        if prior is not None:
            if (
                prior.grant_digest,
                prior.generation,
                prior.proposal_revision,
                prior.symbol,
                prior.strategy_id,
                prior.strategy_version,
                prior.evidence_digest,
                prior.target_exposure,
                prior.cycle_id,
            ) != (
                request.grant_digest,
                request.generation,
                request.reconciliation_revision,
                request.symbol,
                request.strategy_id,
                request.strategy_version,
                request.evidence_digest,
                Decimal(request.target_exposure),
                request.cycle_id,
            ):
                raise LedgerConflict("mainnet_strategy_request_conflict")
            return self._strategy_receipt(prior)
        grant = self._authority.current()
        if not isinstance(grant, MainnetActivationReceipt) or time_ns() >= grant.expires_at_ns:
            raise InvalidTransition("mainnet_strategy_grant_unavailable")
        if request.grant_digest != grant.preview.digest or grant.preview.limits != self._policy.limits:
            raise InvalidTransition("mainnet_strategy_grant_changed")
        account = self._session.snapshot()
        if request.generation != account.generation:
            raise InvalidTransition("mainnet_strategy_generation_changed")
        if request.symbol not in self._policy.limits.symbols:
            raise ValueError("mainnet_strategy_symbol_out_of_scope")
        approved = (request.symbol, request.strategy_id, request.strategy_version, request.evidence_digest)
        if approved not in self._policy.limits.strategy_roster:
            raise InvalidTransition("mainnet_strategy_not_approved")
        row = self._strategy_store.enqueue(
            request.request_id,
            symbol=request.symbol,
            strategy_id=request.strategy_id,
            strategy_version=request.strategy_version,
            evidence_digest=request.evidence_digest,
            target_exposure=Decimal(request.target_exposure),
            cycle_id=request.cycle_id,
            grant_id=str(grant.sequence),
            grant_digest=grant.preview.digest,
            generation=account.generation,
            reconciliation_revision=request.reconciliation_revision,
            expires_at_ns=grant.expires_at_ns,
            bind_latest_reconciliation=True,
        )
        return self._strategy_receipt(row)

    def strategy_receipt(self, request_id: str) -> MainnetStrategyReceipt | None:
        row = self._strategy_store.get(request_id)
        return None if row is None else self._strategy_receipt(row)

    def abandon_missing_strategy(self, request_id: str) -> None:
        self._session.require_owner()
        self._strategy_store.abandon_missing(request_id)

    def state(self) -> MainnetControlState:
        authorized = self._authorization()
        emergency = self._emergency.progress()
        lease = None if authorized is None else authorized[1]
        grant = lease if isinstance(lease, MainnetActivationReceipt) else None
        if self._retiring:
            return MainnetControlState("stopping", emergency=emergency)
        if lease is None:
            return MainnetControlState("protected", emergency=emergency)
        expires_at_ns = None if grant is None else grant.expires_at_ns
        if self._native is None or not self._same_generation(lease):
            return MainnetControlState("starting", expires_at_ns=expires_at_ns, emergency=emergency)
        health = self._native.health()
        return MainnetControlState(
            "starting" if health.state == "connecting" else health.state,
            health.state == "connected" and grant is not None and self._native_lease == grant,
            expires_at_ns,
            health.market_queue,
            health.execution_event_queue,
            health.acceptance_latency_ms,
            emergency,
        )

    async def advance(self, evidence: ReconciliationRecord | None) -> None:
        self._session.require_owner()
        authorized = self._authorization()
        if authorized is None:
            await self._retire()
            return
        authority, lease = authorized
        if self._native is not None:
            if not self._same_generation(lease):
                await self._retire()
            elif self._native.health().state == "failed":
                self._session.protect("mainnet_native_transport_lost")
                await self._retire()
            elif isinstance(lease, MainnetCancellationPermit):
                await self._finish_exit_task()
                self._native_lease = lease
                self._drain.advance(lease, evidence, self._native, lambda: not self._transport_ready())
            elif isinstance(lease, MainnetExitPermit):
                await self._advance_exit(lease, self._native)
            elif self._native_lease != lease:
                await self._retire()
            return
        if self._opening is None:
            self._native_lease = lease
            self._opening = asyncio.create_task(
                self._build_native(authority),
                name="mainnet-native-construction",
            )
            return
        if self._native_lease != lease:
            await self._retire()
            return
        if not self._opening.done():
            return
        task, self._opening = self._opening, None
        try:
            self._native = task.result()
            if self._native.environment is not Environment.MAINNET:
                raise ValueError("mainnet_native_scope_mismatch")
            self._session.require_owner()
            self._native.start()
        except Exception:  # noqa: BLE001 - native diagnostics can carry credentials
            self._session.protect("mainnet_native_start_failed")
            await self._retire()

    async def submit(self, command: OrderCommand) -> MainnetOrderReceipt:
        if self._order_lock.locked():
            raise InvalidTransition("mainnet_order_busy")
        async with self._order_lock:
            # Replay remains an observation even after revocation or recovery.
            if command.account_ref == self._session.account_ref and command.symbol in self._policy.limits.symbols:
                previous = self._ledger.existing(command)
                if previous is not None:
                    return MainnetOrderReceipt("existing", previous)
            native = self._native
            if native is None or not self.state().active:
                raise InvalidTransition("mainnet_order_submission_unavailable")
            execution = MainnetNativeExecution(
                self._session,
                self._ledger,
                self._policy.risk,
                self._policy.limits.symbols,
                native,
                self._stream.health,
                lambda: native is not self._native or not self._transport_ready(),
            )
            return await execution.submit(command, self._reader)

    async def close(self) -> None:
        self._closed = True
        await self._retire()

    async def _build_native(self, authority: MainnetNativeAuthority) -> MainnetOwnedRuntime:
        try:
            return await self._factory(self._session, self._reader, authority, self._policy.limits.symbols)
        finally:
            # Nautilus construction installs kernel signals and a thread pool on its loop.
            self._lifecycle.restore_loop()

    def _transport_ready(self) -> bool:
        self._session.require_owner()
        private = self._stream.health()
        return (
            not self._closed
            and not self._lifecycle.stopping()
            and time_ns() < self._policy.expires_at_ns
            and private.healthy
            and private.queued_events == 0
        )

    async def advance_strategy(self, _evidence: ReconciliationRecord | None) -> None:
        if self._order_lock.locked() or not self.state().active or not self._transport_ready():
            return
        row = self._strategy_store.claim(self._session.snapshot().generation)
        if row is None:
            return
        try:
            if self.order(row.native_request_id) is not None:
                self._strategy_store.finish(row.request_id, "existing", "mainnet_receipt_recovered")
                return
            current, evidence = self._session.observation()
            now = time_ns()
            if (
                evidence is None
                or not evidence.complete
                or current.generation != row.generation
                or evidence.generation != current.generation
                or current.reconciliation_revision != evidence.revision
                or not 0 <= now - evidence.observed_at_ns <= MAINNET_EVIDENCE_MAX_AGE_NS
            ):
                return
            command = self._strategy_command(row, evidence)
            native = self._native
            if native is None:
                raise InvalidTransition("mainnet_native_unavailable")
            dispatch_account, dispatch_evidence = self._session.observation()
            if (
                dispatch_evidence is None
                or not dispatch_evidence.complete
                or (dispatch_account.generation, dispatch_account.reconciliation_revision)
                != (current.generation, evidence.revision)
                or (dispatch_evidence.generation, dispatch_evidence.revision) != (current.generation, evidence.revision)
                or not 0 <= time_ns() - dispatch_evidence.observed_at_ns <= MAINNET_EVIDENCE_MAX_AGE_NS
                or not self._transport_ready()
            ):
                return
            self._strategy_store.record_plan(
                row.request_id,
                command.canonical(),
                dispatch_evidence.revision,
            )
            execution = MainnetNativeExecution(
                self._session,
                self._ledger,
                self._policy.risk,
                self._policy.limits.symbols,
                native,
                self._stream.health,
                lambda: native is not self._native or not self._transport_ready(),
                proposal_scope=(int(row.grant_id), row.generation, dispatch_evidence.revision),
            )
            async with self._order_lock:
                result = await execution.submit(command, self._reader)
            reason = next(iter(result.reasons), None)
            self._strategy_store.finish(row.request_id, result.outcome, reason)
        except (ValueError, RuntimeError, InvalidTransition, LedgerConflict):
            self._strategy_store.finish(row.request_id, "refused", "mainnet_strategy_evidence_unavailable")

    def _strategy_command(self, row: MainnetStrategyRequest, evidence: ReconciliationRecord) -> OrderCommand:
        current_grant = self._authority.current()
        if not isinstance(current_grant, MainnetActivationReceipt) or row.grant_digest != current_grant.preview.digest:
            raise InvalidTransition("mainnet_strategy_grant_changed")
        if self._native is None:
            raise InvalidTransition("mainnet_native_unavailable")
        return strategy_command(row, evidence, self._session.account_ref, self._policy, self._native, time_ns())

    def _strategy_receipt(self, row: MainnetStrategyRequest) -> MainnetStrategyReceipt:
        record = self._ledger.observe(self._session.session_id, self._session.account_ref, row.native_request_id)
        return project_strategy_receipt(
            self._session.session_id,
            row,
            record,
            self._session.snapshot().generation,
            self._authority.current(),
            time_ns(),
        )

    def _authorization(self) -> tuple[MainnetNativeAuthority, MainnetNativeLease] | None:
        if not self._transport_ready():
            return None
        generation = self._stream.health().generation
        for authority in (self._authority, self._emergency, self._exit):
            lease = authority.current()
            if (
                lease is not None
                and native_generation(lease) == generation
                and lease.expires_at_ns <= self._policy.expires_at_ns
            ):
                return authority, lease
        return None

    def _same_generation(self, lease: MainnetNativeLease) -> bool:
        active = self._native_lease
        return active is not None and native_generation(active) == native_generation(lease)

    async def _advance_exit(self, permit: MainnetExitPermit, native: MainnetOwnedRuntime) -> None:
        if self._native_lease != permit or (self._exit_task is not None and self._exit_task.done()):
            await self._finish_exit_task()
        self._native_lease = permit
        if self._exit_task is None and native.health().state == "connected" and self._exit.existing(permit) is None:
            self._exit_task = asyncio.create_task(
                self._exit_execution.run(
                    permit,
                    native,
                    lambda: self._native_lease != permit or self._native is not native or not self._transport_ready(),
                ),
                name="mainnet-native-position-exit",
            )

    async def _finish_exit_task(self) -> None:
        task, self._exit_task = self._exit_task, None
        if task is not None:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    async def _retire(self) -> None:
        native, self._native = self._native, None
        opening, self._opening = self._opening, None
        self._native_lease = None
        self._retiring = native is not None or opening is not None
        try:
            await self._finish_exit_task()
            if opening is not None:
                opening.cancel()
                built = (await asyncio.gather(opening, return_exceptions=True))[0]
                if not isinstance(built, BaseException):
                    native = built
            if native is not None:
                await native.close()
        finally:
            self._retiring = False
