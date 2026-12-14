# Public market stream continuity

The Testnet market engine now ties ticker and 50-level book data to the connection that supplied the snapshot. Ticker timestamps and cross-sequences cannot move backwards within a stream. A book with malformed, crossed, or discontinuous updates becomes unavailable while the adapter obtains a new snapshot. Prices and sizes retain decimal precision from exchange frames to the authenticated API, generated TypeScript SDK, and DSH Host tool. The unsigned `bybit_get_market_data` tool also reads recent spot and linear trades with `kind: trades`. [Design](../features/DESIGN_PUBLIC_MARKET_STREAM_CONTINUITY.md) · [Runbook](../../docs/runbooks/engine-service.md)

## Verification

| Command or probe | Exit | Observed result |
| --- | ---: | --- |
| `uv run --project python --locked quant-engine-openapi --output contracts/openapi/quant-engine.v1.json` and `pnpm run sdk:generate` | 0 / 0 | Generated the versioned book route, response schema, and SDK types. The workspace OpenAPI and SDK drift checks passed. |
| `uv run --no-sync --project python --locked pytest -q python/apps/quant-engine/tests/{test_public_market_stream,test_market_data,test_market_data_validation,test_market_persistence,test_service}.py` | 0 | 86 passed. Coverage includes stale and orphan frames, old and new snapshots, stale and far-future exchange timestamps, exact decimal text, duplicate and gapped book updates, authorization, heartbeat, and missing initial depth. |
| `uv run --no-sync --project python --locked pyright python/apps/quant-engine` | 0 | Zero errors and warnings. |
| Inline `uv run --project python --locked python -` read-only Testnet probe using the real connector and authenticated in-process ASGI requests | 1 / 0 | The first probe hit a test-harness async-iteration error. The corrected probe observed 50 levels per side on BTCUSDT and ETHUSDT and advancing update IDs during 22 seconds of continuous connection. After closing that socket, ticker and depth returned HTTP 503 for both symbols; the second real connection restored 50-level responses. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | Official DSH 0.2.2-rc.5 CLI and Host lifecycle passed in temporary profiles on both the depth-only and final depth-plus-trades archives. It verified install, synthetic upgrade, downgrade, uninstall, invalid-archive rejection, and byte-for-byte preservation of fixture state, with zero exchange requests. |
| `pnpm run check` | 1 | Secret scan, build, formatting, lint, strict type checks, Bundle and contract checks, and npm audit passed. The Python dependency audit stopped on a PyPI read timeout. |
| `uv run --project python --locked --extra postgres pip-audit --skip-editable --timeout 45` with direct PyPI access | 0 | The retry completed and reported no known vulnerabilities. Six editable workspace distributions were skipped. |
| `pnpm run sbom` and `uv run --no-sync --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 / 0 | CycloneDX 1.6 inventories contain 234 npm and 100 Python components. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run test` | 0 | DSH workspace, SDK, process, and tooling checks passed. Pytest completed with 844 passed and 35 skipped. The focused 86-case run above covers the final ticker and depth changes. |
| `node apps/dsh-plugin/test/bybit-read-tools.ts` and inline `node --input-type=module -` Host probe against unsigned Testnet REST | 0 / 0 | The mock verified route, page size, precision, and symbol, side, and duplicate checks. The built Host returned three real trades for each of BTCUSDT spot and linear, with decimal price and size and descending match times. [Bybit recent trades](https://bybit-exchange.github.io/docs/v5/market/recent-trade) |
| `uv build --offline --project python --package bybit-quant-engine --wheel --out-dir <scratch>` | 0 | The wheel contains the market wire parser, order book, transport, service, and API route. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm run typecheck:tests` | 0 / 0 | Final TypeScript build, lint, strict typing, Bundle check, SDK and tooling tests passed. |
| `git diff --check` and `pnpm run security:secrets` | 0 / 0 | Whitespace and credential checks passed. |

Prometheus confirmed the already installed Desktop public-market runtime was ready. The updated archive was exercised in a temporary Profile. Signed Demo or Testnet order acceptance remains pending a verified, appropriately scoped operator credential for the selected account. Hosted CI and release are pending.

The public liquidation stream remains an open requirement. An inline `uv run --no-sync --project python --locked python -` probe exited 0 after Testnet acknowledged the BTCUSDT, ETHUSDT, and ROSEUSDT subscriptions. The 30-second sample recorded no liquidation rows. [Bybit liquidation feed](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation)

The subsequent liquidation increment completed the API and DSH implementation and verified real Testnet subscription recovery. Payload verification used fixtures because the observed Testnet windows were quiet. [Liquidation build report](BUILD_REPORT_PUBLIC_LIQUIDATIONS.md)
