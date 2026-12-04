"""Exercise the complete, frozen Testnet universe research boundary."""

import json
import os
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from urllib.parse import parse_qs

import pytest
from pydantic import ValidationError
from quant_engine import instrument_catalog, research_cohort
from quant_engine.bybit_public_instrument import InstrumentCategory
from quant_engine.instrument_catalog import InstrumentCatalog, InstrumentCatalogPage
from quant_engine.research_cohort import (
    CohortEvidenceError,
    CohortStudySpec,
    FrozenCohort,
    collect_cohort,
    freeze_cohort,
    replay_cohort,
)
from quant_engine.research_history import HistoricalInput, _replay_instrument, run_historical_experiment
from quant_execution.bybit_klines import HOUR_MS, WINDOW, ClosedCandle
from quant_execution.bybit_paper_market import PublicResearchHistory
from quant_execution.bybit_preflight import ProviderUnavailable
from test_instrument_catalog import product
from test_research_history import _input


class _Directory:
    def __init__(self) -> None:
        self.fetches = 0

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert url == "https://api-testnet.bybit.com/v5/market/instruments-info" and headers == {}
        params = parse_qs(query)
        self.fetches += 1
        if "cursor" not in params:
            rows = [product(f"ASSET{index:03d}") for index in range(105)]
            rows.append(product("SOL") | {"status": "PendingOpen"})
            cursor = "page-2"
        else:
            assert params["cursor"] == ["page-2"]
            rows, cursor = [product("BTC"), product("ETH")], ""
        return json.dumps(
            {"retCode": 0, "result": {"category": "linear", "list": rows, "nextPageCursor": cursor}}
        ).encode()


def _market(symbol: str, shift_hours: int = 0) -> dict[str, object]:
    value = _input() | {"symbol": symbol, "source": "bybit_testnet_public"}
    candles, funding, costs = value["candles"], value["funding"], value["costs"]
    assert isinstance(candles, list) and isinstance(funding, list) and isinstance(costs, dict)
    costs["maker_fee_bps"] = "0.000000000000"
    for entry in candles:
        entry["start_ms"] += shift_hours * HOUR_MS
    for entry in funding:
        entry["timestamp_ms"] += shift_hours * HOUR_MS
    return value


def _spec() -> CohortStudySpec:
    market = _market("BTCUSDT")
    return CohortStudySpec.model_validate(
        {
            "format_version": 1,
            "members": ["BTCUSDT", "ETHUSDT"],
            "strategies": ["sma_cross", "ema_cross"],
            "costs": market["costs"],
            "splits": market["splits"],
        }
    )


