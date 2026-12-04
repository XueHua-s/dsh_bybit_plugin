"""Durable Mainnet emergency stop and one-time cancellation handoff."""

from collections.abc import Callable
from dataclasses import dataclass
from time import time_ns

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .commands import CommandState, InvalidTransition, LedgerConflict, identifier
from .mainnet_authorization_contracts import NANOSECONDS, counter
from .mainnet_authorization_events import (
    approval_digest,
    lock_mainnet_account,
    record_revocation,
    require_unused_approval,
)
from .mainnet_authorization_evidence import mainnet_managed_commands, unmanaged_order_count
from .mainnet_authorization_models import MainnetAuthorizationEvent, MainnetEmergencyApproval
from .models import AccountSession, EmergencyEvent, ExecutionCommand, ReconciliationSnapshot
from .native_cancel import NativeCancelTarget, native_cancel_target, record_cancel_claim
from .native_entry_control import expire_unclaimed_entries, protect_entry
from .reconciliation_contracts import ReconciliationEnvironment
from .reconciliation_store import ReconciliationStore

_OPEN = (CommandState.ACCEPTED.value, CommandState.PARTIALLY_FILLED.value)
_PENDING = (
    *_OPEN,
    CommandState.DISPATCHING.value,
    CommandState.RECONCILIATION_REQUIRED.value,
    CommandState.READY.value,
)
_CANCEL_WINDOW_NS = 120 * NANOSECONDS


@dataclass(frozen=True)
class MainnetCancellationPermit:
    sequence: int
    generation: int
    expires_at_ns: int


@dataclass(frozen=True)
class MainnetEmergencyProgress:
    sequence: int
    permit_active: bool
    pending_orders: int
    claimed_pending: int
    claimed_settled: int
    outside_orders: int | None


