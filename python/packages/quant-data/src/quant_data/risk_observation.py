"""Read bounded operator-visible facts from existing scoped audit ledgers."""

import re
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext
from typing import Literal

from sqlalchemy import String, cast, func, select
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Session

from .commands import InvalidTransition, LedgerConflict
from .mainnet_authorization_models import MainnetAuthorizationEvent
from .models import AccountSession, EmergencyEvent, ExecutionCommand, NativeAdmissionDecision, ReconciliationSnapshot
from .native_protection import NativeProtectionEvent
from .reconciliation_contracts import ReconciliationEnvironment, ReconciliationRecord

RISK_EVENT_LIMIT = 20


@dataclass(frozen=True, slots=True)
class ObservedRiskEvent:
    occurred_at_ns: int
    kind: Literal["risk_rejection", "emergency", "authorization"]
    code: str
    symbol: str | None = None


def read_risk_events(session: Session, account: AccountSession) -> tuple[ObservedRiskEvent, ...]:
    decision, command = NativeAdmissionDecision, ExecutionCommand
    symbol = (
        cast(command.command_json, JSONB)["symbol"].astext
        if session.get_bind().dialect.name == "postgresql"
        else cast(func.json_extract(command.command_json, "$.symbol"), String)
    )
    rejections = session.execute(
        select(decision.evaluated_at_ns, decision.decision_code, symbol)
        .join(command, command.id == decision.command_id)
        .where(
            decision.session_id == account.id,
            decision.allowed == 0,
            command.account_ref == account.account_ref,
            command.environment == account.environment,
        )
        .order_by(decision.evaluated_at_ns.desc(), decision.command_id)
        .limit(RISK_EVENT_LIMIT)
    )
    events = [ObservedRiskEvent(at, "risk_rejection", code, symbol) for at, code, symbol in rejections]
    emergency = session.execute(
        select(EmergencyEvent.occurred_at_ns, EmergencyEvent.state)
        .where(EmergencyEvent.session_id == account.id)
        .order_by(EmergencyEvent.occurred_at_ns.desc(), EmergencyEvent.sequence.desc())
        .limit(RISK_EVENT_LIMIT)
    )
    events.extend(ObservedRiskEvent(at, "emergency", state) for at, state in emergency)
    protection = session.execute(
        select(NativeProtectionEvent.occurred_at_ns, NativeProtectionEvent.reason)
        .where(NativeProtectionEvent.session_id == account.id)
        .order_by(NativeProtectionEvent.occurred_at_ns.desc(), NativeProtectionEvent.id.desc())
        .limit(RISK_EVENT_LIMIT)
    )
    events.extend(
        ObservedRiskEvent(
            at,
            "emergency",
            reason if re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", reason) else "native_protection",
        )
        for at, reason in protection
    )
    if account.environment == "mainnet":
        authorization = session.execute(
            select(MainnetAuthorizationEvent.occurred_at_ns, MainnetAuthorizationEvent.kind)
            .where(MainnetAuthorizationEvent.session_id == account.id, MainnetAuthorizationEvent.kind != "prepare")
            .order_by(MainnetAuthorizationEvent.occurred_at_ns.desc(), MainnetAuthorizationEvent.sequence.desc())
            .limit(RISK_EVENT_LIMIT)
        )
        events.extend(ObservedRiskEvent(at, "authorization", kind) for at, kind in authorization)
    return tuple(sorted(events, key=lambda event: event.occurred_at_ns, reverse=True)[:RISK_EVENT_LIMIT])


def read_risk_activity(
    session: Session,
    account: AccountSession,
    snapshot: ReconciliationRecord | None,
    environment: ReconciliationEnvironment,
) -> tuple[tuple[ObservedRiskEvent, ...], Decimal | None]:
    from .native_risk_book import read_risk_book

    events = read_risk_events(session, account)
    if snapshot is None:
        return events, None
    if (snapshot.session_id, snapshot.environment, snapshot.generation, snapshot.revision) != (
        account.id,
        environment,
        account.generation,
        account.reconciliation_revision,
    ):
        raise LedgerConflict("risk observation changed")
    row = session.scalar(
        select(ReconciliationSnapshot).where(
            ReconciliationSnapshot.session_id == account.id,
            ReconciliationSnapshot.revision == snapshot.revision,
            ReconciliationSnapshot.generation == snapshot.generation,
            ReconciliationSnapshot.complete == 1,
        )
    )
    if row is None:
        return events, None
    try:
        book = read_risk_book(session, account.account_ref, row, environment=environment)
    except InvalidTransition:
        return events, None
    with localcontext(Context(prec=100)):
        return events, sum((item.notional for item in book.reservations), Decimal(0))
