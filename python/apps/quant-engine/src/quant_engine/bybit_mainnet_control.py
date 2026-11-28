"""Owner-loop authorization and lifecycle for explicitly configured Mainnet trading."""

import asyncio
from collections.abc import Callable, Coroutine
from dataclasses import dataclass
from decimal import Decimal
from time import time_ns
from typing import Literal, Protocol

from quant_data.commands import CommandRecord, Environment, InvalidTransition, OrderCommand, OrderType
from quant_data.mainnet_authorization import MainnetAuthorization
from quant_data.mainnet_authorization_contracts import NANOSECONDS, MainnetActivationPreview, MainnetActivationReceipt
from quant_data.mainnet_dispatch_ledger import MainnetDispatchLedger
from quant_data.mainnet_emergency import MainnetCancellationPermit, MainnetEmergencyProgress, MainnetEmergencyStore
from quant_data.mainnet_position_exit import MainnetExitPermit, MainnetExitPreview, MainnetPositionExit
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
