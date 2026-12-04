"""Capture one continuous public Testnet order-book and trade tape."""

import asyncio
import json
from collections.abc import Mapping
from datetime import UTC, datetime
from hashlib import sha256
from importlib.resources import files
from pathlib import Path
from time import time_ns

from pydantic import TypeAdapter
from websockets.asyncio.client import ClientConnection

from .bybit_public_trades import parse_public_trade_batch
from .bybit_websocket import connect_bybit_websocket
from .market_data import BybitMarketDataAdapter
from .market_wire import decode_frame
from .research_evaluation import OpaqueRef, TestnetSymbol
from .research_history import artifact_digest
from .research_passive_archive import (
    MAX_CAPTURE_SECONDS,
    MAX_TAPE_BYTES,
    DepthRecord,
    PassiveArchive,
    TapeContinuity,
    TapeRecord,
    TapeTrade,
    TradesRecord,
    write_passive_archive,
)

_NS_SECOND = 1_000_000_000
_SUBSCRIBE_ID = "research-passive"
_CONNECT_SECONDS = 12
_HEARTBEAT_SECONDS = 15


def _depth(frame: Mapping[str, object], symbol: str, received: int) -> DepthRecord:
    data, kind = frame.get("data"), frame.get("type")
    if not isinstance(data, dict) or data.get("s") != symbol or kind not in ("snapshot", "delta"):
        raise ValueError("passive_capture_book_frame_invalid")
    return DepthRecord.model_validate_json(
        json.dumps(
            {
                "received_ns": received,
                "published_ms": frame.get("ts"),
                "matched_ms": frame.get("cts"),
                "update_id": data.get("u"),
                "sequence": data.get("seq"),
                "snapshot": kind == "snapshot",
                "bids": data.get("b"),
                "asks": data.get("a"),
            }
        )
    )


def _trades(frame: Mapping[str, object], symbol: str, received: int) -> TradesRecord:
    now = datetime.fromtimestamp(received // 1_000_000 / 1000, UTC)
    trades = parse_public_trade_batch(frame, symbol, now)
    return TradesRecord.model_validate(
        {
            "received_ns": received,
            "published_ms": frame.get("ts"),
            "trades": tuple(TapeTrade.from_public(trade) for trade in trades),
        }
    )


async def _receive(socket: ClientConnection, symbol: str, seconds: int) -> tuple[tuple[TapeRecord, ...], int]:
    topics = (f"orderbook.50.{symbol}", f"publicTrade.{symbol}")
    loop = asyncio.get_running_loop()
    setup_deadline = loop.time() + _CONNECT_SECONDS
    next_ping = loop.time() + _HEARTBEAT_SECONDS
    await socket.send(json.dumps({"req_id": _SUBSCRIBE_ID, "op": "subscribe", "args": topics}))
    accepted = TapeContinuity(symbol)
    records: list[TapeRecord] = []
    record_bytes = 0
    acknowledged = False
    deadline = setup_deadline
    ended_ns = None
    while True:
        wake_at = min(deadline, next_ping) if acknowledged and ended_ns is not None else setup_deadline
        try:
            async with asyncio.timeout_at(wake_at):
                raw = await socket.recv()
        except TimeoutError:
            if not acknowledged or ended_ns is None:
                raise ValueError("passive_capture_subscription_unavailable") from None
            if loop.time() >= deadline:
                break
            await socket.send('{"op":"ping"}')
            next_ping = loop.time() + _HEARTBEAT_SECONDS
            continue
        observed = time_ns()
        if ended_ns is not None and observed >= ended_ns:
            break
        frame = decode_frame(raw)
        if frame.get("op") == "subscribe":
            if acknowledged or frame.get("req_id") != _SUBSCRIBE_ID or frame.get("success") is not True:
                raise ValueError("passive_capture_subscription_refused")
            acknowledged = True
            continue
        if frame.get("op") in ("ping", "pong"):
            continue
        topic = frame.get("topic")
        if topic == topics[0]:
            record: TapeRecord = _depth(frame, symbol, observed)
        elif topic == topics[1]:
            trades = _trades(frame, symbol, observed)
            if ended_ns is None:
                continue  # A trade before the initial book cannot initialize replay.
            record = trades
        else:
            raise ValueError("passive_capture_unexpected_frame")
        checked = accepted.accept(record, deduplicate=True)
        if checked is not None:
            record_bytes += len(checked.model_dump_json()) + 1
            if record_bytes >= MAX_TAPE_BYTES:
                raise ValueError("passive_capture_byte_limit")
            records.append(checked)
        if ended_ns is None:
            deadline = loop.time() + seconds
            ended_ns = observed + seconds * _NS_SECOND
        if loop.time() >= next_ping:
            await socket.send('{"op":"ping"}')
            next_ping = loop.time() + _HEARTBEAT_SECONDS
    if not acknowledged or ended_ns is None:
        raise ValueError("passive_capture_subscription_unavailable")
    # Verify the connection is still live even if the selected market was quiet.
    await asyncio.wait_for(await socket.ping(), timeout=4)
    accepted.finish(ended_ns)
    return tuple(records), ended_ns


async def _record(symbol: str, seconds: int) -> tuple[tuple[TapeRecord, ...], int]:
    url = BybitMarketDataAdapter.TESTNET_URL
    socket = await connect_bybit_websocket(url, (url,), mode="capture")
    try:
        return await _receive(socket, symbol, seconds)
    finally:
        await socket.close()


def capture_passive_tape(symbol: str, label: str, seconds: int, output: Path) -> dict[str, object]:
    symbol = TypeAdapter(TestnetSymbol).validate_python(symbol)
    label = TypeAdapter(OpaqueRef).validate_python(label)
    if not 5 <= seconds <= MAX_CAPTURE_SECONDS:
        raise ValueError("passive_capture_duration_invalid")
    if output.exists() or output.is_symlink():
        raise ValueError("passive_capture_output_already_exists")
    records, ended_ns = asyncio.run(_record(symbol, seconds))
    package = files("quant_engine")
    implementation = artifact_digest(
        {
            name: sha256(package.joinpath(name).read_bytes()).hexdigest()
            for name in (
                "bybit_order_book.py",
                "bybit_public_trades.py",
                "bybit_websocket.py",
                "market_wire.py",
                "research_passive_archive.py",
                "research_passive_capture.py",
            )
        }
    )
    archive = PassiveArchive(
        dataset_version=label,
        symbol=symbol,
        source="bybit_testnet_public",
        capture_implementation_sha256=implementation,
        ended_ns=ended_ns,
        records=records,
    )
    return archive.identity(write_passive_archive(archive, output))
