"""Stored venue inputs drive only future observed liquidity in the native replay."""

import json
import os
import subprocess
import sys
from argparse import Namespace
from dataclasses import asdict, replace
from decimal import Decimal
from hashlib import sha256
from pathlib import Path

import pytest
from market_http_fixture import create_test_app, market_client
from pydantic import ValidationError
from quant_engine import research_venue_cli as cli
from quant_engine.market_venue_api import VenueCoverage, VenueEvidenceResponse, VenueSignal
from quant_engine.research_history import artifact_digest
from quant_engine.research_venue_archive import (
    VenueArchive,
    VenueArchiveSample,
    load_venue_archive,
    write_venue_archive,
)
from quant_engine.research_venue_datasets import load_venue_datasets
from quant_engine.research_venue_replay import VenueReplay, VenueReplaySpec, _Window, run_venue_replay
from quant_strategies.venue_observation import BookObservation, LinearMarketObservation, PerpetualTick

_D = Decimal
_SETTLEMENT = 1_700_000_000_000 // 3_600_000 * 3_600_000
_FIRST = _SETTLEMENT - 2500
_COVERAGE = VenueCoverage(
    ticker="ready", open_interest="ready", order_book="ready", liquidations="warming_up", trades="warming_up"
)


def _observation(index: int) -> VenueArchiveSample:
    stamp = _FIRST + index * 1000
    book_time = stamp - (1030 if index == 2 else 30)
    book = BookObservation(book_time, _D("99.9"), _D("100.1"), (_D(3),) * 5, (_D(1),) * 5)
    current = PerpetualTick(stamp - 30, _D(102), _D(100), _D("0.0002"), _D(1020))
    prior = PerpetualTick(stamp - 60_030, _D(100), _D(100), None, _D(1000))
    data = LinearMarketObservation(stamp, current, prior, book, None, None)
    return VenueArchiveSample(observation=data, inputs_sha256=artifact_digest(asdict(data)), coverage=_COVERAGE)


def _archive() -> VenueArchive:
    return VenueArchive(
        dataset_version="observed-fixture",
        symbol="BTCUSDT",
        source="offline_fixture",
        observation_started_ms=_FIRST - 70_000,
        interval_ms=1000,
        capture_implementation_sha256="a" * 64,
        samples=tuple(_observation(index) for index in range(13)),
    )


def _spec() -> dict[str, object]:
    return {
        "format_version": 1,
        "strategies": ["funding_basis", "order_book_imbalance"],
        "instrument": {
            "price_increment": "0.1",
            "size_increment": "0.01",
            "min_quantity": "0.01",
            "max_quantity": "100",
            "min_notional": "1",
        },
        "costs": {
            "initial_cash": "1000",
            "maker_fee_bps": "2",
            "taker_fee_bps": "6",
            "slippage_bps": "1",
            "market_impact_bps": "2",
            "depth_fraction": "0.5",
            "max_depth_quantity": "0.2",
            "exposure_fraction": "0.5",
            "delay_ms": 50,
        },
        "splits": {"development_samples": 3, "holdout_samples": 3, "fold_samples": 3, "folds": 2},
        "funding_interval_minutes": 60,
        "settled_funding": [{"timestamp_ms": _SETTLEMENT, "rate": "0.01", "mark": "150"}],
    }


def test_sealed_archive_round_trips_and_keeps_existing_destination(tmp_path: Path) -> None:
    path = tmp_path / "recorded.json"
    archive = _archive()
    digest = write_venue_archive(archive, path)
    assert load_venue_archive(path) == (archive, digest)
    assert digest == sha256(path.read_bytes()).hexdigest()
    assert path.stat().st_mode & 0o777 == 0o600
    with pytest.raises(FileExistsError):
        write_venue_archive(archive, path)
    assert sha256(path.read_bytes()).hexdigest() == digest

    tampered = json.loads(path.read_bytes())
    tampered["samples"][0]["observation"]["book"]["best_ask"] = "200"
    path.write_text(json.dumps(tampered))
    with pytest.raises(ValidationError, match="venue_archive_observation_digest_mismatch"):
        load_venue_archive(path)
    duplicate = archive.model_dump_json().replace('"format_version":1', '"format_version":1,"format_version":1', 1)
    path.write_text(duplicate)
    with pytest.raises(ValueError, match="venue_archive_encoding_invalid"):
        load_venue_archive(path)


