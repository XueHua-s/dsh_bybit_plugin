"""Persist account-wide Testnet entry control in the emergency journal."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Literal, cast

from sqlalchemy import Select, func, select, update
from sqlalchemy.orm import Session, sessionmaker

from .commands import (
    CommandRecord,
    CommandState,
    EmergencyState,
    Environment,
    InvalidTransition,
    LedgerConflict,
    fingerprint,
    identifier,
)
from .ledger import _record, _transition_in_session
from .models import (
    AccountSession,
    CommandEvent,
    EmergencyEvent,
    ExecutionCommand,
    ExecutionReservation,
    NativeAdmissionDecision,
)
from .models import EmergencyState as EmergencyStateRow

type EntryMode = Literal["freeze", "stop", "open"]
_PREFIX = "operator:entry:"
_PENDING = (
    CommandState.READY.value,
    CommandState.DISPATCHING.value,
    CommandState.RECONCILIATION_REQUIRED.value,
    CommandState.ACCEPTED.value,
    CommandState.PARTIALLY_FILLED.value,
)


@dataclass(frozen=True)
class EntryControlState:
    mode: EntryMode
    revision: int
    changed_at_ns: int

    @property
    def frozen(self) -> bool:
        return self.mode != "open"


@dataclass(frozen=True)
class EntryControlReceipt:
    applied_revision: int
    state: EntryControlState


class NativeEntryControl:
    """One explicit Testnet account binding. Default permission still requires native readiness."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        session_id: str,
        account_ref: str,
        *,
        environment: Environment = Environment.TESTNET,
    ) -> None:
        if environment not in (Environment.DEMO, Environment.TESTNET):
            raise ValueError("entry control environment invalid")
        self._sessions = sessions
        self._environment = environment
        self._session_id = identifier(session_id, "session")
        self._account_ref = identifier(account_ref, "account")

    def with_sessions(self, sessions: sessionmaker[Session]) -> NativeEntryControl:
        return NativeEntryControl(sessions, self._session_id, self._account_ref, environment=self._environment)

    def state(self) -> EntryControlState:
        with self._sessions() as session:
            self._account(session)
            return read_entry_control(session, self._session_id)

    def pending(self, control: EntryControlState) -> tuple[CommandRecord, ...]:
        """Read tracked orders admitted before this stop. External orders have no control authority."""
        if control.mode != "stop":
            return ()
        with self._sessions() as session:
            account = self._account(session)
            return tuple(_record(row) for row in session.scalars(_pending_orders(account, control.changed_at_ns)))

    def change(
        self, mode: EntryMode, request_id: str, now_ns: int, *, expected_revision: int | None = None
    ) -> EntryControlReceipt:
        identifier(request_id, "request")
        if mode not in ("freeze", "stop", "open") or type(now_ns) is not int or now_ns <= 0:
            raise ValueError("invalid entry control")
        if (mode == "open" and (type(expected_revision) is not int or expected_revision <= 0)) or (
            mode != "open" and expected_revision is not None
        ):
            raise ValueError("resume requires the current freeze revision")
        event_id = _PREFIX + fingerprint(request_id)
        fingerprinted = f"{mode}:{expected_revision}" if mode == "open" else mode
        with self._sessions.begin() as session:
            found = session.scalar(
                update(AccountSession)
                .where(
                    AccountSession.id == self._session_id,
                    AccountSession.account_ref == self._account_ref,
                    AccountSession.environment == self._environment.value,
                    AccountSession.category == "linear",
                )
                .values(protected=AccountSession.protected)
                .returning(AccountSession.id)
            )
            if found is None:
                raise InvalidTransition(f"{self._environment.value.title()} account session unavailable")
            account = self._account(session)
            current = read_entry_control(session, account.id)
            prior = session.scalar(
                select(EmergencyEvent).where(
                    EmergencyEvent.session_id == account.id, EmergencyEvent.event_id == event_id
                )
            )
            if prior is not None:
                if prior.reason != fingerprinted:
                    raise LedgerConflict("entry control request reused with different action")
                return EntryControlReceipt(prior.sequence, current)
            if mode == "open":
                if not current.frozen or current.revision != expected_revision:
                    raise InvalidTransition("stale freeze revision")
                if current.mode == "stop" and session.scalar(_pending_orders(account, current.changed_at_ns).limit(1)):
                    raise InvalidTransition("stopped orders still require reconciliation")
            elif current.mode == "stop" and mode == "freeze":
                raise InvalidTransition("active stop requires an explicit resume")
            else:
                protect_entry(session, account, now_ns, "operator_entry_freeze")
                if mode == "stop":
                    expire_unclaimed_entries(session, account, now_ns)
            sequence = (
                session.scalar(select(func.max(EmergencyEvent.sequence)).where(EmergencyEvent.session_id == account.id))
                or 0
            )
            revision = sequence + 1
            session.add(
                EmergencyEvent(
                    session_id=account.id,
                    event_id=event_id,
                    sequence=revision,
                    state=EmergencyState.RUNNING.value if mode == "open" else EmergencyState.FREEZE_NEW.value,
                    reason=fingerprinted,
                    occurred_at_ns=now_ns,
                )
            )
            return EntryControlReceipt(revision, EntryControlState(mode, revision, now_ns))

    def _account(self, session: Session) -> AccountSession:
        account = session.get(AccountSession, self._session_id)
        if account is None or (account.environment, account.account_ref, account.category) != (
            self._environment.value,
            self._account_ref,
            "linear",
        ):
            raise InvalidTransition(f"{self._environment.value.title()} account session unavailable")
        return account


