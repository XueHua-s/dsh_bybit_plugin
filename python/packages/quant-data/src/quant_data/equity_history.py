"""Exact wallet observations and transfer-adjusted equity history."""

import json
import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Context, Decimal, localcontext

from sqlalchemy import select
from sqlalchemy.orm import Session

from .cash_movements import CashMovement, parse_cash_movements
from .models import ReconciliationSnapshot

_NUMBER = re.compile(r"-?[0-9]{1,30}(?:\.[0-9]{1,18})?\Z")
_DIGEST = re.compile(r"[0-9a-f]{64}\Z")
_DAY_MS = 86_400_000
_ROLLOVER_GAP_MS = 60_000


def equity_amount(value: object) -> Decimal:
    if not isinstance(value, str) or _NUMBER.fullmatch(value) is None:
        raise ValueError("equity_amount_invalid")
    return Decimal(value)


def _time(value: object) -> int:
    if type(value) is not int or not 0 < value <= 10**16:
        raise ValueError("equity_time_invalid")
    return value


@dataclass(frozen=True)
class EquitySample:
    observed_at_ms: int
    cash: Decimal
    equity: Decimal

    @classmethod
    def parse(cls, raw: object) -> "EquitySample":
        if not isinstance(raw, Mapping) or set(raw) != {"observed_at_ms", "cash_usdt", "equity_usdt"}:
            raise ValueError("equity_sample_invalid")
        cash = equity_amount(raw["cash_usdt"])
        if cash < 0:
            raise ValueError("equity_cash_negative")
        return cls(_time(raw["observed_at_ms"]), cash, equity_amount(raw["equity_usdt"]))

    def fields(self) -> dict[str, str | int]:
        return {
            "observed_at_ms": self.observed_at_ms,
            "cash_usdt": format(self.cash, "f"),
            "equity_usdt": format(self.equity, "f"),
        }


@dataclass(frozen=True)
class EquityFlow:
    from_ms: int
    through_ms: int
    transfers: Decimal
    trading_change: Decimal
    digest: str
    reverified_digest: str | None = None
    transactions: tuple[CashMovement, ...] | None = None
    transactions_reverified: bool = False

    @classmethod
    def parse(cls, raw: object) -> "EquityFlow":
        keys = {"from_ms", "through_ms", "transfers_usdt", "trading_change_usdt", "digest"}
        if not isinstance(raw, Mapping) or not keys <= set(raw) <= keys | {
            "reverified_digest",
            "transactions",
            "transactions_reverified",
        }:
            raise ValueError("equity_flow_invalid")
        start, end, digest = _time(raw["from_ms"]), _time(raw["through_ms"]), raw["digest"]
        if start >= end or not isinstance(digest, str) or _DIGEST.fullmatch(digest) is None:
            raise ValueError("equity_flow_invalid")
        reverified = raw.get("reverified_digest")
        if "reverified_digest" in raw and (not isinstance(reverified, str) or _DIGEST.fullmatch(reverified) is None):
            raise ValueError("equity_flow_invalid")
        transfers, trading = equity_amount(raw["transfers_usdt"]), equity_amount(raw["trading_change_usdt"])
        transactions = None
        if "transactions" in raw:
            try:
                transactions = parse_cash_movements(raw["transactions"], equity_amount, start, end, transfers, trading)
            except ValueError:
                pass  # Attribution coverage is optional. Preserve the independently checked account flow.
        return cls(
            start,
            end,
            transfers,
            trading,
            digest,
            reverified,
            transactions,
            reverified is not None and raw.get("transactions_reverified") is True,
        )

    def fields(self) -> dict[str, object]:
        fields: dict[str, object] = {
            "from_ms": self.from_ms,
            "through_ms": self.through_ms,
            "transfers_usdt": format(self.transfers, "f"),
            "trading_change_usdt": format(self.trading_change, "f"),
            "digest": self.digest,
        }
        if self.reverified_digest is not None:
            fields["reverified_digest"] = self.reverified_digest
        if self.transactions is not None:
            fields["transactions"] = [row.fields() for row in self.transactions]
        if self.transactions_reverified:
            fields["transactions_reverified"] = True
        return fields


@dataclass(frozen=True)
class EquityAnchor:
    sample: EquitySample
    prior_flow: EquityFlow | None = None


