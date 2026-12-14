import json
from collections.abc import Mapping
from decimal import Decimal
from hashlib import sha256
from urllib.parse import parse_qs

import pytest
from quant_engine.research_history import HistoricalInput, artifact_json
from quant_engine.research_margin import capture_margin_evidence, replay_margin_scenario
from quant_execution.bybit_read_transport import TESTNET_ENDPOINT
from test_research_history import _input


class TestnetMarginFixture:
    __test__ = False

    def __init__(self, job: HistoricalInput) -> None:
        self._job = job
        self.mark_reads = 0

    def get(self, url: str, query: str, headers: Mapping[str, str], timeout_seconds: float) -> bytes:
        assert not headers and 0 < timeout_seconds <= 5
        params = parse_qs(query)
        assert params["symbol"] == [self._job.symbol] and params["category"] == ["linear"]
        result = {"symbol": self._job.symbol, "category": "linear"}
        if url == TESTNET_ENDPOINT + "/v5/market/mark-price-kline":
            assert params["interval"] == ["60"]
            self.mark_reads += 1
            start, end = (int(params[key][0]) for key in ("start", "end"))
            bars = reversed(self._job.candles)
            data = [
                [str(candle.start_ms), str(candle.open), str(candle.high), str(candle.low), str(candle.close)]
                for candle in bars
                if start <= candle.start_ms <= end
            ]
            assert len(data) == int(params["limit"][0]) <= 1_000
        else:
            assert url == TESTNET_ENDPOINT + "/v5/market/risk-limit"
            data = [
                {
                    "symbol": self._job.symbol,
                    "riskLimitValue": "100000",
                    "maintenanceMargin": "0.005",
                    "mmDeduction": "",
                    "maxLeverage": "20",
                }
            ]
        return json.dumps({"retCode": 0, "result": {**result, "list": data}}).encode()


def test_capture_reassembles_pages_and_checks_archive_identity() -> None:
    archive = artifact_json(_input(historical_bars=1_024)).encode()
    job = HistoricalInput.model_validate_json(archive)
    digest = sha256(archive).hexdigest()
    provider = TestnetMarginFixture(job)
    evidence = capture_margin_evidence(job, digest, transport=provider)
    assert provider.mark_reads == 2
    assert [row.opening_price for row in evidence.mark_opens] == [row.open for row in job.candles]
    assert evidence.tiers[0].deduction_usdt == 0
    changed = evidence.model_copy(update={"mark_opens": evidence.mark_opens[1:]})
    with pytest.raises(ValueError, match="historical_margin_evidence_mismatch"):
        replay_margin_scenario(job, changed, digest, "a" * 64, "sma_cross", Decimal(5))


def test_margin_replay_uses_the_same_windows_for_both_leverages() -> None:
    archive = artifact_json(_input()).encode()
    job = HistoricalInput.model_validate_json(archive)
    digest = sha256(archive).hexdigest()
    evidence = capture_margin_evidence(job, digest, transport=TestnetMarginFixture(job))
    report = replay_margin_scenario(job, evidence, digest, "b" * 64, "sma_cross", Decimal(5))
    assert report["research_only"] is True
    assert report["dataset_sha256"] == digest
    assert report["margin_evidence_sha256"] == "b" * 64
    trials = report["trials"]
    assert isinstance(trials, list) and len(trials) == 2
    baseline, leveraged = trials
    assert (baseline["leverage"], leveraged["leverage"]) == (Decimal(1), Decimal(5))
    for base, stress in zip(baseline["windows"], leveraged["windows"], strict=True):
        for field in ("phase", "start_ms", "end_ms", "valuation_samples"):
            assert base[field] == stress[field]
    assert artifact_json(report) == artifact_json(
        replay_margin_scenario(job, evidence, digest, "b" * 64, "sma_cross", Decimal(5))
    )
