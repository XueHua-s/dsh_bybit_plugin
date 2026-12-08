# Independent native Testnet owner

Date 2026-11-23. The previous owner handled signed reconciliation, and the
native node was only cold-built. The explicit `--native-symbol` option now
starts the pinned Nautilus node in the reconciliation worker's main event loop
under its existing SQLite lock. The worker verifies the configured Testnet UID
against signed REST before handing the same in-memory credentials to the node.
The account stays protected while the owner reports connectivity and metrics.

The owner checks the three pinned adapter sockets and strategy state. The
native failure test observes a connected node, injects loss, reads the durable
protection reason and starts a replacement against the same database. SIGTERM
completes the worker's shutdown rather than bypassing it through Nautilus's
own signal handler. Process status exposes native queues, reconciliation
duration, process CPU and peak RSS. Order acceptance latency remains nullable.

Nautilus 1.231.0 refused `bypass_logging=True` in a fresh live node. The final
builder uses component filtering and the CLI routes raw native stdout/stderr
away from its structured status and sanitized error channels. The subprocess
test injects fixture credential text at the native descriptors and verifies
that the status streams stay usable and the error stream stays clean.

| Verification | Exit | Result |
|---|---:|---|
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff and Pyright pass. |
| `uv run --project python --locked pytest -q -W error::pytest.PytestUnraisableExceptionWarning python/packages/quant-execution/tests/test_bybit_order_mapper.py python/apps/quant-engine/tests/test_bybit_owner_process.py` | 0 | 19 passed. Covers disconnected construction of the three pinned Bybit sockets, native sandbox order acceptance, Testnet worker startup and protected shutdown, identity refusal, startup timeout, loss and recovery. |
| `pnpm python:test` | 0 | 595 passed. Remaining warnings are the existing Starlette and pandas dependency deprecations. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript, DSH Bundle, SDK and tooling checks passed. |
| `uv run --project python --locked quant-engine-testnet --help` | 0 | The installed entry point documents the optional repeatable native scope flag. |
| `pnpm run sbom && uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Regenerated both CycloneDX inventories. |
| `pnpm run security:deps` | 0 | No known npm or Python dependency vulnerabilities reported. pip-audit skipped six editable workspace packages. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` and separate redacted stdin scan of tracked changes plus new task files | 0 | No secrets detected in history or task files. |
| `git diff --check` | 0 | No whitespace errors. |

The worker fixtures use a real Nautilus sandbox node and simulated Testnet REST
and private WebSocket evidence. Authenticated Bybit connection and its venue
behavior require a separate Testnet receipt. Activation, order controls and
cancellation remain open, together with actual venue latency and reconnect
behavior under an in-flight submission.

On 2026-11-29, the documented OAuth-backed observer connected to the actual
Testnet private WebSocket and completed signed REST reconciliation. Two
graceful starts used one disposable migrated SQLite database. The protected
session advanced from generation 1 and revision 1 to generation 3 and revision 2.
Order submission and post-order reconciliation still require account admission.
[Testnet observation receipt](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-11-29-oauth-连接说明与签名复验)

The same date, the installed `quant-engine-bybit-owner start --environment testnet
--native-symbol BTCUSDT` observer reached `connected` on the actual Bybit Testnet
with NautilusTrader 1.231.0 (exit 0). The runtime's three socket checks passed for
market data, private reports and the order transport connection. The temporary
SQLite ledger recorded complete signed reconciliation at revision 2 in generation
1 and stayed protected. Both queue measurements were zero. The acceptance-latency
field awaits an actual order. SIGTERM closed the process and removed its observation
socket. The OAuth file matched its original bytes. [Live reconnect and telemetry](BUILD_REPORT_TESTNET_PRIVATE_STREAM.md#2026-11-29-live-disconnect-in-process-recovery-and-readiness)
