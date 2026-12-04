"""Durable cancellation authority for an existing native order."""

import json
from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy import func, select, update
from sqlalchemy.orm import Session, sessionmaker

from .commands import CommandRecord, CommandState, EmergencyState, InvalidTransition, LedgerConflict, fingerprint
from .ledger import _record
from .models import AccountSession, EmergencyEvent, ExecutionCommand
from .models import EmergencyState as EmergencyStateRow
from .native_recovery import session_commands
from .order_report import CONDITIONAL_ORDER_STATES
from .reconciliation_contracts import ReconciliationEnvironment
from .reconciliation_store import ReconciliationStore

_OPEN = frozenset({CommandState.ACCEPTED, CommandState.PARTIALLY_FILLED})


@dataclass(frozen=True)
class NativeCancelTarget:
    command: CommandRecord
    venue_order_id: str
    awaiting_trigger: bool = False


class NativeCancelStore:
    """Freeze new exposure and claim one venue action using the emergency journal."""

    def __init__(
        self,
        sessions: sessionmaker[Session],
        session_id: str,
        *,
        environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET,
    ) -> None:
        self._sessions = sessions
        self._session_id = session_id
        self._environment = environment

    def lookup(self, request_id: str, command_id: str) -> CommandRecord | None:
        with self._sessions() as session:
            prior = self._prior(session, request_id, command_id)
            if prior is not None:
                account = self._account(session)
                return _scoped_command(session, account, command_id)
            return None

    def command(self, command_id: str) -> CommandRecord:
        with self._sessions() as session:
            return _scoped_command(session, self._account(session), command_id)

    def receipt(self, request_id: str) -> CommandRecord | None:
        """Read the current order state after a cancellation was durably claimed."""
        with self._sessions() as session:
            prior = self._prior(session, request_id)
            if prior is None or prior.command_id is None:
                return None
            return _scoped_command(session, self._account(session), prior.command_id)

    def target(self, command_id: str, generation: int, revision: int, now_ns: int) -> NativeCancelTarget:
        with self._sessions() as session:
            return native_cancel_target(
                session, self._account(session), command_id, generation, revision, now_ns, environment=self._environment
            )

    def claim(self, request_id: str, target: NativeCancelTarget, generation: int, revision: int, now_ns: int) -> bool:
        """Journal the exact protected action once. A claim implies no venue response."""
        with self._sessions.begin() as session:
            # Take the SQLite write lock before checking the target and journal.
            account_id = session.scalar(
                update(AccountSession)
                .where(
                    AccountSession.id == self._session_id,
                    AccountSession.generation == generation,
                    AccountSession.reconciliation_revision == revision,
                    AccountSession.protected == 1,
                )
                .values(protected=1)
                .returning(AccountSession.id)
            )
            if account_id is None:
                raise InvalidTransition("native cancellation protection changed")
            command_id = target.command.id
            if self._prior(session, request_id, command_id) is not None:
                return False
            account = self._account(session)
            if target != native_cancel_target(
                session, account, command_id, generation, revision, now_ns, environment=self._environment
            ):
                raise InvalidTransition("native cancellation target changed")
            record_cancel_claim(session, account, _event_id(request_id), command_id, now_ns)
            return True

    def _account(self, session: Session) -> AccountSession:
        account = session.get(AccountSession, self._session_id)
        if account is None or account.environment != self._environment.value:
            raise InvalidTransition("native cancel session unavailable")
        return account

    def _prior(self, session: Session, request_id: str, command_id: str | None = None) -> EmergencyEvent | None:
        prior = session.scalar(
            select(EmergencyEvent).where(
                EmergencyEvent.session_id == self._session_id, EmergencyEvent.event_id == _event_id(request_id)
            )
        )
        if prior is not None and (
            prior.state != EmergencyState.CANCEL_OPEN.value
            or (command_id is not None and prior.command_id != command_id)
        ):
            raise LedgerConflict("cancel request reused for a different order")
        return prior


def _event_id(request_id: str) -> str:
    return "operator:cancel:" + fingerprint(request_id)


def _scoped_command(session: Session, account: AccountSession, command_id: str) -> CommandRecord:
    row = session.scalar(session_commands(account).where(ExecutionCommand.id == command_id))
    if row is None:
        raise InvalidTransition("native cancel order outside account session")
    return _record(row)


def native_cancel_target(
    session: Session,
    account: AccountSession,
    command_id: str,
    generation: int,
    revision: int,
    now_ns: int,
    *,
    environment: ReconciliationEnvironment = ReconciliationEnvironment.TESTNET,
) -> NativeCancelTarget:
    if not account.protected or (account.generation, account.reconciliation_revision) != (generation, revision):
        raise InvalidTransition("native cancellation protection changed")
    snapshot = ReconciliationStore.require_current_snapshot(
        session, account.id, generation, revision, now_ns, environment=environment
    )
    command = _scoped_command(session, account, command_id)
    if command.state not in _OPEN:
        raise InvalidTransition("native cancel order is not open")
    # Settlement has already verified scope, immutable venue identity and cumulative fills.
    reports = [
        row for row in json.loads(snapshot.orders_json) if row["client_order_id"] == command.native_client_order_id
    ]
    latest = max(reports, key=lambda row: row["timestamp_ns"], default=None)
    if (
        latest is None
        or (
            latest["status"] not in {"ACCEPTED", "NEW", "PARTIALLY_FILLED"}
            and not (latest["status"] in CONDITIONAL_ORDER_STATES and command.command.trigger_price is not None)
        )
        or Decimal(latest["filled_quantity"]) != command.cumulative_filled
        or not isinstance(venue_id := latest["venue_order_id"], str)
    ):
        raise InvalidTransition("native cancel report unavailable")
    return NativeCancelTarget(command, venue_id, latest["status"] == "UNTRIGGERED")


def record_cancel_claim(session: Session, account: AccountSession, event_id: str, command_id: str, now_ns: int) -> None:
    """Record the protected action while its owner holds the account write fence."""
    sequence = (
        session.scalar(select(func.max(EmergencyEvent.sequence)).where(EmergencyEvent.session_id == account.id)) or 0
    )
    state = EmergencyState.CANCEL_OPEN.value
    reason = "operator_cancel_claimed"
    for offset, name, event_state in ((1, f"{event_id}:freeze", EmergencyState.FREEZE_NEW.value), (2, event_id, state)):
        session.add(
            EmergencyEvent(
                session_id=account.id,
                event_id=name,
                sequence=sequence + offset,
                state=event_state,
                reason=reason,
                command_id=command_id,
                occurred_at_ns=now_ns,
            )
        )
    account.status = state
    account.protection_reason = reason
    session.merge(
        EmergencyStateRow(
            session_id=account.id,
            state=state,
            generation=account.generation,
            reason=reason,
            command_id=command_id,
            updated_at_ns=now_ns,
        )
    )
