"""Frozen model fitting, exact paired market time, and native statistical arbitrage."""

from copy import deepcopy
from decimal import Decimal
from hashlib import sha256
from math import exp
from pathlib import Path
from random import Random
from typing import cast

import pytest
from pydantic import ValidationError
from quant_engine.bybit_operator_frame import require_object
from quant_engine.research_history import _replay_instrument
from quant_engine.research_pair import PairReplayInput, run_pair_study
from quant_engine.research_pair_capture import PairCaptureSpec, capture_pair
from quant_execution.bybit_klines import HOUR_MS, ClosedCandle
from quant_execution.bybit_paper_market import PublicResearchHistory
from quant_strategies.statistical_pair import fit_pair
from test_research_history import _input


def _prices(samples: int) -> tuple[list[float], list[float]]:
    random = Random(1509)
    dependent, hedge = [], []
    log_base, residual = 4.0, 0.0
    for index in range(samples):
        log_base += 0.002 + random.gauss(0, 0.012)
        residual = 0.35 * residual + random.gauss(0, 0.006)
        impulse = -0.027 if index in {149, 179, 209} else 0
        dependent.append(exp(0.5 + 0.95 * log_base + residual + impulse))
        hedge.append(exp(log_base))
    return dependent, hedge


def _rows(document: dict[str, object], field: str) -> list[dict[str, object]]:
    rows = document[field]
    assert isinstance(rows, list)
    return [require_object(row) for row in rows]


def _pair() -> dict[str, object]:
    dependent = _input()
    hedge = deepcopy(dependent)
    hedge["symbol"] = "ETHUSDT"
    hedge["dataset_version"] = "hedge-fixture"
    hedge["funding_interval_hours"] = 2
    bars = _rows(dependent, "candles")
    first = bars[0]["start_ms"]
    assert isinstance(first, int)
    hedge["funding"] = [{"timestamp_ms": first + index * HOUR_MS, "rate": "0.0003"} for index in range(0, len(bars), 2)]
    for leg, prices in zip((dependent, hedge), _prices(len(bars)), strict=True):
        require_object(leg["costs"])["exposure_fraction"] = "0.05"
        op = Decimal(f"{prices[0]:.5f}")
        for candle, price in zip(_rows(leg, "candles"), prices, strict=True):
            close = Decimal(f"{price:.5f}")
            candle.update(
                {
                    "open": str(op),
                    "close": str(close),
                    "high": str(max(op, close) + Decimal("0.1")),
                    "low": str(min(op, close) - Decimal("0.1")),
                }
            )
            op = close
    return {
        "dataset_version": "pair-native-fixture",
        "dependent": dependent,
        "hedge": hedge,
        "parameters": {"entry_z": 1.8, "stop_z": 9.0, "max_holding_bars": 12},
    }


def test_cointegrating_calibration_and_degenerate_pair_abstention() -> None:
    dependent, hedge = _prices(128)
    fit = fit_pair(dependent, hedge, 0.05)
    assert fit.qualified and fit.cointegration_p_value is not None and fit.cointegration_p_value < 0.05
    assert fit.beta == pytest.approx(0.95, abs=0.08)
    flat = fit_pair([100.0] * 128, [10.0] * 128, 0.05)
    assert not flat.qualified and flat.score(100.0, 10.0) is None


