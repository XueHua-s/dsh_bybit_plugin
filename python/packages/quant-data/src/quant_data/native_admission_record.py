"""Persist the same native decision, reservation and command audit in each venue scope."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from .commands import CommandRecord, CommandState, OrderCommand, RiskCode, decimal_text
from .ledger import _new_command, _transition_in_session
from .models import AccountSession, ExecutionReservation, NativeAdmissionDecision
from .native_valuation import reservation_notional


@dataclass(frozen=True)
class NativeRiskRecord:
    allowed: bool
    code: RiskCode
    book_version: str
    policy_fingerprint: str
    context_fingerprint: str
    evaluated_at_ns: int
    expires_at_ns: int
    reservation_price: Decimal


def persist_native_decision(
    session: Session,
    account: AccountSession,
    command: OrderCommand,
    decision: NativeRiskRecord,
) -> CommandRecord:
    """Allocate a native identity and write its decision before the owner may submit."""
    if (
        (command.environment.value, command.account_ref) != (account.environment, account.account_ref)
        or type(decision.allowed) is not bool
        or not isinstance(decision.code, RiskCode)
        or decision.allowed != (decision.code is RiskCode.APPROVED)
        or type(decision.evaluated_at_ns) is not int
        or type(decision.expires_at_ns) is not int
        or not 0 <= decision.evaluated_at_ns < decision.expires_at_ns
        or decimal_text(decision.reservation_price) == "0"
    ):
        raise ValueError("invalid native decision binding")
    row = _new_command(command)
    session.add(row)
    session.flush()
    session.add(
        NativeAdmissionDecision(
            command_id=row.id,
            session_id=account.id,
            allowed=int(decision.allowed),
            decision_code=decision.code.value,
            policy_fingerprint=decision.policy_fingerprint,
            context_fingerprint=decision.context_fingerprint,
            account_generation=account.generation,
            reconciliation_revision=account.reconciliation_revision,
            evaluated_at_ns=decision.evaluated_at_ns,
            expires_at_ns=decision.expires_at_ns,
            reservation_price=decimal_text(decision.reservation_price),
        )
    )
    if decision.allowed:
        session.add(
            ExecutionReservation(
                command_id=row.id,
                session_id=account.id,
                account_generation=account.generation,
                reconciliation_revision=account.reconciliation_revision,
                symbol=command.symbol,
                side=command.side.value,
                remaining_quantity=decimal_text(command.quantity),
                reserved_notional=reservation_notional(command.quantity, decision.reservation_price),
                reserved_at_ns=decision.evaluated_at_ns,
            )
        )
    return _transition_in_session(
        session,
        row.id,
        "internal:risk",
        CommandState.READY if decision.allowed else CommandState.RISK_REJECTED,
        Decimal(0),
        decision.code,
        {CommandState.ADMITTED},
    )