def test_missing_period_and_future_inputs_fail_before_simulation() -> None:
    archive = _archive()
    incomplete = (archive.samples[0], *archive.samples[4:])
    with pytest.raises(ValidationError, match="venue_archive_capture_gap_or_order"):
        VenueArchive.model_validate_json(archive.model_copy(update={"samples": incomplete}).model_dump_json())
    sample = archive.samples[0]
    observed = sample.observation
    book = replace(sample.execution_book(), event_time_ms=observed.captured_at_ms + 1)
    data = replace(observed, book=book)
    with pytest.raises(ValidationError, match="venue_archive_execution_book_invalid"):
        VenueArchiveSample(observation=data, inputs_sha256=artifact_digest(asdict(data)), coverage=sample.coverage)
    spec = VenueReplaySpec.model_validate_json(json.dumps(_spec() | {"settled_funding": []}))
    with pytest.raises(ValueError, match="venue_replay_settled_funding_incomplete"):
        run_venue_replay(archive, "b" * 64, spec)


def test_decisions_require_new_book_time_and_stay_inside_each_window() -> None:
    archive = _archive()
    spec = VenueReplaySpec.model_validate_json(json.dumps(_spec()))
    plan = VenueReplay(archive, spec)
    exposures = (_D(-1), _D(1), None, *_DUMMIES)
    steps, delayed = plan.steps(_Window("development", 0, 3), exposures)
    assert delayed == (None, _FIRST, _FIRST, None)
    assert [step.target for step in steps] == [None, _D(-1), _D(-1), None]
    assert steps[1].quote.size == _D("0.2") and steps[2].quote.size == 0
    assert steps[-1].funding_mark == _D(150)
    assert steps[-1].mark == _D(100)
    holdout, delayed = plan.steps(_Window("out_of_sample", 3, 6), exposures)
    assert holdout[0].target is None and delayed[0] is None
    assert delayed[1] == plan.times[3]

    late = spec.model_copy(update={"costs": spec.costs.model_copy(update={"delay_ms": 3000})})
    stressed, _ = VenueReplay(archive, late).steps(_Window("development", 0, 3), exposures)
    assert all(step.target is None for step in stressed)


_DUMMIES = (_D(0),) * 10


def test_cli_compares_identical_windows_with_native_partial_fills_and_settled_mark(tmp_path: Path) -> None:
    archive, spec = tmp_path / "archive.json", tmp_path / "spec.json"
    checksum = write_venue_archive(_archive(), archive)
    spec.write_text(json.dumps(_spec()))
    argv = [
        sys.executable,
        "-m",
        "quant_engine.research_cli",
        "venue-replay",
        "--archive",
        str(archive),
        "--spec",
        str(spec),
    ]
    first = subprocess.check_output(argv)
    assert first == subprocess.check_output(argv)
    report = json.loads(first)
    assert report["archive_sha256"] == checksum
    assert report["engine"] == "nautilus_trader" and report["deployment_eligible"] is False
    short, long = report["strategies"]
    assert [row["phase"] for row in short["windows"]] == [
        "development",
        "out_of_sample",
        "walk_forward",
        "walk_forward",
        "native",
    ]
    assert [(row["start_ms"], row["end_ms"]) for row in short["windows"]] == [
        (row["start_ms"], row["end_ms"]) for row in long["windows"]
    ]
    assert short["windows"][0]["metrics"]["partial_orders"] == 1
    assert short["windows"][0]["metrics"]["funding_cost_usdt"] == -0.3
    assert long["windows"][0]["metrics"]["funding_cost_usdt"] == 0.3
    assert "hourly_sharpe_annualized" not in short["windows"][-1]["metrics"]
    assert short["windows"][-1]["trace_sha256"] == artifact_digest(short["native_trace"])
    assert os.fspath(archive).encode() not in first