def read_entry_control(session: Session, session_id: str) -> EntryControlState:
    event = session.scalar(
        select(EmergencyEvent)
        .where(EmergencyEvent.session_id == session_id, EmergencyEvent.event_id.startswith(_PREFIX))
        .order_by(EmergencyEvent.sequence.desc())
        .limit(1)
    )
    if event is None:
        return EntryControlState("open", 0, 0)
    mode = (event.reason or "").split(":", 1)[0]
    if mode not in ("freeze", "stop", "open"):
        raise InvalidTransition("invalid entry control journal")
    return EntryControlState(cast(EntryMode, mode), event.sequence, event.occurred_at_ns)


def require_entry_open(session: Session, session_id: str) -> None:
    if read_entry_control(session, session_id).frozen:
        raise InvalidTransition("operator entry freeze is active")


def _pending_orders(account: AccountSession, cutoff_ns: int) -> Select[ExecutionCommand]:
    return (
        select(ExecutionCommand)
        .join(NativeAdmissionDecision, NativeAdmissionDecision.command_id == ExecutionCommand.id)
        .where(
            NativeAdmissionDecision.session_id == account.id,
            NativeAdmissionDecision.evaluated_at_ns <= cutoff_ns,
            ExecutionCommand.environment == account.environment,
            ExecutionCommand.account_ref == account.account_ref,
            ExecutionCommand.state.in_(_PENDING),
        )
        .order_by(ExecutionCommand.id)
    )


def protect_entry(session: Session, account: AccountSession, now_ns: int, reason: str) -> None:
    if account.protected:
        return
    account.protected = 1
    account.status = EmergencyState.PROTECTED.value
    account.protection_reason = reason
    emergency = session.get(EmergencyStateRow, account.id)
    if emergency is not None:
        emergency.state = account.status
        emergency.reason = account.protection_reason
        emergency.updated_at_ns = now_ns


def expire_unclaimed_entries(session: Session, account: AccountSession, cutoff_ns: int) -> None:
    ready = _pending_orders(account, cutoff_ns).where(
        ExecutionCommand.state == CommandState.READY.value,
        ~select(CommandEvent.id)
        .where(
            CommandEvent.command_id == ExecutionCommand.id,
            CommandEvent.event_id.in_(("internal:native-dispatch", "internal:native-handoff")),
        )
        .exists(),
    )
    for row in list(session.scalars(ready)):
        _transition_in_session(
            session,
            row.id,
            "internal:operator-stop-before-dispatch",
            CommandState.CANCELLED,
            Decimal(0),
            None,
            {CommandState.READY},
        )
        reservation = session.get(ExecutionReservation, row.id)
        if reservation is not None:
            session.delete(reservation)
