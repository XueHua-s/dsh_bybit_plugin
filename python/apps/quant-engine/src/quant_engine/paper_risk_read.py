"""Observer-only risk projection for the current internal paper session."""

import asyncio
from time import time_ns
from typing import Annotated, Literal

from pydantic import Field
from quant_data.paper_equity import UTC_DAY_MS

from .paper_admission import PaperAdmission, PaperUnavailable
from .paper_api_models import Opaque
from .paper_risk_mark import MS, ZERO, mark_book, reconciled
from .risk_view_models import ObservedRiskExposure, ObservedRiskLimits, RiskCounter, RiskNumber, RiskView, risk_number


class PaperRiskEvent(RiskView):
    generation: RiskCounter
    at_ms: RiskCounter | None
    kind: Literal["risk_rejection", "protection"]
    code: Opaque
    symbol: Opaque | None
    reasons: Annotated[list[Opaque], Field(max_length=40)]


class PaperRiskReference(RiskView):
    utc_day_start_ms: RiskCounter
    observed_at_ms: RiskCounter
    daily_reference_usdt: RiskNumber
    peak_equity_usdt: RiskNumber
    last_equity_usdt: RiskNumber


class PaperRiskObservation(RiskView):
    environment: Literal["internal_paper"]
    source: Literal["synthetic_native"]
    session_id: Opaque
    generation: RiskCounter
    capture_time_ms: RiskCounter
    valuation_time_ms: RiskCounter | None
    protected: bool
    protection_reason: Opaque | None
    reconciliation_complete: bool
    limits: ObservedRiskLimits
    exposure: ObservedRiskExposure | None
    reference: PaperRiskReference | None
    events: Annotated[list[PaperRiskEvent], Field(max_length=20)]


def _capture(admission: PaperAdmission) -> PaperRiskObservation:
    store = admission._store
    if store is None:
        raise PaperUnavailable("paper_risk_unavailable")
    config = admission.config
    durable = store.snapshot(config.session_id, admission._owner)
    reference, events = store.risk_evidence(durable)
    runtime = admission._runtime
    native = None if durable.protected or admission._state != "running" or runtime is None else runtime.snapshot()
    now = time_ns()
    valuation_time = None
    exposure = None
    if native is not None and reconciled(config, durable, native):
        observed_orders = {
            store.get(order.command_id, durable.session_id, durable.owner_id).native_client_order_id
            for order in durable.reservations
        }
        mark = mark_book(config, durable, native, now)
        if mark.fresh and set(native.open_order_ids) <= observed_orders:
            valuation_time = mark.valuation_time_ms
            projected = None if reference is None else reference.advance(mark.equity, mark.observed_at_ms)
            reference = projected if projected is not None else reference
            window = mark.loss_window(projected)
            exposure = ObservedRiskExposure(
                position_count=len(mark.positions),
                gross_position_usdt=risk_number(sum((position.notional for position in mark.positions), ZERO)),
                net_position_usdt=risk_number(mark.net_position),
                reserved_usdt=risk_number(sum((reservation.notional for reservation in mark.reservations), ZERO)),
                equity_usdt=risk_number(mark.equity),
                daily_loss_usdt=None if window is None else risk_number(window.daily_loss),
                drawdown_usdt=None if window is None else risk_number(window.drawdown_loss),
            )
    policy = config.policy
    return PaperRiskObservation(
        environment="internal_paper",
        source="synthetic_native",
        session_id=durable.session_id,
        generation=durable.generation,
        capture_time_ms=now // MS,
        valuation_time_ms=valuation_time,
        protected=durable.protected or admission._state in {"protected", "stopped", "stopping"},
        protection_reason=durable.protection_reason,
        reconciliation_complete=exposure is not None,
        limits=ObservedRiskLimits(
            max_position_usdt=risk_number(policy.max_position_notional),
            max_leverage=risk_number(policy.max_leverage),
            max_daily_loss_fraction=risk_number(policy.max_daily_loss_fraction),
            max_drawdown_fraction=risk_number(policy.max_drawdown_fraction),
            max_account_exposure_usdt=risk_number(policy.max_account_exposure),
        ),
        exposure=exposure,
        reference=None
        if reference is None
        else PaperRiskReference(
            utc_day_start_ms=reference.observed_at_ms // UTC_DAY_MS * UTC_DAY_MS,
            observed_at_ms=reference.observed_at_ms,
            daily_reference_usdt=risk_number(reference.daily_reference),
            peak_equity_usdt=risk_number(reference.peak_equity),
            last_equity_usdt=risk_number(reference.last_equity),
        ),
        events=[
            PaperRiskEvent(
                generation=item.generation,
                at_ms=None if item.occurred_at_ns is None else item.occurred_at_ns // MS,
                kind=item.kind,
                code=item.code,
                symbol=item.symbol,
                reasons=list(item.reasons),
            )
            for item in events
        ],
    )


async def capture_paper_risk(admission: PaperAdmission) -> PaperRiskObservation:
    def capture() -> PaperRiskObservation:
        with admission._lock:
            try:
                return _capture(admission)
            except Exception:  # noqa: BLE001 - redact persistence and IPC failures at the read boundary
                raise PaperUnavailable("paper_risk_unavailable") from None

    return await asyncio.to_thread(capture)