def test_capture_rejects_connection_change_without_publishing(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    sample = _archive().samples[0]
    unavailable = VenueSignal(
        strategy_id="funding_basis",
        version="0.1.0",
        ready=False,
        research_target_exposure=None,
        reason="fixture",
        features=(),
    )
    data = VenueEvidenceResponse(
        symbol="BTCUSDT",
        inputs=sample.observation,
        coverage=sample.coverage,
        observation_started_ms=_FIRST - 70_000,
        implementation_sha256="a" * 64,
        inputs_sha256=sample.inputs_sha256,
        strategies=(unavailable,) * 5,
    )
    rows = iter((data, data.model_copy(update={"observation_started_ms": _FIRST - 69_000})))
    output = tmp_path / "capture.json"
    monkeypatch.setattr(cli, "read_local_capability", lambda *_args: "synthetic-local-capability")
    monkeypatch.setattr(cli, "_read_sample", lambda *_args: next(rows))
    monkeypatch.setattr(cli, "sleep", lambda _delay: None)
    with pytest.raises(ValueError, match="venue_archive_observation_scope_changed"):
        cli.venue_command(
            Namespace(
                action="venue-capture",
                symbol="BTCUSDT",
                dataset_version="fixture",
                interval_ms=1000,
                samples=13,
                output=output,
                capability_socket=tmp_path / "fixture.sock",
                origin="http://127.0.0.1:8765",
            )
        )
    assert not output.exists()


def test_strategy_api_selects_configured_venue_and_publishes_comparison_atomically(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    archive, settings = tmp_path / "recorded.json", tmp_path / "costs.json"
    checksum = write_venue_archive(_archive(), archive)
    settings.write_text(json.dumps(_spec()))
    datasets = load_venue_datasets([(archive, settings)])
    with pytest.raises(ValueError, match="duplicate_strategy_dataset_version"):
        create_test_app(("BTCUSDT",), venue_datasets=datasets * 2)
    api = market_client(create_test_app(("BTCUSDT",), venue_datasets=datasets))
    data = api.get("/api/v1/research/strategies").json()["datasets"][0]
    assert (data["kind"], data["archive_bytes_sha256"], data["interval_ms"]) == ("market_events", checksum, 1000)
    assert not {"path", "settings", "candles"} & data.keys()
    prefix = f"/api/v1/research/strategy-performance/{data['dataset_version']}"
    post = "/api/v1/research/strategy-backtests"
    body = {
        "dataset_version": data["dataset_version"],
        "strategies": [{"strategy_id": name, "version": "0.1.0"} for name in data["strategy_ids"]],
    }
    assert api.post(post, json=body, headers={"Authorization": "Bearer invalid"}).status_code == 401
    assert api.post(post, json={**body, "settings": {}}).status_code == 422
    for incompatible in ("sma_cross", "volume_profile"):
        wrong = {**body, "strategies": [{"strategy_id": incompatible, "version": "0.1.0"}]}
        assert api.post(post, json=wrong).json()["detail"] == "strategy_dataset_incompatible"

    original = VenueReplay.compare_strategy

    def fail_second(self: VenueReplay, strategy: str, identity: dict[str, object]) -> dict[str, object]:
        if strategy == "order_book_imbalance":
            raise RuntimeError("fixture")
        return original(self, strategy, identity)

    with monkeypatch.context() as fault:
        fault.setattr(VenueReplay, "compare_strategy", fail_second)
        assert api.post(post, json=body).status_code == 503
        assert api.get(f"{prefix}/funding_basis/0.1.0").status_code == 404

    result = api.post(post, json=body)
    assert result.status_code == 200
    report = result.json()
    assert report["dataset"] == data and report["research_only"] is True and report["deployment_eligible"] is False
    for replay, strategy in zip(report["replays"], data["strategy_ids"], strict=True):
        assert replay["strategy_id"] == strategy
        native = replay["windows"][-1]
        assert (native["start_ms"], native["end_ms"], native["samples"]) == (_FIRST, _FIRST + 12_000, 12)
        assert "observation_expected_shortfall_95" in {row["name"] for row in native["metrics"]}
        assert api.get(f"{prefix}/{strategy}/0.1.0").json()["replays"] == [replay]
    assert api.post(post, json=body).json() == report
