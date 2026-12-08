"""A finite public market tape retains queue inputs and rejects discontinuities."""

import asyncio
import json
import stat
from decimal import Decimal
from pathlib import Path
from time import time_ns

import pytest
from pydantic import ValidationError
from quant_engine.market_data import BybitMarketDataAdapter
from quant_engine.research_passive_archive import (
    DepthRecord,
    PassiveArchive,
    load_passive_archive,
    write_passive_archive,
)
from quant_engine.research_passive_capture import _record
from quant_engine.research_passive_replay import PassiveReplaySpec, run_passive_study
from websockets.asyncio.server import ServerConnection, serve

_SECOND_NS = 1_000_000_000
_RECEIVED = 1_700_000_000 * _SECOND_NS


def _depth(now: int, *, update: int, snapshot: bool) -> dict[str, object]:
    return {
        "topic": "orderbook.50.BTCUSDT",
        "type": "snapshot" if snapshot else "delta",
        "cts": now - 2,
        "ts": now - 1,
        "data": {
            "s": "BTCUSDT",
            "u": update,
            "seq": 500 + update,
            "b": [["100.0", "0.300"], ["99.0", "0.200"]] if snapshot else [["99.0", "0"]],
            "a": [["101.0", "0.400"]] if snapshot else [],
            "unused": "external metadata",
        },
    }


def _trade(now: int, identity: str, *, size: str = "0.050") -> dict[str, object]:
    return {"s": "BTCUSDT", "T": now - 3, "i": identity, "p": "100.0", "v": size, "S": "Sell", "seq": 529, "BT": False}


def _archive(records: list[dict[str, object]]) -> PassiveArchive:
    return PassiveArchive.model_validate_json(
        json.dumps(
            {
                "dataset_version": "fixture",
                "symbol": "BTCUSDT",
                "source": "offline_fixture",
                "capture_implementation_sha256": "1" * 64,
                "ended_ns": _RECEIVED + 2 * _SECOND_NS,
                "records": records,
            }
        )
    )


