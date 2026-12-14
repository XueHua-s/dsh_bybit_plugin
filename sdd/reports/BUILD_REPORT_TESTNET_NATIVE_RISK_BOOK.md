# Signed Testnet risk book and atomic admission

Date 2026-11-23. Native admission captures the complete account revision,
active reservations, last approval and private activity under the same
SQLite account fence used for reconciliation. A new approval rechecks the
risk-book version under that fence before it creates a command or reservation.
Existing ledger receipts retain their original identities. An active command
without a local reservation blocks new risk capture.

The evaluator now gets equity and margin from signed USDT capital and gross
long and short positions from the signed position report. The Bybit reader
records when it acquired the mark, leverage and liquidation fields. A complete
portfolio still blocks admission if an open venue order lacks a matching
client ID, symbol, side and remainder in the ledger. Pending-order estimates
must cover every local reservation, at least at its durable notional. Sources
still provide loss history, projected liquidation and correlation estimates.
[Bybit position fields](https://bybit-exchange.github.io/docs/v5/position)
and [open-order fields](https://bybit-exchange.github.io/docs/v5/order/open-order).

The concurrent regression uses independent SQLite engines. Both writers
read the same empty book. One commits a reservation and the other fails the
version check with no second command row. The engine admission fixture then
evaluates an order against a populated book and vetoes it on gross exposure.
Additional fixtures check gross long and short exposure, USD-only reports,
missing position risk fields, bad remainders and absent estimates.

The first focused run failed while preparing an empty SQLite test file for
backup. Initializing the isolated file before migration resolved the failure.
The initial Ruff run exited 1 for import ordering. The final gate used the
corrected fixture and imports.

| Verification | Exit | Result |
|---|---:|---|
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff and Pyright passed. |
| `uv run --project python --locked pytest -q -W error::pytest.PytestUnraisableExceptionWarning python/packages/quant-data/tests/{test_native_risk_book,test_command_ledger}.py python/packages/quant-execution/tests/test_bybit_{reconciliation,report_reader}.py python/apps/quant-engine/tests/{test_bybit_admission,test_bybit_private_stream,test_native_risk_context}.py` | 0 | 66 passed, including the concurrency and signed risk context regressions. |
| `pnpm python:test` | 0 | 613 passed. The 11 warnings were existing Starlette and pandas deprecations. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | DSH Bundle, TypeScript, SDK and tooling gates passed. |
| `pnpm run sbom && uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both CycloneDX inventories regenerated. |
| `pnpm run security:deps` | 0 | No known vulnerabilities reported. pip-audit skipped six editable workspace distributions. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` and a separate redacted scan of tracked changes and new task files | 0 | No secrets detected. |
| `git diff --check` | 0 | No whitespace errors. |

Authenticated Testnet order entry and cancellation, the production estimates
source, and the end-to-end venue lifecycle require separate acceptance. The
optional native process continues to operate with the account protected.