def _freeze(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[FrozenCohort, Path]:
    market = HistoricalInput.model_validate(_market("BTCUSDT"))
    observation = market.candles[WINDOW].start_ms - HOUR_MS // 2
    monkeypatch.setattr(instrument_catalog, "time_ns", lambda: observation * 1_000_000)
    upstream = _Directory()
    catalogue = InstrumentCatalog(upstream)
    destination = tmp_path / "cohort.json"
    receipt = freeze_cohort(_spec(), destination, catalogue)
    assert upstream.fetches == 2 and receipt["trading_symbol_count"] == 107
    original = destination.read_bytes()
    with pytest.raises(FileExistsError):
        freeze_cohort(_spec(), destination, catalogue)
    assert destination.read_bytes() == original
    document = FrozenCohort.model_validate_json(original)
    assert document.first_signal_cutoff_ms == market.candles[WINDOW].start_ms
    assert "SOLUSDT" not in document.trading_symbols
    return document, destination


def test_frozen_catalogue_scope_and_digest_are_verified(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    _, path = _freeze(tmp_path, monkeypatch)
    changed = json.loads(path.read_bytes())
    changed["spec"]["members"][1] = "ASSET000USDT"
    with pytest.raises(ValidationError, match="cohort_digest_mismatch"):
        FrozenCohort.model_validate(changed)
    with pytest.raises(CohortEvidenceError, match="cohort_member_not_trading"):
        freeze_cohort(
            _spec().model_copy(update={"members": ["BTCUSDT", "SOLUSDT"]}), path, InstrumentCatalog(_Directory())
        )
    inconsistent = InstrumentCatalog(_Directory())
    original_page = inconsistent.page

    def mixed_page(category: InstrumentCategory, limit: int, cursor: str | None) -> InstrumentCatalogPage:
        page = original_page(category, limit, cursor)
        return page if cursor is None else page.model_copy(update={"observed_at_ms": page.observed_at_ms + 1})

    monkeypatch.setattr(inconsistent, "page", mixed_page)
    output = tmp_path / "mixed-catalogue.json"
    with pytest.raises(CohortEvidenceError, match="cohort_catalogue_changed"):
        freeze_cohort(_spec(), output, inconsistent)
    assert not output.exists()


def test_missing_substituted_and_early_members_refuse_the_entire_comparison(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cohort, _ = _freeze(tmp_path, monkeypatch)
    retained = HistoricalInput.model_validate(_market("BTCUSDT"))
    for series in (
        [retained],
        [retained, retained],
        [retained, HistoricalInput.model_validate(_market("ASSET000USDT"))],
    ):
        with pytest.raises(CohortEvidenceError, match="cohort_members_incomplete_or_substituted"):
            replay_cohort(cohort, series)
    early = HistoricalInput.model_validate(_market("ETHUSDT", shift_hours=-8))
    with pytest.raises(CohortEvidenceError, match="cohort_window_mismatch"):
        replay_cohort(cohort, [retained, early])
    changed = _market("ETHUSDT")
    costs = changed["costs"]
    assert isinstance(costs, dict)
    costs["slippage_bps"] = "2"
    with pytest.raises(CohortEvidenceError, match="cohort_assumptions_mismatch"):
        replay_cohort(cohort, [retained, HistoricalInput.model_validate(changed)])


def test_collection_is_all_or_nothing_and_cli_reuses_native_windows(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cohort, plan = _freeze(tmp_path, monkeypatch)
    markets = {symbol: HistoricalInput.model_validate(_market(symbol)) for symbol in cohort.spec.members}
    unavailable = {"ETHUSDT"}
    requested: list[str] = []

    class PublicArchive:
        def __init__(self, symbol: str) -> None:
            self.symbol = symbol

        def history(self, first_ms: int, end_ms: int) -> PublicResearchHistory:
            requested.append(self.symbol)
            assert (first_ms, end_ms) == (cohort.first_bar_ms, cohort.end_ms)
            if self.symbol in unavailable:
                raise ProviderUnavailable("test_market_history_missing")
            job = markets[self.symbol]
            return PublicResearchHistory(
                _replay_instrument(job),
                job.funding_interval_hours,
                tuple(
                    ClosedCandle(row.start_ms, row.open, row.high, row.low, row.close, row.volume)
                    for row in job.candles
                ),
                tuple((row.timestamp_ms, row.rate) for row in job.funding),
            )

    monkeypatch.setattr(research_cohort, "BybitPaperMarket", PublicArchive)
    output = tmp_path / "complete-archive.json"
    with monkeypatch.context() as clock:
        clock.setattr(research_cohort, "time_ns", lambda: (cohort.end_ms - 1) * 1_000_000)
        with pytest.raises(CohortEvidenceError, match="cohort_window_open"):
            collect_cohort(cohort, output)
    assert not requested and not output.exists()
    with pytest.raises(ProviderUnavailable, match="test_market_history_missing"):
        collect_cohort(cohort, output)
    assert sorted(requested) == cohort.spec.members and not output.exists()
    unavailable.clear()
    collect_cohort(cohort, output)
    completed = subprocess.run(
        [
            sys.executable,
            "-m",
            "quant_engine.research_cli",
            "cohort-replay",
            "--cohort",
            str(plan),
            "--archive",
            str(output),
        ],
        env={"PATH": os.environ["PATH"]},
        check=True,
        capture_output=True,
        timeout=30,
    )
    report = json.loads(completed.stdout)
    assert report["purpose"] == "frozen_cohort_research"
    assert len(report["results"]) == 4
    for position, result in enumerate(report["results"]):
        assert result["symbol"] == cohort.spec.members[position % 2]
        assert result["strategy_id"] == cohort.spec.strategies[position // 2]
        baseline = run_historical_experiment(markets[result["symbol"]], result["strategy_id"])
        assert isinstance(baseline["windows"], list)
        assert [row["trace_sha256"] for row in result["windows"]] == [
            row["trace_sha256"] for row in baseline["windows"]
        ]
