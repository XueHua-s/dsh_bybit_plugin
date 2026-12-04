"""Follow a retained candidate through causal public inputs, native fills and durable publication."""

import asyncio
import json
import math
from collections.abc import Mapping
from hashlib import sha256
from pathlib import Path
from time import time_ns
from urllib.parse import parse_qs

import pytest
from quant_data.paper_trial_store import PaperTrialStore
from quant_data.research_artifacts import ResearchArtifactStore
from quant_engine.paper_config import PostgresPaperTarget
from quant_engine.research_candidate_paper import run_candidate_paper_trial
from quant_engine.research_history import HistoricalInput
from quant_engine.research_lab_api import ResearchLab
from quant_engine.research_lab_models import CandidateRequest, CandidateValidationRequest, FactorRequest, LabReport
from quant_engine.research_paper_trial import PaperTrialSpec
from quant_engine.research_strategy_api import StrategyResearch, load_strategy_datasets
from quant_execution.bybit_http_provider import (
    PUBLIC_FUNDING_HISTORY_PATH,
    PUBLIC_PAPER_ORDERBOOK_PATH,
    PUBLIC_PAPER_TICKERS_PATH,
    TESTNET_ENDPOINT,
)
from quant_execution.bybit_klines import HOUR_MS, KLINE_PATH, WINDOW
from quant_execution.bybit_paper_market import BybitPaperMarket
from sqlalchemy import text
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker
from test_research_history import _input
from test_research_lab_api import _future_archive, _independent_archive

_MS = 1_000_000
_PERIOD = 8 * HOUR_MS


class _PublicCandidateMarket:
    def __init__(self) -> None:
        self.cutoffs: list[int] = []
        self.settlements: list[int] = []
        self.next_funding_ms = time_ns() // _MS + _PERIOD // 2

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert not headers and timeout_seconds == 3
        filters = parse_qs(query)
        assert filters.pop("symbol") == ["BTCUSDT"]
        assert filters.pop("category") == ["linear"]
        route = url.removeprefix(TESTNET_ENDPOINT)
        result: dict[str, object] = {"category": "linear", "symbol": "BTCUSDT"}
        if route == "/v5/market/instruments-info":
            result["list"] = [
                {
                    "symbol": "BTCUSDT",
                    "baseCoin": "BTC",
                    "settleCoin": "USDT",
                    "contractType": "LinearPerpetual",
                    "status": "Trading",
                    "fundingInterval": 480,
                    "priceFilter": {"tickSize": "0.1"},
                    "lotSizeFilter": {
                        "qtyStep": "0.001",
                        "minOrderQty": "0.001",
                        "maxOrderQty": "100",
                        "minNotionalValue": "5",
                    },
                }
            ]
        elif route == KLINE_PATH:
            cutoff, start = int(filters["end"][0]) + 1, int(filters["start"][0])
            assert cutoff - start == WINDOW * HOUR_MS and filters["limit"] == [str(WINDOW)]
            self.cutoffs.append(cutoff)
            prices = ["10010"] * 10 + ["9900"] * 2 + ["10000"] * (WINDOW - 12)
            result["list"] = [
                [str(cutoff - step * HOUR_MS), price, price, price, price, "400", "4000000"]
                for step, price in enumerate(prices, 1)
            ]
        elif route == PUBLIC_FUNDING_HISTORY_PATH:
            settlement = int(filters["endTime"][0])
            assert filters == {"startTime": [str(settlement - 1)], "endTime": [str(settlement)], "limit": ["1"]}
            self.settlements.append(settlement)
            result["list"] = [{"symbol": "BTCUSDT", "fundingRateTimestamp": str(settlement), "fundingRate": "0.00005"}]
        elif route == PUBLIC_PAPER_TICKERS_PATH:
            result["list"] = [
                {"symbol": "BTCUSDT", "fundingRate": "0.0001", "nextFundingTime": str(self.next_funding_ms)}
            ]
        else:
            assert route == PUBLIC_PAPER_ORDERBOOK_PATH and filters == {"limit": ["1"]}
            now = time_ns() // _MS
            result |= {
                "s": "BTCUSDT",
                "cts": now,
                "ts": now,
                "seq": now,
                "b": [["9999.9", "0.2"]],
                "a": [["10000", "0.2"]],
            }
        return json.dumps({"retCode": 0, "result": result}).encode()


