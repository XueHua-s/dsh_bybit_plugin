"""Batch ranking for historical parameter calibration with VectorBT."""

from dataclasses import dataclass
from importlib import import_module
from importlib.metadata import PackageNotFoundError, version
from math import isfinite
from numbers import Integral, Real
from typing import Protocol, cast

import pandas as pd

from .research_history import HistoricalInput, HistoricalReplay, ReplayWindow, artifact_digest

_RELEASE = "1.2.2"


class _Orders(Protocol):
    def count(self) -> object: ...


class _Portfolio(Protocol):
    @property
    def orders(self) -> _Orders: ...

    def total_return(self) -> object: ...


class _Factory(Protocol):
    def from_orders(self, close: pd.DataFrame, **settings: object) -> _Portfolio: ...


@dataclass(frozen=True, slots=True)
class VectorScreen:
    selected: frozenset[str]
    evidence: dict[str, object]


def _factory() -> _Factory:
    try:
        if version("vectorbt") != _RELEASE:
            raise ValueError("research_vectorbt_version_mismatch")
        return cast("_Factory", import_module("vectorbt").Portfolio)
    except (PackageNotFoundError, ImportError):
        raise ValueError("research_vectorbt_extra_required") from None


def _columns(values: object, candidates: tuple[str, ...]) -> list[object]:
    if not isinstance(values, pd.Series) or tuple(values.index) != candidates:
        raise ValueError("research_vectorbt_invalid_result_columns")
    return values.tolist()


def screen_candidates(
    job: HistoricalInput,
    replays: dict[str, HistoricalReplay],
    window: ReplayWindow,
    *,
    count: int,
    baseline_id: str,
) -> VectorScreen:
    """Rank exactly the embargoed calibration interval plus its final mark."""
    factory = _factory()
    candidates = tuple(replays)
    candles = job.candles[window.first : window.end + 1]
    prices = [float(row.open) for row in candles]
    weights = {
        candidate: [
            None if target is None else float(target * job.costs.exposure_fraction) for target in replay.targets(window)
        ]
        for candidate, replay in replays.items()
    }
    orders = pd.DataFrame({candidate: [*values, None] for candidate, values in weights.items()}, dtype=float)
    marks = pd.DataFrame(dict.fromkeys(candidates, prices), dtype=float)
    fees = float(job.costs.taker_fee_bps / 10_000)
    slippage = float((job.costs.half_spread_bps + job.costs.slippage_bps + job.costs.market_impact_bps) / 10_000)
    initial_cash = float(job.costs.initial_cash)
    portfolio = factory.from_orders(
        marks,
        size=orders,
        size_type="targetpercent",
        direction="both",
        init_cash=initial_cash,
        fees=fees,
        slippage=slippage,
        cash_sharing=False,
        lock_cash=True,
        allow_partial=True,
        reject_prob=0,
        seed=0,
        engine="numba",
    )
    returns = _columns(portfolio.total_return(), candidates)
    fills = _columns(portfolio.orders.count(), candidates)
    scores = []
    rows: list[dict[str, object]] = []
    for candidate, value, filled in zip(candidates, returns, fills, strict=True):
        if not isinstance(value, Real) or not isinstance(filled, Integral):
            raise TypeError("research_vectorbt_invalid_result_value")
        order_count = int(filled)
        if order_count < 0:
            raise ValueError("research_vectorbt_invalid_result_value")
        net = round(float(value), 12) if isfinite(value) else None
        ready = sum(weight is not None for weight in weights[candidate])
        rows.append({"candidate_sha256": candidate, "net_return": net, "orders": order_count, "signal_samples": ready})
        if net is not None and order_count > 0 and ready == len(prices) - 1:
            scores.append((-net, candidate))
    ranked = tuple(candidate for _, candidate in sorted(scores)[:count])
    selected = frozenset((baseline_id, *ranked))
    return VectorScreen(
        selected,
        {
            "engine": "vectorbt",
            "engine_version": _RELEASE,
            "start_ms": candles[0].start_ms,
            "end_ms": candles[-1].start_ms,
            "taker_fee_rate": fees,
            "aggregate_slippage_rate": slippage,
            "input_sha256": artifact_digest([prices, weights, initial_cash, fees, slippage]),
            "ranked_candidate_sha256s": ranked,
            "candidates": rows,
        },
    )
