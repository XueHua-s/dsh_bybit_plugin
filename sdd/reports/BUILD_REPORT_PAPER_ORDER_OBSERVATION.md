# Native paper order observation latency

Date 2026-11-23. The native paper process reports a measured interval from
local order dispatch to consumption of the first accepted, rejected or filled
worker event. The measurement uses the parent's monotonic clock and includes
the process pipe and polling delay. Pending timestamps are bounded by the
configured event capacity. The status initially reports null. It exposes no
order identity and does not change readiness or execution authorization.

The authenticated paper status carries the metric through the generated SDK
and the Host's status tool. The observation-only dashboard shows the last
value after a valid response. The client test covers a missing field,
a positive sample and rejection of a negative value. The Host process test
confirms a finite positive value after a fill from the actual native worker.

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked quant-engine-openapi --paper --output contracts/openapi/quant-paper.v1.json` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm sdk:generate` | 0 | Regenerated the paper OpenAPI document and TypeScript artifacts. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm nx run quant-engine:openapi-check` | 0 | Both API documents match their generators. |
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff passed and Pyright reported zero errors. |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_paper_process.py python/packages/quant-execution/tests/test_paper_runtime.py` | 0 | 17 tests passed, including live local paper subprocess checks for null before dispatch and a measured sample after a fill. |
| `pnpm --dir apps/dsh-plugin run typecheck:tests && pnpm --dir apps/dsh-plugin exec node test/client-paper.ts` | 0 | Dashboard validation and rendering passed. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify && pnpm --dir apps/dsh-plugin run test:paper-process` | 0 | TypeScript/SDK/Bundle verification and the isolated Host to native-worker proof passed. |

The public market engine still reports exchange order latency as unknown.
Measuring real venue submission or acknowledgement latency requires the
native Bybit adapter and a verified Testnet order lifecycle. The test
exercised only a synthetic paper service on loopback.

The Host process test passed again with a protected restart assertion that
the prior worker's sample was cleared. The isolated DSH lifecycle smoke
(`pnpm --dir apps/dsh-plugin run bundle:lifecycle`) also exited 0 on
0.2.2-rc.5. Both SBOM generation commands and `pnpm security:deps` exited 0.
The audit found no known dependency vulnerabilities and skipped six editable
workspace distributions. The scoped Gitleaks and `git diff --check` gates
passed.

Final-source `pnpm python:test` exited 0 with 565 passed, 11 warnings,
and a duration of 65.72 seconds.