@dataclass(frozen=True)
class EquityCheckpoint:
    index: Decimal
    high_water: Decimal
    daily_index: Decimal
    daily_reference: Decimal

    @classmethod
    def parse(cls, raw: object) -> "EquityCheckpoint":
        keys = ("index_usdt", "high_water_usdt", "daily_index_usdt", "daily_reference_usdt")
        if not isinstance(raw, Mapping) or set(raw) != set(keys):
            raise ValueError("equity_checkpoint_invalid")
        index, peak, start, reference = (equity_amount(raw[key]) for key in keys)
        if peak <= 0 or reference <= 0 or peak < max(index, start):
            raise ValueError("equity_checkpoint_invalid")
        return cls(index, peak, start, reference)

    def fields(self) -> dict[str, str]:
        return {
            "index_usdt": format(self.index, "f"),
            "high_water_usdt": format(self.high_water, "f"),
            "daily_index_usdt": format(self.daily_index, "f"),
            "daily_reference_usdt": format(self.daily_reference, "f"),
        }


def latest_equity_wallet(session: Session, session_id: str) -> Mapping[str, object] | None:
    latest = session.scalar(
        select(ReconciliationSnapshot.wallet_json)
        .where(
            ReconciliationSnapshot.session_id == session_id,
            ReconciliationSnapshot.complete == 1,
            ReconciliationSnapshot.wallet_json.contains('"performance_checkpoint":{'),
        )
        .order_by(ReconciliationSnapshot.revision.desc())
        .limit(1)
    )
    return None if latest is None else json.loads(latest)


def read_equity_anchor(session: Session, session_id: str) -> EquityAnchor | None:
    wallet = latest_equity_wallet(session, session_id)
    if wallet is None:
        return None
    prior = EquityFlow.parse(wallet["performance_flow"]) if "performance_flow" in wallet else None
    return EquityAnchor(EquitySample.parse(wallet.get("performance_sample")), prior)


def fold_equity_wallet(session: Session, session_id: str, raw: dict[str, object]) -> dict[str, object]:
    """Keep raw evidence readable and mint loss history only inside the reconciler."""
    wallet = dict(raw)
    wallet.pop("performance_checkpoint", None)
    try:
        sample = EquitySample.parse(wallet.get("performance_sample"))
        if wallet.get("observed_at_ns") != sample.observed_at_ms * 1_000_000:
            return wallet
        previous = latest_equity_wallet(session, session_id)
        if previous is None:
            if sample.equity > 0 and "performance_flow" not in wallet:
                start = sample.equity
                wallet["performance_checkpoint"] = EquityCheckpoint(start, start, start, start).fields()
            return wallet
        anchor = EquitySample.parse(previous.get("performance_sample"))
        prior = EquityCheckpoint.parse(previous.get("performance_checkpoint"))
        prior_flow = EquityFlow.parse(previous["performance_flow"]) if "performance_flow" in previous else None
        flow = EquityFlow.parse(wallet.get("performance_flow"))
        prior_digest = None if prior_flow is None else prior_flow.digest
        if (flow.from_ms, flow.through_ms, flow.reverified_digest) != (
            anchor.observed_at_ms,
            sample.observed_at_ms,
            prior_digest,
        ):
            return wallet
        with localcontext(Context(prec=100)):
            if anchor.cash + flow.transfers + flow.trading_change != sample.cash:
                return wallet
            updated = _advance(prior, anchor, sample, flow)
            wallet["performance_checkpoint"] = EquityCheckpoint.parse(updated.fields()).fields()
    except ValueError:
        # Order reconciliation can complete while monetary evidence is unavailable.
        return wallet
    return wallet


def _advance(prior: EquityCheckpoint, anchor: EquitySample, sample: EquitySample, flow: EquityFlow) -> EquityCheckpoint:
    index = prior.index + sample.equity - anchor.equity - flow.transfers
    rollover = (
        sample.observed_at_ms // _DAY_MS != anchor.observed_at_ms // _DAY_MS
        and sample.observed_at_ms - anchor.observed_at_ms <= _ROLLOVER_GAP_MS
        and anchor.equity > 0
    )
    return EquityCheckpoint(
        index,
        max(prior.high_water, index),
        prior.index if rollover else prior.daily_index,
        anchor.equity if rollover else prior.daily_reference,
    )