def _archive_depth(offset: int, update: int, *, snapshot: bool) -> dict[str, object]:
    received = _RECEIVED + offset * 1_000_000
    source = _depth(received // 1_000_000, update=update, snapshot=snapshot)
    depth = source["data"]
    assert isinstance(depth, dict)
    return {
        "kind": "depth",
        "received_ns": received,
        "matched_ms": source["cts"],
        "published_ms": source["ts"],
        "snapshot": snapshot,
        "update_id": update,
        "sequence": depth["seq"],
        "bids": depth["b"],
        "asks": depth["a"],
    }


def test_archive_revalidates_timeline_and_cannot_replace_a_published_tape(tmp_path: Path) -> None:
    start, delta = _archive_depth(0, 30, snapshot=True), _archive_depth(100, 31, snapshot=False)
    archive = _archive([start, delta])
    assert isinstance(archive.records[0], DepthRecord) and len(archive.records[0].bids) == 2
    path = tmp_path / "valid.json"
    digest = write_passive_archive(archive, path)
    assert load_passive_archive(path) == (archive, digest)
    assert stat.S_IMODE(path.stat().st_mode) == 0o600
    with pytest.raises(FileExistsError):
        write_passive_archive(archive, path)
    assert load_passive_archive(path) == (archive, digest)
    for left, right in (
        (start, _archive_depth(100, 32, snapshot=False)),
        (start, _archive_depth(100, 1, snapshot=True)),
        (delta, _archive_depth(200, 32, snapshot=False)),
        (start, _archive_depth(0, 31, snapshot=False)),
        (start, delta | {"asks": [["99.9", "1.0"]]}),
    ):
        with pytest.raises((ValidationError, ConnectionError)):
            _archive([left, right])


def test_capture_keeps_full_book_and_deduplicates_prints_across_packets(monkeypatch: pytest.MonkeyPatch) -> None:
    async def handler(sock: ServerConnection) -> None:
        request = json.loads(await sock.recv())
        assert request["op"] == "subscribe"
        assert request["args"] == ["orderbook.50.BTCUSDT", "publicTrade.BTCUSDT"]
        now = time_ns() // 1_000_000
        await sock.send(json.dumps(_depth(now, update=30, snapshot=True)))
        await sock.send(json.dumps({"op": "subscribe", "success": True, "req_id": request["req_id"]}))
        print_one, print_two = _trade(now, "trade-1"), _trade(now, "trade-2")
        batch = {"topic": "publicTrade.BTCUSDT", "ts": now, "type": "snapshot"}
        await sock.send(json.dumps(batch | {"data": [print_one]}))
        await sock.send(json.dumps(batch | {"data": [print_one, print_two]}))
        await sock.send(json.dumps(_depth(time_ns() // 1_000_000, update=31, snapshot=False)))
        await sock.wait_closed()

    async def scenario() -> None:
        async with serve(handler, "127.0.0.1", 0) as server:
            port = next(iter(server.sockets)).getsockname()[1]
            monkeypatch.setattr(BybitMarketDataAdapter, "TESTNET_URL", f"ws://127.0.0.1:{port}")
            records, end = await _record("BTCUSDT", 1)
        tape = PassiveArchive(
            dataset_version="fixture",
            symbol="BTCUSDT",
            source="offline_fixture",
            capture_implementation_sha256="1" * 64,
            ended_ns=end,
            records=records,
        )
        assert [record.kind for record in tape.records] == ["depth", "trades", "trades", "depth"]
        assert all("unused" not in record.model_dump_json() for record in records)
        prints = [trade for record in tape.records if record.kind == "trades" for trade in record.trades]
        assert [(trade.trade_id, trade.side, trade.sequence) for trade in prints] == [
            ("trade-1", "Sell", 529),
            ("trade-2", "Sell", 529),
        ]

    asyncio.run(scenario())


def _archive_trade(
    offset: int, side: str, price: str, size: str, *, matched_offset: int | None = None
) -> dict[str, object]:
    received = _RECEIVED + offset * 1_000_000
    matched = _RECEIVED // 1_000_000 + (offset - 2 if matched_offset is None else matched_offset)
    return {
        "kind": "trades",
        "received_ns": received,
        "published_ms": received // 1_000_000 - 1,
        "trades": [
            {
                "trade_id": f"trade-{offset}",
                "matched_ms": matched,
                "sequence": 1000 + offset,
                "side": side,
                "price": price,
                "size": size,
                "block": False,
                "rpi": None,
            }
        ],
    }


@pytest.mark.parametrize("strategy", ["grid", "market_making"])
def test_tape_runs_native_policies_with_deterministic_order_and_fill_evidence(strategy: str) -> None:
    tape = _archive(
        [
            _archive_depth(0, 30, snapshot=True),
            _archive_trade(100, "Sell", "100.0", "0.325"),
            _archive_trade(125, "Sell", "100.0", "0.400", matched_offset=-5),
            _archive_depth(150, 31, snapshot=False),
            _archive_depth(200, 32, snapshot=False),
            _archive_trade(250, "Buy", "100.5", "0.050"),
            _archive_depth(300, 33, snapshot=False),
        ]
    )
    spec = PassiveReplaySpec.model_validate_json(
        json.dumps(
            {
                "strategy": strategy,
                "instrument": {
                    "price_increment": "0.1",
                    "size_increment": "0.001",
                    "min_quantity": "0.001",
                    "max_quantity": "10",
                    "min_notional": "1",
                },
                "initial_cash": "1000",
                "exposure_fraction": "0.5",
                "maker_fee_bps": "2",
                "quote_budget_usdt": "5",
                "spread_ticks": 5,
                "grid_levels": 1,
                "refresh_ms": 50,
                "funding_interval_hours": 8,
                "settled_funding": [],
            }
        )
    )
    report = run_passive_study(tape, "2" * 64, spec)
    assert report == run_passive_study(tape, "2" * 64, spec)
    assert report["research_only"] is True and report["deployment_eligible"] is False
    assumptions = report["assumptions"]
    assert isinstance(assumptions, dict) and assumptions["skipped_trade_counts"]["before_last_book_observation"] == 1
    trace = report["trace"]
    assert isinstance(trace, dict)
    assert trace["fills"][0]["side"] == "BUY"
    assert trace["fills"][0]["quantity"] == Decimal("0.025")
    lifecycle = trace["order_lifecycle"]
    assert lifecycle[-1]["status"] == "canceled" and lifecycle[-1]["timestamp_ns"] == tape.ended_ns
    if strategy == "grid":
        assert [event["side"] for event in trace["fills"]] == ["BUY", "SELL"]
        assert trace["fills"][1]["quantity"] == Decimal("0.025")
        assert trace["marks"][-1]["position"] == 0
        assert (
            next(event for event in lifecycle if event["key"] == "buy-0" and event["status"] == "canceled")[
                "timestamp_ns"
            ]
            < next(event for event in lifecycle if event["key"] == "sell-0" and event["status"] == "accepted")[
                "timestamp_ns"
            ]
        )
    else:
        assert len(trace["fills"]) == 1
        assert trace["marks"][-1]["position"] == Decimal("0.025")
        bid_events = [event["status"] for event in lifecycle if event["key"] == "bid"]
        assert bid_events[:6] == ["submitted", "accepted", "maker_fill", "canceled", "submitted", "accepted"]
