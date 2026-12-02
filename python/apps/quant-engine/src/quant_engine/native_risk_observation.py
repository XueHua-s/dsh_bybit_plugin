"""Read-only dashboard projection of reconciled exposure and operator policy."""

import re
from decimal import Context, Decimal, InvalidOperation, localcontext
from time import time_ns
from typing import Annotated, Literal

from pydantic import Field
from quant_data.commands import LedgerConflict
from quant_data.reconciliation_contracts import AccountSessionRecord, ReconciliationRecord
from quant_risk.models import RiskPolicy

from .bybit_session import BybitAccountSession, BybitSessionUnavailable
from .native_risk_context import reconciled_capital
from .research_evaluation import OpaqueRef, TestnetSymbol
from .risk_view_models import ObservedRiskExposure, ObservedRiskLimits, RiskCounter, RiskView, risk_number

_MS = 1_000_000
_MAX_EVIDENCE_AGE_NS = 30_000_000_000


class NativeRiskEvent(RiskView):
    at_ms: RiskCounter
    kind: Literal["risk_rejection", "emergency", "authorization"]
    code: OpaqueRef
    symbol: TestnetSymbol | None


class NativeRiskObservation(RiskView):
    environment: Literal["mainnet", "testnet", "demo"]
    session_id: OpaqueRef
    generation: RiskCounter
    reconciliation_revision: RiskCounter
    capture_time_ms: RiskCounter
    valuation_time_ms: RiskCounter | None
    protected: bool
    protection_reason: OpaqueRef | None
    reconciliation_complete: bool
    limits: ObservedRiskLimits | None
    exposure: ObservedRiskExposure | None
    events: Annotated[list[NativeRiskEvent], Field(max_length=20)]


def _amount(value: object) -> Decimal:
    if not isinstance(value, str) or not re.fullmatch(r"[0-9]{1,31}(?:\.[0-9]{1,18})?", value):
        raise ValueError("position_amount_unavailable")
    return Decimal(value)


def _exposure(snapshot: ReconciliationRecord, reserved: Decimal | None, *, now_ns: int) -> ObservedRiskExposure | None:
    rows = snapshot.positions
    if not isinstance(rows, (list, tuple)) or len(rows) > 512:
        return None
    position: list[Decimal] = []
    try:
        with localcontext(Context(prec=104)):
            for row in rows:
                if not isinstance(row, dict) or row.get("side") not in ("BUY", "SELL"):
                    return None
                marked = row.get("risk_observed_at_ns")
                if type(marked) is not int or not 0 <= now_ns - marked <= _MAX_EVIDENCE_AGE_NS:
                    return None
                notional = _amount(row.get("quantity")) * _amount(row.get("mark_price"))
                position.append(notional if row["side"] == "BUY" else -notional)
            gross = sum(map(abs, position), Decimal(0))
            net = sum(position, Decimal(0))
    except (ValueError, InvalidOperation):
        return None
    try:
        capital = reconciled_capital(snapshot)
    except BybitSessionUnavailable:
        capital = None
    return ObservedRiskExposure(
        position_count=len(position),
        gross_position_usdt=risk_number(gross),
        net_position_usdt=risk_number(net),
        reserved_usdt=None if reserved is None else risk_number(reserved),
        equity_usdt=None if capital is None else risk_number(capital.equity),
        daily_loss_usdt=None if capital is None else risk_number(capital.loss.daily_loss),
        drawdown_usdt=None if capital is None else risk_number(capital.loss.drawdown_loss),
    )


def native_risk_view(
    session: BybitAccountSession,
    account: AccountSessionRecord,
    snapshot: ReconciliationRecord | None,
    *,
    protected: bool,
    policy: RiskPolicy | None,
    max_exposure: Decimal | None = None,
) -> NativeRiskObservation:
    now = time_ns()
    environment = account.environment
    if environment not in ("testnet", "mainnet", "demo"):
        raise ValueError("native_risk_environment_invalid")
    if (
        account.session_id != session.session_id
        or account.account_ref != session.account_ref
        or environment != session.binding().environment
    ):
        raise ValueError("native_risk_scope_invalid")
    if snapshot is not None and (
        not snapshot.complete
        or snapshot.environment.value != environment
        or snapshot.session_id != session.session_id
        or snapshot.generation != account.generation
        or snapshot.revision != account.reconciliation_revision
        or not 0 <= now - snapshot.observed_at_ns <= _MAX_EVIDENCE_AGE_NS
    ):
        snapshot = None
    try:
        recent, reserved = session.risk_activity(snapshot)
    except LedgerConflict:
        # A new reconciliation won the race. Preserve history and withhold exposure until the next read.
        snapshot = None
        account = session.snapshot()
        recent, reserved = session.risk_activity(None)
    limits = None
    if policy is not None and policy.account_id == session.account_ref and policy.environment == environment:
        limits = ObservedRiskLimits(
            max_position_usdt=risk_number(policy.max_position_notional),
            max_leverage=risk_number(policy.max_leverage),
            max_daily_loss_fraction=risk_number(policy.max_daily_loss_fraction),
            max_drawdown_fraction=risk_number(policy.max_drawdown_fraction),
            max_account_exposure_usdt=risk_number(
                policy.max_account_exposure if max_exposure is None else min(policy.max_account_exposure, max_exposure)
            ),
        )
    reason = account.protection_reason
    return NativeRiskObservation(
        environment=environment,
        session_id=session.session_id,
        generation=account.generation,
        reconciliation_revision=account.reconciliation_revision,
        capture_time_ms=now // _MS,
        valuation_time_ms=None if snapshot is None else snapshot.observed_at_ns // _MS,
        protected=protected or snapshot is None,
        reconciliation_complete=snapshot is not None,
        protection_reason=reason
        if reason is not None and re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.:-]{0,95}", reason)
        else None,
        limits=limits,
        exposure=None if snapshot is None else _exposure(snapshot, reserved, now_ns=now),
        events=[
            NativeRiskEvent(at_ms=item.occurred_at_ns // _MS, kind=item.kind, code=item.code, symbol=item.symbol)
            for item in recent
        ],
    )
