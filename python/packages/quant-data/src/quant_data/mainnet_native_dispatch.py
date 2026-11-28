"""Serialize the final native enqueue for both authorized Mainnet order paths."""

from collections.abc import Callable
from decimal import Decimal

from sqlalchemy import select
from sqlalchemy.orm import Session, sessionmaker

from .commands import CommandRecord, Environment, InvalidTransition
from .commands import CommandState as S
from .ledger import _record, _transition_in_session
from .mainnet_authorization_evidence import invalidate_mainnet_authority
from .models import AccountSession, CommandEvent, ExecutionCommand, ExecutionReservation, NativeAdmissionDecision

type DispatchFence = tuple[AccountSession, int, int]


def handoff_mainnet(
    sessions: sessionmaker[Session],
    command_id: str,
    validate: Callable[[Session], DispatchFence],
    live_ready: Callable[[int, int, int], bool],
    send: Callable[[], None],
) -> CommandRecord:
    """Commit the claim before touching Nautilus and revalidate while holding the account write fence."""
    with sessions.begin() as session:
        validate(session)
        _transition_in_session(
            session, command_id, "internal:native-dispatch", S.DISPATCHING, Decimal(0), None, {S.READY}, replay=False
        )
    with sessions.begin() as session:
        account, revision, expires_at_ns = validate(session)
        record = _transition_in_session(
            session,
            command_id,
            "internal:native-handoff",
            S.DISPATCHING,
            Decimal(0),
            None,
            {S.DISPATCHING},
            replay=False,
        )
        session.flush()
        if not live_ready(account.generation, revision, expires_at_ns):
            raise InvalidTransition("Mainnet native transport changed")
        try:
            send()
        except Exception:  # noqa: BLE001 - a native send error cannot prove absence at the venue
            invalidate_mainnet_authority(session, account, revision)
            return _transition_in_session(
                session,
                command_id,
                "internal:mainnet-send-uncertain",
                S.RECONCILIATION_REQUIRED,
                Decimal(0),
                None,
                {S.DISPATCHING},
                replay=False,
            )
        return record


def discard_unsent_mainnet(
    sessions: sessionmaker[Session], command_id: str, lock: Callable[[Session], AccountSession]
) -> CommandRecord:
    """Release a reservation only when the durable journal proves no handoff happened."""
    with sessions.begin() as session:
        account = lock(session)
        row = session.get(ExecutionCommand, command_id)
        decision = session.get(NativeAdmissionDecision, command_id)
        if (
            row is None
            or row.environment != Environment.MAINNET.value
            or row.account_ref != account.account_ref
            or decision is None
            or decision.session_id != account.id
        ):
            raise InvalidTransition("Mainnet unsent claim is outside scope")
        previous = session.scalar(
            select(CommandEvent.id).where(
                CommandEvent.command_id == command_id, CommandEvent.event_id == "internal:native-handoff"
            )
        )
        if previous is not None or row.state not in (S.READY.value, S.DISPATCHING.value):
            return _record(row)
        result = _transition_in_session(
            session, row.id, "internal:mainnet-not-sent", S.CANCELLED, Decimal(0), None, {S.READY, S.DISPATCHING}
        )
        reservation = session.get(ExecutionReservation, row.id)
        if reservation is not None:
            session.delete(reservation)
        return result
