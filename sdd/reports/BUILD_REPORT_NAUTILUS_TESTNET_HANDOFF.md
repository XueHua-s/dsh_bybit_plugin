# Durable Nautilus Testnet handoff

Date 2026-11-23. Native dispatch and the final strategy handoff now have
distinct one-shot ledger events. The handoff transaction revalidates
generation, reconciliation revision, emergency protection, risk expiry and
reservation, and requires the original native dispatch claim. The engine
loads the canonical command and checks its original client ID before handing
it to the strategy on its owner loop. An ambiguous submit protects the
account and preserves the order identity for reconciliation.

The builder constructs the locked NautilusTrader 1.231.0 Bybit data and
execution clients without connecting. It uses explicit Testnet Linear
credentials, scoped instruments, zero configured HTTP retries and no
automatic spot repayment. The Strategy maps the raw exchange symbol onto the
cached qualified Nautilus instrument and measures local monotonic elapsed
time only when the same order produces a native acceptance with a venue ID.
The native acceptance measurement was verified in the Nautilus sandbox.

| Verification | Exit | Result |
|---|---:|---|
| `uv lock --project python --offline` | 0 | Declared the existing locked msgspec runtime as a direct dependency. |
| `uv run --project python --locked pytest -q -W error::pytest.PytestUnraisableExceptionWarning python/packages/quant-execution/tests/test_bybit_order_mapper.py python/apps/quant-engine/tests/test_bybit_admission.py python/packages/quant-data/tests/test_command_ledger.py` | 0 | 48 passed. Included pinned client construction, accepted native sandbox order and measured delay, durable original ID, refusal on duplicate or stale handoff, and protection after ambiguous submission. |
| `pnpm python:lint && pnpm python:typecheck && pnpm python:test` | 0 | Ruff and Pyright passed. All 591 tests passed. The remaining warnings are fastapi/Starlette's TestClient dependency deprecation and the pinned simulation's pandas timestamp deprecation. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript, SDK, Bundle and tooling verification passed. |
| `pnpm run sbom && uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Regenerated the npm and Python CycloneDX inventories. |
| `pnpm run security:deps` | 0 | The npm and Python audits reported no known vulnerabilities. Pip-audit skipped six editable workspace distributions. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` | 0 | No detected leaks in 36 commits. The separate redacted stdin scan of the task diff and new files also exited 0. |

The first full `pnpm python:test` run exited 1 when the Paper socket refusal
test hit its five-second subprocess timeout. The isolated test passed in
1.79 seconds. The next full run passed with an additional Nautilus actor
cleanup warning. After draining the sandbox actor tasks, the full gate passed
again and that warning was absent. Initial typing and formatting failures were
resolved before the final gate.

The cold-build and sandbox tests drain outstanding actor tasks before the
pinned node closes its loop. The actual Testnet execution process must own
that loop and serialize control and lifecycle. The pinned adapter sends
ordinary Testnet orders over the trade WebSocket. The HTTP retry setting
covers the HTTP client. WebSocket disconnect behavior and reconciliation of an
ambiguous send still require an end-to-end receipt, along with live venue
sends, cancellation, credential deployment and actual venue latency.
The [official Bybit integration overview](https://nautilustrader.io/docs/latest/integrations/bybit/)
describes Testnet separation. The installed 1.231.0 classes and sandbox/native
tests establish the concrete API used here.
