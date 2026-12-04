# Signed Testnet report acquisition and reconciliation

Date 2026-11-23. The engine can now pull a Unified wallet snapshot, USDT-linear
positions and open orders, then recover a possibly sent local order by its
original client ID. Realtime lookup falls back to order history when needed.
The reader verifies the account identity before collecting reports, binds one
credential resolution to the batch, follows bounded cursors, and validates
order and execution IDs. Only known fields enter the reconciliation evidence.
Read scope is limited to fixed Testnet GET routes, up to 32 tracked orders
and ten pages per report. The batch enforces a shared elapsed-time budget
alongside the per-request transport timeout.

Missing history leaves order coverage incomplete. A mismatched identity
protects the session without advancing the stored revision. REST data does
not assert that the private stream is healthy, and applying a complete
batch does not activate the account. Test transport fixtures exercised both
the healthy and unhealthy private-stream inputs and confirmed original-ID
settlement only in the completed case.

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest -q python/packages/quant-execution/tests/test_bybit_http_provider.py python/apps/quant-engine/tests/test_bybit_admission.py python/packages/quant-execution/tests/test_bybit_reconciliation.py python/packages/quant-data/tests/test_reconciliation_store.py` | 0 | 59 passed. Included signed route assertions, cursor cycle rejection, history fallback, fill mapping, identity protection, missing coverage and restarted native ledger settlement. |
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff and Pyright passed. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript, SDK, tooling and Bundle verification passed. |
| `pnpm security:deps` | 0 | No known dependency vulnerabilities reported. pip-audit skipped six editable workspace distributions. |

This verifies the request and response contract through captured synthetic
HTTPS requests. Deployment provisioning, an authenticated private WebSocket
owner and live Testnet reads are still pending. Older orders beyond
venue report availability remain unresolved. Signed venue writes are absent
from this path.

Official sources
[Open orders](https://bybit-exchange.github.io/docs/v5/order/open-order),
[order history](https://bybit-exchange.github.io/docs/v5/order/order-list),
[trade history](https://bybit-exchange.github.io/docs/v5/order/execution), and
[positions](https://bybit-exchange.github.io/docs/v5/position).

Final-source `pnpm python:test` exited 0 with 579 passed and 11 warnings
in 69.37 seconds. Both SBOM generation commands, `git diff --check`, and
the redacted Gitleaks change scan exited 0.
