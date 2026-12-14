# Testnet restart and admission reconciliation fence

Date 2026-11-23. Starting a new account generation now atomically records
account protection and moves any possibly sent native Testnet commands to
`reconciliation_required`. It retains their client order IDs, cumulative fills
and reservations. The append-only command ledger records the transition. A
second restart does not create a duplicate event.

Generation changes and native dispatch claims write through the same account
row inside their SQLite transactions. Activation uses a generation/revision
compare-and-set while checking the durable command states. A fresh complete
account snapshot no longer clears the fence on its own when an earlier
dispatch remains unresolved. Risk admission retains the evidence binding
captured before its evaluation. Local preflight evidence is bound to an
account generation and discarded on restart.

| Verification | Exit | Observation |
|---|---:|---|
| `uv run --project python --locked pytest -q python/packages/quant-data/tests/test_command_ledger.py python/packages/quant-data/tests/test_reconciliation_store.py python/apps/quant-engine/tests/test_bybit_admission.py` | 0 | 53 passed. Concurrent restart and claim preserved the winning transaction, and the possibly sent command could not replay. A fixture observation of venue rejection permitted activation. Risk computed against an older revision was refused. A new generation required a fresh preflight. |
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff accepted 130 files. Pyright reported zero errors. The first typecheck exited 1 on the SQLAlchemy result annotation, which was corrected. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript, Bundle, OpenAPI SDK drift and tooling checks passed. |
| `pnpm security:deps` | 0 | No known dependency vulnerabilities reported. pip-audit skipped the six editable workspace distributions. |
| `pnpm run sbom` and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both CycloneDX inventories were regenerated. |

The rejection used by the acceptance test is a fixture ledger observation.
The native Bybit private-stream adapter still needs to supply authenticated
venue outcomes and settle reservations. These tests used isolated SQLite and
made no exchange requests. They do not verify PostgreSQL concurrency,
automatic live reconciliation or real venue order latency.

`pnpm python:test` exited 0 with 567 passed and 11 dependency warnings in
65.12 seconds. The focused claim/restart race test also passed five additional
invocations. `git diff --check` and the redacted change scan
(`gitleaks stdin --redact=100 --no-banner`) exited 0.
