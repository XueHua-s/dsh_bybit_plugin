"""Keep possibly sent native orders behind the durable restart fence."""

from decimal import Decimal

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from .commands import CommandState, EmergencyState, InvalidTransition
from .ledger import _transition_in_session
from .models import (
    AccountSession,
    CommandEvent,
    EmergencyEvent,
    ExecutionCommand,
    ExecutionReservation,
    NativeAdmissionDecision,
)
from .native_entry_control import require_entry_open

_EXIT_ACTIONS = (EmergencyState.REDUCE_ONLY.value, EmergencyState.CLOSE_POSITIONS.value)


def session_commands(account: AccountSession) -> Select[ExecutionCommand]:
    return (
        select(ExecutionCommand)
        .join(NativeAdmissionDecision, NativeAdmissionDecision.command_id == ExecutionCommand.id)
        .where(
            NativeAdmissionDecision.session_id == account.id,
            ExecutionCommand.environment == account.environment,
            ExecutionCommand.account_ref == account.account_ref,
        )
    )


def fence_inflight(session: Session, account: AccountSession) -> None:
    """Mark uncertain dispatches in the owner's generation transaction."""
    if account.environment == "mainnet":
        # The Mainnet owner must durably arm an order before it can touch Nautilus.
        ready = session_commands(account).where(ExecutionCommand.state == CommandState.READY.value)
    else:
        ready = _journaled_commands(account).where(
            ExecutionCommand.state == CommandState.READY.value,
            EmergencyEvent.state.in_(_EXIT_ACTIONS),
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
            "internal:native-expired-before-dispatch",
            CommandState.CANCELLED,
            Decimal(0),
            None,
            {CommandState.READY},
        )
        reservation = session.get(ExecutionReservation, row.id)
        if reservation is not None:
            session.delete(reservation)
    commands = session_commands(account).where(ExecutionCommand.state == CommandState.DISPATCHING.value)
    for row in list(session.scalars(commands)):
        _transition_in_session(
            session,
            row.id,
            "internal:native-restart",
            CommandState.RECONCILIATION_REQUIRED,
            Decimal(row.cumulative_filled),
            None,
            {CommandState.DISPATCHING},
        )


def require_resolved_dispatches(session: Session, account: AccountSession) -> None:
    """Snapshot completeness alone cannot settle a possibly sent command."""
    require_entry_open(session, account.id)
    uncertain = session_commands(account).where(
        ExecutionCommand.state.in_((CommandState.DISPATCHING.value, CommandState.RECONCILIATION_REQUIRED.value))
    )
    if session.scalar(uncertain.limit(1)) is not None:
        raise InvalidTransition("native dispatch outcome remains unresolved")
    open_orders = _journaled_commands(account).where(
        ExecutionCommand.state.in_((CommandState.ACCEPTED.value, CommandState.PARTIALLY_FILLED.value)),
    )
    cancelling = open_orders.where(EmergencyEvent.state == EmergencyState.CANCEL_OPEN.value)
    if session.scalar(cancelling.limit(1)) is not None:
        raise InvalidTransition("native cancellation outcome remains unresolved")
    exits = _journaled_commands(account).where(
        EmergencyEvent.state.in_(_EXIT_ACTIONS),
        ExecutionCommand.state.in_(
            (CommandState.READY.value, CommandState.ACCEPTED.value, CommandState.PARTIALLY_FILLED.value)
        ),
    )
    if session.scalar(exits.limit(1)) is not None:
        raise InvalidTransition("native position exit outcome remains unresolved")


def _journaled_commands(account: AccountSession) -> Select[ExecutionCommand]:
    return (
        session_commands(account)
        .join(EmergencyEvent, EmergencyEvent.command_id == ExecutionCommand.id)
        .where(EmergencyEvent.session_id == account.id)
    )


def reconciliation_clients(session: Session, account: AccountSession, observed: tuple[str, ...]) -> tuple[str, ...]:
    active = (
        CommandState.DISPATCHING,
        CommandState.RECONCILIATION_REQUIRED,
        CommandState.ACCEPTED,
        CommandState.PARTIALLY_FILLED,
    )
    query = session_commands(account).where(
        ExecutionCommand.state.in_(active) | ExecutionCommand.native_client_order_id.in_(observed)
    )
    return tuple(
        session.scalars(
            query.with_only_columns(ExecutionCommand.native_client_order_id)
            .order_by(ExecutionCommand.native_client_order_id)
            .limit(33)
        )
    )