def _candidate_fixture(
    tmp_path: Path, location: Path | str, *, fast: int = 12, economic: bool = False
) -> tuple[Path, Path, LabReport, LabReport]:
    discovery = _future_archive(tmp_path)
    independent = _independent_archive(discovery)
    if economic:
        # A deterministic, liquid oscillating market: the faster variant captures
        # reversals before the installed lookback, on every independent window.
        prior = HistoricalInput.model_validate_json(independent.read_bytes())
        payload = HistoricalInput.model_validate(_input(historical_bars=95, holdout_bars=128, fold_bars=128))
        recent_start = (time_ns() // _MS // _PERIOD - 80) * _PERIOD
        offset = recent_start - payload.candles[0].start_ms
        document = payload.model_dump(mode="json")
        document["dataset_version"] = prior.dataset_version
        candles = []
        for index, candle in enumerate(payload.candles):
            price = round(100 - 0.02 * index + 6 * math.sin(index * 2 * math.pi / 64), 3)
            candles.append(
                candle.model_dump(mode="json")
                | {
                    "start_ms": candle.start_ms + offset,
                    "open": str(price),
                    "close": str(price),
                    "high": str(round(price + 1, 3)),
                    "low": str(round(price - 1, 3)),
                }
            )
        document["candles"] = candles
        document["funding"] = [
            row.model_dump(mode="json") | {"timestamp_ms": row.timestamp_ms + offset} for row in payload.funding
        ]
        document["costs"] = payload.costs.model_dump(mode="json") | {
            "depth_fraction": "1",
            "max_depth_quantity": "100",
        }
        independent.write_text(json.dumps(document))
    archives = load_strategy_datasets([discovery, independent])
    lab = ResearchLab(StrategyResearch(archives), ResearchArtifactStore(location), None)
    try:
        factor = lab.factor(
            FactorRequest(dataset_version=archives[0][1].dataset_version, factor="ROC5", horizon_hours=4)
        )
        candidate = lab.candidate(
            CandidateRequest.model_validate(
                {
                    "dataset_version": archives[0][1].dataset_version,
                    "factor_report_sha256": factor.report_sha256,
                    "strategy": {"strategy_id": "sma_cross", "version": "0.1.0"},
                    "expected_relationship": "negative",
                    "parameters": [{"name": "fast", "value": fast}],
                }
            )
        )
        validation = lab.validate_candidate(
            CandidateValidationRequest(
                candidate_report_sha256=candidate.report_sha256, dataset_version=archives[1][1].dataset_version
            )
        )
    finally:
        lab.close()
    return discovery, independent, candidate, validation


@pytest.mark.parametrize("venue_storage", ["sqlite", "postgres"], indirect=True)
def test_frozen_candidate_paper_seals_the_original_validation_and_native_fills(
    tmp_path: Path, venue_storage: tuple[Path | str, Engine]
) -> None:
    location, engine = venue_storage
    target = PostgresPaperTarget(location) if isinstance(location, str) else location
    discovery, independent, candidate, validation = _candidate_fixture(tmp_path, location)
    trial = PaperTrialSpec("candidate-forward", validation.report_sha256, 2, 1)
    transport = _PublicCandidateMarket()
    market = BybitPaperMarket("BTCUSDT", transport, signal_delay_hours=1)
    with pytest.raises(ValueError, match="candidate_paper_validation_scope_mismatch"):
        asyncio.run(run_candidate_paper_trial(target, trial, discovery, asyncio.Event(), market=market))
    assert not transport.cutoffs

    early = PaperTrialSpec("candidate-wrong-clock", validation.report_sha256, 2, 1)
    result = asyncio.run(
        run_candidate_paper_trial(
            target,
            early,
            independent,
            asyncio.Event(),
            market=BybitPaperMarket("BTCUSDT", _PublicCandidateMarket(), signal_delay_hours=2),
        )
    )
    assert result["state"] == "protected" and result["reason"] == "candidate_paper_signal_scope_mismatch"
    result = asyncio.run(run_candidate_paper_trial(target, trial, independent, asyncio.Event(), market=market))
    assert result["state"] == "complete", result
    assert result["source_candidate_sha256"] == candidate.report_sha256
    assert result["candidate_validation_sha256"] == validation.report_sha256
    assert result["research_only"] is True and result["deployment_eligible"] is False
    fills = result["simulated_filled_orders"]
    assert isinstance(fills, int) and fills >= 1
    journal = PaperTrialStore(sessionmaker(engine), trial.session_id)
    assert journal.status() == result
    evidence = journal.evidence()
    assert evidence["paper_evidence_sha256"] == result["paper_evidence_sha256"]
    digest_body = {
        key: value for key, value in result.items() if key not in {"state", "started_at_ns", "candidate_paper_sha256"}
    }
    assert (
        result["candidate_paper_sha256"]
        == sha256(
            json.dumps(digest_body, sort_keys=True, separators=(",", ":"), ensure_ascii=True).encode("ascii")
        ).hexdigest()
    )
    rows = evidence["events"]
    assert isinstance(rows, list)
    events = [(event, json.loads(payload)) for event, _, payload in rows]
    assert events[0][1]["configuration"]["fast"] == 12
    samples = [row for event, row in events if event == "sample"]
    assert len(samples) == 2
    for row in samples:
        signal = row["signal"]
        assert signal["target_exposure"] == -1
        assert signal["signal_cutoff_ms"] in transport.cutoffs
        assert signal["settled_funding_ms"] in transport.settlements
        assert signal["settled_funding_rate"] == "0.00005"
    filled_id = next(row["command_id"] for row in samples if row["command_state"] == "filled")
    with engine.connect() as database:
        command, state = database.execute(
            text("SELECT command_json, state FROM execution_commands WHERE id=:key"), {"key": filled_id}
        ).one()
        assert json.loads(command)["side"] == "sell" and state == "filled"
        assert database.scalar(text("SELECT count(*) FROM testnet_strategy_approvals")) == 0
