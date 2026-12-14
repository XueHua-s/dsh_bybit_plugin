"""Exact, bounded equity references for a synthetic account."""

from dataclasses import dataclass
from decimal import Decimal

from sqlalchemy.orm import Session

from quant_data.admission_contracts import timestamp
from quant_data.admission_models import PaperEquity
from quant_data.commands import decimal_text

UTC_DAY_MS = 86_400_000


def _equity_text(value: Decimal) -> str:
    text = decimal_text(value.copy_abs())
    return "-" + text if value < 0 else text


@dataclass(frozen=True)
class PaperEquityReference:
    observed_at_ms: int
    daily_reference: Decimal
    peak_equity: Decimal
    last_equity: Decimal

    def advance(self, equity: Decimal, observed_at_ms: int) -> "PaperEquityReference | None":
        timestamp(observed_at_ms)
        _equity_text(equity)
        if observed_at_ms < self.observed_at_ms:
            return None
        new_day = observed_at_ms // UTC_DAY_MS != self.observed_at_ms // UTC_DAY_MS
        if not new_day and self.last_equity == equity:
            return self
        return PaperEquityReference(
            observed_at_ms,
            self.last_equity if new_day else self.daily_reference,
            max(self.peak_equity, equity),
            equity,
        )

    @property
    def daily_loss(self) -> Decimal:
        return max(Decimal(0), self.daily_reference - self.last_equity)

    @property
    def drawdown(self) -> Decimal:
        return self.peak_equity - self.last_equity


def seed_equity(session: Session, session_id: str, capital: Decimal, observed_at_ms: int) -> None:
    timestamp(observed_at_ms)
    amount = _equity_text(capital)
    session.add(
        PaperEquity(
            session_id=session_id,
            observed_at_ms=observed_at_ms,
            daily_reference=amount,
            peak_equity=amount,
            last_equity=amount,
        )
    )


def equity_reference(row: PaperEquity | None) -> PaperEquityReference | None:
    if row is None:
        return None
    return PaperEquityReference(
        row.observed_at_ms, Decimal(row.daily_reference), Decimal(row.peak_equity), Decimal(row.last_equity)
    )


def record_equity(row: PaperEquity | None, value: Decimal, observed_at_ms: int) -> PaperEquityReference | None:
    reference = equity_reference(row)
    if row is None or reference is None:
        return None
    updated = reference.advance(value, observed_at_ms)
    if updated is not None and updated != reference:
        row.observed_at_ms = updated.observed_at_ms
        row.daily_reference = _equity_text(updated.daily_reference)
        row.peak_equity = _equity_text(updated.peak_equity)
        row.last_equity = _equity_text(updated.last_equity)
    return updated
