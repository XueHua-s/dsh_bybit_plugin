"""Store a closed research input as verified Parquet without changing its byte identity."""

import hashlib
from dataclasses import dataclass
from pathlib import Path

import pyarrow as pa
import pyarrow.parquet as pq

from .bybit_operator_frame import parse_json_object
from .research_files import publish_file_once, read_file
from .research_history import HistoricalInput

_INPUT_BYTES = 4_194_304
_PARQUET_BYTES = 8_388_608
_MAX_ROWS = 4096
_FORMAT = b"bybit-quant-historical-v1"
_FORMAT_KEY = b"bybit_quant.archive_format"
_ORIGINAL_KEY = b"bybit_quant.original_input"
_DIGEST_KEY = b"bybit_quant.original_sha256"
_MARKET_NUMERIC = pa.decimal128(22, 12)
_SCHEMA = pa.schema(
    [
        pa.field("start_ms", pa.int64(), nullable=False),
        *(pa.field(name, _MARKET_NUMERIC, nullable=False) for name in ("open", "high", "low", "close", "volume")),
        pa.field("funding_rate", _MARKET_NUMERIC),
    ]
)


@dataclass(frozen=True, slots=True)
class HistoricalArchive:
    original: bytes
    market: HistoricalInput
    columns: pa.Table
    parquet_sha256: str

    def identity(self) -> dict[str, object]:
        return {
            "archive_format": _FORMAT.decode("ascii"),
            "parquet_sha256": self.parquet_sha256,
            "original_sha256": hashlib.sha256(self.original).hexdigest(),
            "dataset_version": self.market.dataset_version,
            "symbol": self.market.symbol,
            "source": self.market.source,
            "funding_interval_hours": self.market.funding_interval_hours,
        }


def _closed_input(source: bytes) -> HistoricalInput:
    market = HistoricalInput.model_validate(parse_json_object(source))
    market.require_closed()
    return market


def _columns(market: HistoricalInput) -> pa.Table:
    funding = {event.timestamp_ms: event.rate for event in market.funding}
    return pa.Table.from_pylist(
        [
            {
                "start_ms": row.start_ms,
                "open": row.open,
                "high": row.high,
                "low": row.low,
                "close": row.close,
                "volume": row.volume,
                "funding_rate": funding.get(row.start_ms),
            }
            for row in market.candles
        ],
        schema=_SCHEMA,
    )


def write_archive(source: Path, destination: Path) -> HistoricalArchive:
    """Publish a complete single-window Parquet document at an unused name."""
    if destination.suffix.lower() != ".parquet":
        raise ValueError("historical_parquet_destination_required")
    raw = read_file(source, _INPUT_BYTES)
    market = _closed_input(raw)
    columns = _columns(market)
    output = pa.BufferOutputStream()
    with pq.ParquetWriter(
        output, _SCHEMA, store_schema=False, compression="NONE", use_dictionary=False, write_page_checksum=True
    ) as parquet:
        parquet.add_key_value_metadata(
            {_FORMAT_KEY: _FORMAT, _ORIGINAL_KEY: raw, _DIGEST_KEY: hashlib.sha256(raw).hexdigest().encode("ascii")}
        )
        parquet.write_table(columns)
    encoded = output.getvalue().to_pybytes()
    if len(encoded) > _PARQUET_BYTES:
        raise ValueError("historical_parquet_size_invalid")
    publish_file_once(destination, encoded)
    return HistoricalArchive(raw, market, columns, hashlib.sha256(encoded).hexdigest())


def read_archive(path: Path) -> HistoricalArchive:
    """Verify the original document and require its columnar projection to match."""
    raw = read_file(path, _PARQUET_BYTES)
    with pq.ParquetFile(
        pa.BufferReader(raw),
        pre_buffer=False,
        thrift_string_size_limit=_PARQUET_BYTES,
        thrift_container_size_limit=128,
        schema_depth_limit=2,
        page_checksum_verification=True,
        arrow_extensions_enabled=False,
    ) as parquet:
        metadata = parquet.metadata.metadata
        if (
            metadata is None
            or metadata.keys() != {_FORMAT_KEY, _ORIGINAL_KEY, _DIGEST_KEY}
            or metadata[_FORMAT_KEY] != _FORMAT
            or parquet.metadata.num_row_groups != 1
            or not 1 <= parquet.metadata.num_rows <= _MAX_ROWS
            or parquet.metadata.num_columns != len(_SCHEMA)
            or not parquet.schema_arrow.equals(_SCHEMA)
        ):
            raise ValueError("historical_parquet_format_invalid")
        original = metadata[_ORIGINAL_KEY]
        if (
            not 1 <= len(original) <= _INPUT_BYTES
            or hashlib.sha256(original).hexdigest().encode("ascii") != metadata[_DIGEST_KEY]
        ):
            raise ValueError("historical_parquet_source_digest_mismatch")
        market = _closed_input(original)
        group = parquet.metadata.row_group(0)
        if group.num_rows != len(market.candles) or not 0 < group.total_byte_size <= len(raw):
            raise ValueError("historical_parquet_row_group_invalid")
        for index in range(group.num_columns):
            chunk = group.column(index)
            if (
                chunk.file_path
                or chunk.compression != "UNCOMPRESSED"
                or not 0 < chunk.total_uncompressed_size <= len(raw)
            ):
                raise ValueError("historical_parquet_column_layout_invalid")
        columns = parquet.read(use_threads=False)
        if not columns.equals(_columns(market)):
            raise ValueError("historical_parquet_values_mismatch")
    return HistoricalArchive(original, market, columns, hashlib.sha256(raw).hexdigest())


def historical_bytes(path: Path) -> bytes:
    """Use the original historical bytes for both JSON and verified Parquet inputs."""
    return read_archive(path).original if path.suffix.lower() == ".parquet" else read_file(path, _INPUT_BYTES)
