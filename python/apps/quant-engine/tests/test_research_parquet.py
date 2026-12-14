"""Verify archival integrity and production research command compatibility."""

import hashlib
import json
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from quant_engine.bybit_operator_frame import require_object
from quant_engine.research_parquet import historical_bytes, read_archive, write_archive
from quant_engine.research_strategy_api import load_strategy_datasets
from quant_execution.bybit_klines import HOUR_MS
from test_research_approval_process import _receipt, _review
from test_research_history import _input


def test_archive_commands_verify_source_bytes_and_query_exact_hourly_values(tmp_path: Path) -> None:
    source, target = tmp_path / "input.json", tmp_path / "history.parquet"
    data = _input()
    rows, funding = data["candles"], data["funding"]
    assert isinstance(rows, list) and isinstance(funding, list)
    rows[0]["volume"] = "0.000000000001"
    original = (json.dumps(data, indent=2) + "\n\n").encode()
    source.write_bytes(original)
    pack = ("archive-pack", "--input", str(source), "--output", str(target))
    receipt = _receipt(_review(*pack))
    assert receipt["original_sha256"] == hashlib.sha256(original).hexdigest()
    parquet = target.read_bytes()
    assert receipt["parquet_sha256"] == hashlib.sha256(parquet).hexdigest()
    export = _review("archive-export", "--input", str(target))
    assert export.returncode == 0 and export.stdout == original
    assert load_strategy_datasets([source]) == load_strategy_datasets([target])
    assert _review(*pack).returncode == 1
    assert target.read_bytes() == parquet and not list(tmp_path.glob(".research-archive-*"))

    summary = _receipt(_review("archive-summary", "--input", str(target)))
    measurements = require_object(summary["measurements"])
    assert measurements["candles"] == len(rows)
    assert measurements["funding_events"] == len(funding)
    start = rows[0]["start_ms"]
    one_hour = _receipt(
        _review("archive-summary", "--input", str(target), "--start-ms", str(start), "--end-ms", str(start + HOUR_MS))
    )
    assert one_hour["measurements"] == {
        "candles": 1,
        "funding_events": 1,
        "first_bar_ms": start,
        "last_bar_ms": start,
        "first_open": "100.000000000000",
        "last_close": "100.000000000000",
        "low": "99.000000000000",
        "high": "101.000000000000",
        "volume": "0.000000000001",
        "funding_rate_sum": "0.000200000000",
    }
    assert _review("archive-summary", "--input", str(target), "--start-ms", str(start + 1)).returncode == 1

    args = ("replay", "--strategy-id", "sma_cross", "--input")
    baseline, archived = _review(*args, str(source)), _review(*args, str(target))
    assert baseline.returncode == archived.returncode == 0 and archived.stdout == baseline.stdout


@pytest.mark.parametrize("alteration", ["source", "columns", "compressed", "truncated"])
def test_archive_rejects_invalid_envelopes(tmp_path: Path, alteration: str) -> None:
    source, valid, altered = tmp_path / "input.json", tmp_path / "window.parquet", tmp_path / "altered.parquet"
    source.write_text(json.dumps(_input()))
    expected = write_archive(source, valid)
    if alteration == "truncated":
        altered.write_bytes(valid.read_bytes()[:-10])
    else:
        with pq.ParquetFile(valid) as reader:
            columns = reader.read()
            metadata = reader.metadata.metadata
        assert metadata is not None
        if alteration == "source":
            metadata[b"bybit_quant.original_input"] = expected.original + b"\n"
        if alteration == "columns":
            index = columns.schema.get_field_index("volume")
            columns = columns.set_column(
                index,
                columns.schema.field(index),
                pa.array([Decimal(1)] * columns.num_rows, columns.schema[index].type),
            )
        with pq.ParquetWriter(
            altered, columns.schema, store_schema=False, compression="ZSTD" if alteration == "compressed" else "NONE"
        ) as writer:
            writer.add_key_value_metadata(metadata)
            writer.write_table(columns)
    with pytest.raises(ValueError):
        historical_bytes(altered)


def test_archive_rejects_unclosed_data_and_input_symlinks(tmp_path: Path) -> None:
    source, target = tmp_path / "input.json", tmp_path / "history.parquet"
    data = _input()
    future = int(datetime(2099, 1, 1, tzinfo=UTC).timestamp()) * 1000
    candles, funding = data["candles"], data["funding"]
    assert isinstance(candles, list) and isinstance(funding, list)
    offset = future - candles[0]["start_ms"]
    for candle in candles:
        candle["start_ms"] += offset
    for event in funding:
        event["timestamp_ms"] += offset
    source.write_text(json.dumps(data))
    with pytest.raises(ValueError, match="historical_candle_not_closed"):
        write_archive(source, target)
    assert not target.exists()

    source.write_text(json.dumps(_input()))
    write_archive(source, target)
    symlink = tmp_path / "alias.parquet"
    symlink.symlink_to(target)
    with pytest.raises(OSError):
        read_archive(symlink)