def test_rolling_pair_study_preserves_frozen_models_and_leg_provenance() -> None:
    source = _pair()
    job = PairReplayInput.model_validate(source)
    study = run_pair_study(job)
    assert study == run_pair_study(job)
    assert study["research_only"] is True and study["deployment_eligible"] is False
    summaries = study["windows"]
    assert isinstance(summaries, list)
    assert [summary["phase"] for summary in summaries] == [
        "backtest",
        "out_of_sample",
        "walk_forward",
        "walk_forward",
        "native",
    ]
    assert [summary["samples"] for summary in summaries] == [30, 30, 30, 30, 120]
    assert all(summary["calibration_end_ms"] <= summary["start_ms"] - HOUR_MS for summary in summaries)
    assert summaries[0]["calibration"] == summaries[1]["calibration"] == summaries[-1]["calibration"]
    assert summaries[2]["calibration_first_ms"] != summaries[3]["calibration_first_ms"]
    native = require_object(study["final_trace"])
    fills = cast(list[dict[str, object]], native["fills"])
    orders = cast(list[dict[str, object]], native["orders"])
    marks = cast(list[dict[str, object]], native["marks"])
    assert {fill["symbol"] for fill in fills} == {"BTCUSDT", "ETHUSDT"}
    assert {fill["side"] for fill in fills if fill["purpose"] == "entry"} == {"BUY", "SELL"}
    last_mark_timestamp = cast(int, marks[-1]["timestamp_ns"])
    assert all(cast(int, order["timestamp_ns"]) < last_mark_timestamp for order in orders)
    assert any(cast(float, cast(list[object], mark["funding_cost"])[1]) != 0 for mark in marks)
    mutated = deepcopy(source)
    held_out = _rows(require_object(mutated["dependent"]), "candles")[
        job.dependent.first_replay_index + job.dependent.splits.historical_bars + 2
    ]
    held_out["high"], held_out["close"] = "1000", "1000"
    changed = run_pair_study(PairReplayInput.model_validate(mutated))
    changed_windows = cast(list[dict[str, object]], changed["windows"])
    assert changed_windows[0] == summaries[0]
    assert changed_windows[1]["calibration"] == summaries[1]["calibration"]


def test_rejects_whole_market_grid_shift_and_cost_basis_mismatch() -> None:
    shifted = _pair()
    hedge = require_object(shifted["hedge"])
    for collection, field in (("candles", "start_ms"), ("funding", "timestamp_ms")):
        for row in _rows(hedge, collection):
            stamp = row[field]
            assert isinstance(stamp, int)
            row[field] = stamp + 2 * HOUR_MS
    with pytest.raises(ValidationError, match="pair_research_contracts_unaligned"):
        PairReplayInput.model_validate(shifted)
    mismatched = _pair()
    require_object(require_object(mismatched["hedge"])["costs"])["initial_cash"] = "1500"
    with pytest.raises(ValidationError, match="pair_research_contracts_unaligned"):
        PairReplayInput.model_validate(mismatched)


def test_capture_publishes_both_validated_markets_once(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    raw = _pair()
    example = PairReplayInput.model_validate(raw)
    markets = {leg.symbol: leg for leg in (example.dependent, example.hedge)}
    first = example.dependent.candles[0].start_ms
    end = example.dependent.candles[-1].start_ms + HOUR_MS

    class Tape:
        def __init__(self, symbol: str) -> None:
            self._market = markets[symbol]

        def history(self, first_ms: int, end_ms: int) -> PublicResearchHistory:
            assert (first_ms, end_ms) == (first, end)
            leg = self._market
            return PublicResearchHistory(
                _replay_instrument(leg),
                leg.funding_interval_hours,
                tuple(
                    ClosedCandle(row.start_ms, row.open, row.high, row.low, row.close, row.volume)
                    for row in leg.candles
                ),
                tuple((row.timestamp_ms, row.rate) for row in leg.funding),
            )

    monkeypatch.setattr("quant_engine.research_pair_capture.BybitPaperMarket", Tape)
    dependent, hedge = require_object(raw["dependent"]), require_object(raw["hedge"])
    spec = PairCaptureSpec.model_validate(
        {
            "dataset_version": "public-simulation",
            "dependent_symbol": "BTCUSDT",
            "hedge_symbol": "ETHUSDT",
            "end_ms": end,
            "dependent_costs": dependent["costs"],
            "hedge_costs": hedge["costs"],
            "splits": dependent["splits"],
            "parameters": raw["parameters"],
        }
    )
    destination = tmp_path / "study.json"
    receipt = capture_pair(spec, destination)
    before = destination.read_bytes()
    assert receipt["archive_bytes_sha256"] == sha256(before).hexdigest()
    data = PairReplayInput.model_validate_json(before)
    assert data.dependent.candles == example.dependent.candles and data.hedge.funding == example.hedge.funding
    with pytest.raises(FileExistsError):
        capture_pair(spec, destination)
    assert destination.read_bytes() == before
