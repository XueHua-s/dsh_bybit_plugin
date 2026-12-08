# Recorded market-event replay verification

`quant-engine-research venue-capture` and `venue-replay` now carry five installed venue rules from live observations into an offline Nautilus IOC replay. The archive records one symbol, one acknowledged connection and an input digest for every capture. The replay retains the archive and assumptions, applies causal delays against exchange book timestamps, allocates bounded displayed depth, and records the simulated order, fill and funding evidence for each partition. [Design](../features/DESIGN_VENUE_ARCHIVE_REPLAY.md) · [Operator runbook](../../docs/runbooks/strategy-research-approval.md#replay-recorded-market-events)

## Public Testnet acceptance

The installed wheel captured 17 `BTCUSDT` observations at a 1,500 ms cadence from 19:13:35.858 to 19:13:59.871 UTC on 2026-11-26. Ticker, open-interest, book and trade inputs were ready for all 17 observations. The observed liquidation window stayed quiet. The instrument request returned a 0.10 price increment, 0.001 quantity increment and minimum quantity, a 5 USDT minimum notional and a 480-minute funding interval. [Bybit instruments](https://bybit-exchange.github.io/docs/v5/market/instrument)

The continuous comparison had 16 decisions and one final mark. Each strategy had 15 ready delayed decisions, eight of which had nonzero simulated depth. Orders with any fill include the partial orders in the next column.

| Strategy | Orders with a simulated fill | Partial orders |
| --- | ---: | ---: |
| Funding basis | 7 | 6 |
| Open-interest momentum | 0 | 0 |
| Liquidation imbalance | 0 | 0 |
| Order-book imbalance | 2 | 1 |
| Trade volume profile | 8 | 8 |

Two independent CLI processes produced byte-identical reports. The temporary archive SHA-256 was `fa0a6e3bd96ce0d5337a7506b2cbec320160ffac02a5894a653f918ab8c4d6fc`. The report SHA-256 was `c84f6d3fb48084e11454be5d138a6d73d044bfe56f06c7a088f8420186b03fb0`. Both temporary files were removed with the scratch environment. The recorded interval had no funding settlement. The dedicated replay test separately asserted both sides of a settlement on carried inventory with a settlement mark different from the book midpoint. The live receipt establishes public capture and reproducible simulated execution over this window. Longer independent research and prospective evidence are required for strategy evaluation.

## Verification commands

| Command | Exit | Observed result |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q -x --tb=short` with venue archive, Parquet, metrics, venue API, candle replay and native replay selectors | 0 | 27 passed and one opt-in compiled Host case skipped. This covers archive permissions, refusal to overwrite, tampered inputs, missing settlements, separate partition inventory, causal delay, depth duplication and native partial fills. |
| `uv run --project python --locked quant-engine-openapi --output contracts/openapi/quant-engine.v1.json` and `pnpm run sdk:generate` | 0 | Regenerated the OpenAPI and TypeScript SDK with the optional observation-start field. |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline`, migrate a disposable SQLite database, then launch installed `quant-engine` and run `quant-engine-research venue-capture` and `venue-replay` | 0 | The installed market engine refused anonymous observation with HTTP 401. The same-user capability produced the real public capture above at mode `0600`. The process handled SIGTERM and removed its capability socket. The external requests used public Testnet market endpoints. |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | Official DSH CLI 0.2.2-rc.5 exercised install, upgrade, downgrade and removal in disposable Profiles. The Host also rejected a malformed archive and retained state and tool availability. Exchange requests were zero. |
| `pnpm run sbom` and `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 | Generated portable CycloneDX inventories with 234 npm and 100 Python components. |
| `uv lock --project python --check --offline` | 0 | Resolved the existing lock with 102 packages. |
| `pnpm exec nx show projects` | 0 | Discovered all nine applications and packages. |
| `uv sync --project python --locked --all-packages --all-groups --extra postgres --no-editable --offline` followed by `python -m pytest -q -x --tb=short` with the 31 `postgres-schema` CI selectors | 0 | The installed wheels passed all 39 tests against disposable PostgreSQL 17.12. The run emitted 97 dependency deprecation warnings and removed the container. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | Passed secret and dependency scans, formatting, type checks, Bundle verification, OpenAPI and SDK checks, TypeScript tests, and the full default Python run. Pytest reported 938 passes, 39 PostgreSQL skips and 469 dependency deprecation warnings in 577.39 seconds. The separate PostgreSQL acceptance covered all 39 skips. The Python dependency audit excluded the six editable workspace distributions. |
| `python/.venv/bin/quant-engine-research venue-replay-schema` and validate the runbook JSON with `VenueReplaySpec.model_validate_json` | 0 | Confirmed the CLI schema and the seventeen-observation example. |

The first lint run found unused imports and an import-order issue. These were corrected and covered by the workspace check. The Strategy Center still exposes live venue evidence and the strategy catalog. Browsing and running recorded market-event comparisons there remains pending. Signed Testnet acceptance, hosted CI and publication also remain pending.
