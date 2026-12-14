"""Research archive commands and fixed, local DuckDB queries."""

import argparse
from collections.abc import Callable
from decimal import Decimal
from pathlib import Path

from quant_execution.bybit_klines import HOUR_MS

from .research_parquet import HistoricalArchive, read_archive, write_archive

ARCHIVE_ACTIONS = frozenset({"archive-pack", "archive-export", "archive-summary"})

_WINDOW_QUERY = """
SELECT
    count(*) AS candles,
    count(funding_rate) AS funding_events,
    min(start_ms) AS first_bar_ms,
    max(start_ms) AS last_bar_ms,
    first(open ORDER BY start_ms) AS first_open,
    last(close ORDER BY start_ms) AS last_close,
    min(low) AS low,
    max(high) AS high,
    sum(volume) AS volume,
    sum(funding_rate) AS funding_rate_sum
FROM historical_window
WHERE start_ms >= ? AND start_ms < ?
"""


def _summary(archive: HistoricalArchive, start_ms: int | None, end_ms: int | None) -> dict[str, object]:
    import duckdb

    first = archive.market.candles[0].start_ms if start_ms is None else start_ms
    end = archive.market.candles[-1].start_ms + HOUR_MS if end_ms is None else end_ms
    if not 0 < first < end <= 2**53 - 1 or first % HOUR_MS or end % HOUR_MS:
        raise ValueError("historical_archive_query_window_invalid")
    with duckdb.connect(
        config={
            "enable_external_access": "false",
            "autoinstall_known_extensions": "false",
            "autoload_known_extensions": "false",
            "lock_configuration": "true",
            "threads": "1",
        }
    ) as connection:
        connection.register("historical_window", archive.columns)
        result = connection.execute(_WINDOW_QUERY, [first, end])
        names = [field[0] for field in result.description]
        row = result.fetchone()
        if row is None:
            raise ValueError("historical_archive_query_result_unavailable")
    measurements = {
        name: format(value, "f") if isinstance(value, Decimal) else value
        for name, value in zip(names, row, strict=True)
    }
    return archive.identity() | {
        "query_engine": "duckdb",
        "query_engine_version": duckdb.__version__,
        "query_version": 1,
        "query_start_ms": first,
        "query_end_ms_exclusive": end,
        "measurements": measurements,
    }


def add_archive_commands(add_parser: Callable[..., argparse.ArgumentParser]) -> None:
    pack = add_parser("archive-pack", help="publish an immutable Parquet archive from historical JSON")
    pack.add_argument("--input", type=Path, required=True)
    pack.add_argument("--output", type=Path, required=True)
    export = add_parser("archive-export", help="verify a Parquet archive and export its exact original JSON")
    export.add_argument("--input", type=Path, required=True)
    summary = add_parser("archive-summary", help="query verified Parquet columns with DuckDB")
    summary.add_argument("--input", type=Path, required=True)
    summary.add_argument("--start-ms", type=int, help="inclusive UTC hour, by default the first bar")
    summary.add_argument("--end-ms", type=int, help="exclusive UTC hour, by default the last bar close")


def archive_command(args: argparse.Namespace) -> dict[str, object] | bytes:
    if args.action == "archive-pack":
        return write_archive(args.input, args.output).identity()
    archive = read_archive(args.input)
    if args.action == "archive-export":
        return archive.original
    return _summary(archive, args.start_ms, args.end_ms)
