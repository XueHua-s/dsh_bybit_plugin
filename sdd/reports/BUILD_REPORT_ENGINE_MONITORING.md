# Public market ingress and native order monitoring

2026-11-23. Progress on AT-011 and verification of the original
observability requirements.
[Public service design](../features/DESIGN_ENGINE_SERVICE.md) ·
[Native acceptance latency design](../features/DESIGN_TESTNET_ACCEPTANCE_LATENCY_STATUS.md)

The public service's default WebSocket connector now uses a direct
connection. The English and Chinese setup commands initialize a disposable
market database, migrate it and pass the required `--database` argument.
The `quant-engine:serve` Nx target forwards the explicit caller arguments.

The authenticated native Testnet observation response exposes the most
recent order acceptance elapsed time from the Nautilus node. The generated
SDK validates the finite, nonnegative value and accepts earlier responses
that omit it. The current DSH dashboard displays the measurement when
available. The built Host test observes the measurement through the
private broker and confirms a new native generation starts with null.

## Public Testnet receipt

Public BTCUSDT and SOLUSDT tickers arrived over the current engine CLI's
direct Testnet WebSocket at 07:59 UTC. The local status was ready, with
11 parsed events, zero queue depth and both exchange lags below 0.22
seconds at the checkpoint. It reported 274,497,536 bytes of RSS and
measured process CPU time. SQLite retained both public symbol projections
and zero execution commands. Uvicorn confirmed application shutdown
on SIGTERM. The signal was reflected as child exit `-15`.

The initial public process verification exited 1 after it failed to reach
readiness. A bare connection also exited 1: the library discovered a
system SOCKS proxy and lacked the optional SOCKS client. A direct public
connection obtained both symbols. The actual engine repeated that result
after the transport change. Local evidence is under the ignored path
`python/apps/quant-engine/dist/research/public-engine-health-20261123`.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `sqlite3 <new database> 'PRAGMA user_version=0'` and `pnpm db:upgrade <database>` | 0 | Prepared a temporary migrated market projection database |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python -` to launch `quant-engine`, query health and provenance, then stop it | 0 | Checked both live provenance routes, readiness metrics, durable rows, integrity and completed shutdown |
| `uv run --project python --locked quant-engine-openapi --testnet --output contracts/openapi/quant-testnet.v1.json` and `pnpm run sdk:generate` | 0 | Regenerated the checked-in Testnet schema and TypeScript client |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TypeScript, Bundle, tooling and offline schema checks passed |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | 14 process tests passed, including the authenticated latency value and recovered-node null through the built Host |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:serve --args='--help' --output-style=static` | 0 | The actual engine CLI received arguments through Nx |
| `pnpm python:lint`, `pnpm python:typecheck` and `pnpm python:test` | 0 | Ruff and Pyright passed. 713 Python tests passed with 271 upstream warnings. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Official lifecycle and fixture state preservation passed in temporary DSH profiles. Generated-code isolation passed. |
| `pnpm run security:deps`, `pnpm run sbom` and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Scanners reported no known dependency vulnerabilities. Six editable Python packages were excluded. SBOMs list 200 npm and 93 Python components. |

The native latency test used Nautilus sandbox orders. Authenticated Bybit
venue execution and recovery need their own acceptance evidence.
