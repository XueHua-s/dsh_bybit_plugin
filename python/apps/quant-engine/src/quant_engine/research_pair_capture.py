"""Fetch and seal an aligned, credential-free pair of public Testnet series."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from hashlib import sha256
from pathlib import Path
from time import time_ns
from typing import Literal, Self

from pydantic import model_validator
from quant_execution.bybit_klines import HOUR_MS, WINDOW
from quant_execution.bybit_paper_market import BybitPaperMarket

from .research_evaluation import OpaqueRef, TestnetSymbol
from .research_files import publish_file_once
from .research_history import _Costs, _Split, _Time, artifact_json
from .research_pair import PairParameters, PairReplayInput
from .research_venue_archive import ArchiveModel

_MS_NS = 1_000_000


class PairCaptureSpec(ArchiveModel):
    format_version: Literal[1] = 1
    dataset_version: OpaqueRef
    dependent_symbol: TestnetSymbol
    hedge_symbol: TestnetSymbol
    end_ms: _Time | None = None
    dependent_costs: _Costs
    hedge_costs: _Costs
    splits: _Split
    parameters: PairParameters

    @model_validator(mode="after")
    def compatible_capture(self) -> Self:
        one, two = self.dependent_costs, self.hedge_costs
        if (
            self.dependent_symbol == self.hedge_symbol
            or one.initial_cash != two.initial_cash
            or one.exposure_fraction != two.exposure_fraction
            or one.delay_hours != two.delay_hours
        ):
            raise ValueError("pair_capture_scope_invalid")
        return self


def _series(symbol: str, first: int, end: int, costs: _Costs, splits: _Split) -> dict[str, object]:
    history = BybitPaperMarket(symbol).history(first, end)
    rules = history.instrument
    return {
        "format_version": 1,
        "symbol": symbol,
        "dataset_version": f"{symbol.lower()}-{end}",
        "source": "bybit_testnet_public",
        "funding_interval_hours": history.funding_interval_hours,
        "funding": [{"timestamp_ms": stamp, "rate": format(rate, "f")} for stamp, rate in history.funding],
        "candles": [
            {"start_ms": candle.start_ms}
            | {name: format(getattr(candle, name), "f") for name in ("open", "high", "low", "close", "volume")}
            for candle in history.candles
        ],
        "instrument": {
            name: format(getattr(rules, name), "f")
            for name in ("price_increment", "size_increment", "min_quantity", "max_quantity", "min_notional")
        },
        "costs": {
            key: format(value, "f") if isinstance(value, Decimal) else value
            for key, value in costs.model_dump().items()
        },
        "splits": splits.model_dump(mode="json"),
    }


def capture_pair(spec: PairCaptureSpec, destination: Path) -> dict[str, object]:
    if destination.exists() or destination.is_symlink():
        raise FileExistsError("pair_capture_output_exists")
    latest = time_ns() // _MS_NS // HOUR_MS * HOUR_MS
    end = latest if spec.end_ms is None else spec.end_ms
    costs, splits = spec.dependent_costs, spec.splits
    count = (
        WINDOW + costs.delay_hours + splits.historical_bars + splits.holdout_bars + splits.fold_bars * splits.folds + 1
    )
    first = end - count * HOUR_MS
    if not 1 <= count <= 4096 or first <= 0 or end % HOUR_MS or end > latest:
        raise ValueError("pair_capture_clock_invalid")
    with ThreadPoolExecutor(max_workers=2) as pool:
        dependent = pool.submit(_series, spec.dependent_symbol, first, end, costs, splits)
        hedge = pool.submit(_series, spec.hedge_symbol, first, end, spec.hedge_costs, splits)
        source = {
            "format_version": 1,
            "dataset_version": spec.dataset_version,
            "dependent": dependent.result(),
            "hedge": hedge.result(),
            "parameters": spec.parameters.model_dump(mode="json"),
        }
    encoded = (artifact_json(source) + "\n").encode("ascii")
    job = PairReplayInput.model_validate_json(encoded)
    publish_file_once(destination, encoded)
    return {
        "dataset_version": job.dataset_version,
        "dependent_symbol": job.dependent.symbol,
        "hedge_symbol": job.hedge.symbol,
        "candles_per_leg": count,
        "funding_counts": (len(job.dependent.funding), len(job.hedge.funding)),
        "first_ms": first,
        "end_ms": end,
        "archive_bytes_sha256": sha256(encoded).hexdigest(),
    }
