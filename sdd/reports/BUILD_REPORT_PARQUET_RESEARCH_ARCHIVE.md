# Parquet research archive and DuckDB analysis

The research CLI now archives a bounded closed-candle window as Parquet, reads it through the existing research paths and queries its verified columns in DuckDB. The file contains exact decimal OHLCV and funding values. It also retains the original JSON bytes for evidence tied to their SHA-256. The artifact writer refuses an existing output path. Read failures preserve the source file and the operator's original evidence. [Archive runbook](../../docs/runbooks/strategy-research-approval.md#archive-and-query-historical-research-inputs)

## Public archive proof

From an installed wheel, the research scheduler accepted a Parquet copy of the registered BTCUSDT model's original training input. It resumed from the prior evidence in a disposable SQLite backup and committed the next public Testnet review at `2026-11-26 00:00 UTC`. The new input had 314 hourly candles and 39 settled funding events. The exported archive reproduced the exact recorded JSON bytes. DuckDB `2.0.1` matched the source arithmetic over the last 24 hours and three settlements, including `270.148` volume and a `-0.009990` rate sum. Native strategy replay and the purged model study returned byte-identical reports from JSON and Parquet, with network access denied for both local runs. [Machine receipt](evidence/parquet-research-archive-2026-11-26.json) · [DuckDB LTS release](https://www.duckdb.org/2026/11/20/announcing-duckdb-201)

A network-disabled Linux arm64 container installed the new engine and DuckDB wheels locally. The unprivileged Runtime exported the same source bytes. It reproduced the native replay and model-study files byte for byte against the macOS receipt. [Machine receipt](evidence/parquet-research-archive-2026-11-26.json)

## Verification

| Command | Exit | Result |
| --- | ---: | --- |
| `uv lock --project python` and `uv sync --project python --locked --all-groups --extra postgres` | 0 | Resolved and installed the locked DuckDB dependency. |
| `pytest -q --tb=short python/apps/quant-engine/tests/test_research_parquet.py` | 0 | Six tests passed. Tests include exact decimal and source-byte round trip, half-open window queries, matching native reports, malformed archives and rejected replacement. |
| `pnpm run python:typecheck` | 0 | No errors or warnings. |
| `quant-engine-research archive-pack`, `model-schedule --template`, `archive-export`, `archive-summary`, `replay` and `model-study` using installed wheels | 0 | Registered training input identity, live public collection and network-denied replay/query parity proved. |
| `docker build --network none` and `docker run --network none --read-only --user 65532:65532` with the locally built engine and checksum-verified locked DuckDB wheel | 0 | Linux exactly matched the macOS report digests. The initial probe exposed the archive's private mode after a root-owned fixture copy and was corrected by assigning ownership to the runtime UID. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 833 Python tests passed, 35 skipped. Bundle, SDK, schema and secret gates passed. Both dependency audits reported no known vulnerabilities. |
| `pytest -q` using the exact PostgreSQL selectors from `.github/workflows/ci.yml` | 0 | 35 passed against local PostgreSQL 17.12, using the new locked environment. |
| `pnpm run sbom` and `python python/packages/quant-data/scripts/sbom.py` in the locked audit environment | 0 | Both inventories were regenerated and the Python SBOM includes DuckDB 2.0.1. |

## Remaining acceptance

The proof covers closed historical inputs and local analytics for the research data plane. The installed broker lifecycle, venue acceptance and delivery requirements remain tracked in the current architecture audit. [Current acceptance audit](ARCHITECTURE_IMPLEMENTATION_AUDIT_2026-11-19.md#current-acceptance-summary)