class MainnetEmergencyStore:
    """Keep the entry fence durable and restrict cancellation to the same original commands."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        session_id: str,
        account_ref: str,
        *,
        clock_ns: Callable[[], int] = time_ns,
    ) -> None:
        self._sessions = sessions
        self._session_id = identifier(session_id, "session")
        self._account_ref = identifier(account_ref, "account")
        self._clock = clock_ns

    def arm(self, request_id: str, approval_ref: str, launcher_expires_at_ns: int) -> MainnetCancellationPermit:
        proof = approval_digest(approval_ref)
        with self._sessions.begin() as session:
            account = self._lock(session)
            now = counter(self._clock())
            event, created = record_revocation(session, account, request_id, now)
            if not created:
                prior = session.get(MainnetEmergencyApproval, event.sequence)
                if prior is None or prior.approval_digest != proof:
                    raise LedgerConflict("Mainnet emergency request already used")
                return _permit(event, prior)
            require_unused_approval(session, proof)
            expires_at_ns = max(now, min(counter(launcher_expires_at_ns), counter(now + _CANCEL_WINDOW_NS)))
            approval = MainnetEmergencyApproval(
                revocation_sequence=event.sequence, approval_digest=proof, expires_at_ns=expires_at_ns
            )
            session.add(approval)
            protect_entry(session, account, now, "mainnet_emergency_stop")
            expire_unclaimed_entries(session, account, now)
            return _permit(event, approval)

    def current(self) -> MainnetCancellationPermit | None:
        with self._sessions() as session:
            account = self._account(session)
            now = counter(self._clock())
            active = _active_permit(session, account, now)
            if active is None:
                return None
            event = session.get(MainnetAuthorizationEvent, active.sequence)
            snapshot = _snapshot(session, account, now)
            if event is None or snapshot is None or snapshot.observed_at_ns < event.occurred_at_ns:
                return None
            # Give a sent cancellation time to settle before retiring its transport.
            open_order = session.scalar(
                mainnet_managed_commands(account).where(ExecutionCommand.state.in_(_OPEN)).limit(1)
            )
            return active if open_order is not None else None

    def progress(self) -> MainnetEmergencyProgress | None:
        with self._sessions() as session:
            account = self._account(session)
            event = _latest_emergency(session, account)
            if event is None:
                return None
            now = counter(self._clock())
            snapshot = _snapshot(session, account, now)
            pending = list(
                session.scalars(mainnet_managed_commands(account).where(ExecutionCommand.state.in_(_PENDING)))
            )
            claims = self._claimed_ids(session, event.sequence)
            claimed_pending = sum(row.id in claims for row in pending)
            return MainnetEmergencyProgress(
                event.sequence,
                _active_permit(session, account, now) is not None,
                len(pending),
                claimed_pending,
                len(claims) - claimed_pending,
                None if snapshot is None else unmanaged_order_count(session, account, snapshot),
            )

    def targets(self, permit: MainnetCancellationPermit) -> tuple[str, ...]:
        with self._sessions() as session:
            account = self._account(session)
            return self._unclaimed_open(session, account, permit)

    def cancel(
        self,
        permit: MainnetCancellationPermit,
        command_id: str,
        generation: int,
        revision: int,
        verify: Callable[[NativeCancelTarget], None],
        send: Callable[[NativeCancelTarget], None],
        transport_ready: Callable[[], bool],
    ) -> bool:
        """Persist a claim before enqueuing once under the same authority fence as entry."""
        with self._sessions.begin() as session:
            account = self._lock(session)
            now = counter(self._clock())
            target = self._target(session, account, permit, command_id, generation, revision, now)
            if command_id in self._claimed_ids(session, permit.sequence):
                return False
            if not transport_ready():
                raise InvalidTransition("Mainnet cancellation transport changed")
            verify(target)
            record_cancel_claim(session, account, _claim_id(permit.sequence, command_id), command_id, now)
        with self._sessions.begin() as session:
            account = self._lock(session)
            now = counter(self._clock())
            if (
                target != self._target(session, account, permit, command_id, generation, revision, now)
                or not transport_ready()
            ):
                raise InvalidTransition("Mainnet cancellation handoff scope changed")
            send(target)
        return True

    def _target(
        self,
        session: Session,
        account: AccountSession,
        permit: MainnetCancellationPermit,
        command_id: str,
        generation: int,
        revision: int,
        now: int,
    ) -> NativeCancelTarget:
        if (
            _active_permit(session, account, now) != permit
            or session.scalar(
                mainnet_managed_commands(account)
                .where(ExecutionCommand.id == command_id)
                .with_only_columns(ExecutionCommand.id)
            )
            is None
        ):
            raise InvalidTransition("Mainnet cancellation authority changed")
        snapshot = _snapshot(session, account, now)
        event = session.get(MainnetAuthorizationEvent, permit.sequence)
        if event is None or snapshot is None or snapshot.observed_at_ns < event.occurred_at_ns:
            raise InvalidTransition("Mainnet post-stop reconciliation required")
        return native_cancel_target(
            session, account, command_id, generation, revision, now, environment=ReconciliationEnvironment.MAINNET
        )

    def _unclaimed_open(
        self, session: Session, account: AccountSession, permit: MainnetCancellationPermit
    ) -> tuple[str, ...]:
        claimed = self._claimed_ids(session, permit.sequence)
        ids = session.scalars(
            mainnet_managed_commands(account)
            .where(ExecutionCommand.state.in_(_OPEN))
            .with_only_columns(ExecutionCommand.id)
            .order_by(ExecutionCommand.id)
        )
        return tuple(command_id for command_id in ids if command_id not in claimed)

    def _claimed_ids(self, session: Session, sequence: int) -> set[str]:
        return {
            command_id
            for command_id in session.scalars(
                select(EmergencyEvent.command_id).where(
                    EmergencyEvent.session_id == self._session_id,
                    EmergencyEvent.state == "cancel_open",
                    EmergencyEvent.event_id.startswith(_claim_id(sequence, "")),
                )
            )
            if command_id is not None
        }

    def _account(self, session: Session) -> AccountSession:
        account = session.get(AccountSession, self._session_id)
        if account is None or (account.environment, account.account_ref, account.category) != (
            "mainnet",
            self._account_ref,
            "linear",
        ):
            raise InvalidTransition("Mainnet emergency account unavailable")
        return account

    def _lock(self, session: Session) -> AccountSession:
        return lock_mainnet_account(session, self._session_id, self._account_ref)


def require_emergency_resolved(session: Session, account: AccountSession, snapshot: ReconciliationSnapshot) -> None:
    """A fresh activation may lift a Mainnet stop once every live order is accounted for."""
    event = _latest_emergency(session, account)
    if event is None:
        return
    if (
        snapshot.observed_at_ns < event.occurred_at_ns
        or session.scalar(mainnet_managed_commands(account).where(ExecutionCommand.state.in_(_PENDING)).limit(1))
        is not None
    ):
        raise InvalidTransition("Mainnet emergency orders still require reconciliation")


def _latest_emergency(session: Session, account: AccountSession) -> MainnetAuthorizationEvent | None:
    grant = session.scalar(
        select(MainnetAuthorizationEvent.sequence)
        .where(MainnetAuthorizationEvent.session_id == account.id, MainnetAuthorizationEvent.kind == "grant")
        .order_by(MainnetAuthorizationEvent.sequence.desc())
        .limit(1)
    )
    return session.scalar(
        select(MainnetAuthorizationEvent)
        .join(
            MainnetEmergencyApproval, MainnetEmergencyApproval.revocation_sequence == MainnetAuthorizationEvent.sequence
        )
        .where(
            MainnetAuthorizationEvent.session_id == account.id,
            MainnetAuthorizationEvent.sequence > (grant or 0),
        )
        .order_by(MainnetAuthorizationEvent.sequence.desc())
        .limit(1)
    )


def _active_permit(session: Session, account: AccountSession, now: int) -> MainnetCancellationPermit | None:
    event = session.scalar(
        select(MainnetAuthorizationEvent)
        .where(
            MainnetAuthorizationEvent.session_id == account.id,
            MainnetAuthorizationEvent.generation == account.generation,
            MainnetAuthorizationEvent.kind.in_(("revoke", "grant", "invalidate")),
        )
        .order_by(MainnetAuthorizationEvent.sequence.desc())
        .limit(1)
    )
    approval = None if event is None else session.get(MainnetEmergencyApproval, event.sequence)
    if (
        event is None
        or approval is None
        or not account.protected
        or not event.occurred_at_ns <= now < approval.expires_at_ns
    ):
        return None
    return _permit(event, approval)


def _permit(event: MainnetAuthorizationEvent, approval: MainnetEmergencyApproval) -> MainnetCancellationPermit:
    return MainnetCancellationPermit(event.sequence, event.generation, approval.expires_at_ns)


def _claim_id(sequence: int, command_id: str) -> str:
    return f"mainnet:cancel:{sequence}:{command_id}"


def _snapshot(session: Session, account: AccountSession, now: int) -> ReconciliationSnapshot | None:
    try:
        return ReconciliationStore.require_current_snapshot(
            session,
            account.id,
            account.generation,
            account.reconciliation_revision,
            now,
            environment=ReconciliationEnvironment.MAINNET,
        )
    except ValueError:
        return None
