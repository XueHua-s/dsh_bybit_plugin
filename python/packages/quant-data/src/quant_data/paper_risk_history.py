"""Bounded, account-owned view of paper admission and protection history."""

import json
from dataclasses import dataclass
from typing import Literal

from sqlalchemy import select
from sqlalchemy.orm import Session

from quant_data.admission_contracts import RISK_REASONS, SessionSnapshot
from quant_data.admission_models import ProtectionEvent, RiskDecision
from quant_data.admission_store import owned
from quant_data.ledger import _record
from quant_data.models import ExecutionCommand

_LIMIT = 20


@dataclass(frozen=True)
class PaperRiskHistoryEvent:
    generation: int
    kind: Literal["risk_rejection", "protection"]
    code: str
    occurred_at_ns: int | None = None
    symbol: str | None = None
    reasons: tuple[str, ...] = ()


def recent_risk_history(session: Session, snapshot: SessionSnapshot) -> tuple[PaperRiskHistoryEvent, ...]:
    owned(session, snapshot.session_id, snapshot.owner_id, snapshot.generation)
    rejections = session.execute(
        select(RiskDecision, ExecutionCommand)
        .join(ExecutionCommand, RiskDecision.command_id == ExecutionCommand.id)
        .where(RiskDecision.session_id == snapshot.session_id, RiskDecision.allowed == 0)
        .order_by(RiskDecision.context_generation.desc())
        .limit(_LIMIT)
    )
    events = [
        PaperRiskHistoryEvent(
            row.context_generation + 1,
            "risk_rejection",
            row.code,
            row.evaluated_at_ns,
            _record(command).command.symbol,
            tuple(code for code in json.loads(row.reasons_json) if code in RISK_REASONS),
        )
        for row, command in rejections
    ]
    protections = session.scalars(
        select(ProtectionEvent)
        .where(ProtectionEvent.session_id == snapshot.session_id)
        .order_by(ProtectionEvent.generation.desc())
        .limit(_LIMIT)
    )
    events.extend(PaperRiskHistoryEvent(row.generation, "protection", row.reason) for row in protections)
    return tuple(sorted(events, key=lambda item: item.generation, reverse=True)[:_LIMIT])
