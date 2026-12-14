# Testnet native order report settlement

Date 2026-11-23. Complete normalized Testnet order and execution reports now
join to a durable native command scoped to its account session and original
client order ID. The store verifies venue-order binding, symbol, side,
original quantity and confirmed aggregate fills. It shrinks the exposure
reservation after a partial fill and releases it after a terminal outcome.
The order retains its original ID and the append-only command ledger records
distinct progress. The separate native-event table still contains only
explicit private events.

Settlement shares the account-generation write fence with dispatch and restart.
A savepoint rolls back all command and reservation changes from a conflicting
revision. The snapshot is retained as incomplete with a sanitized protection
reason and its original report digest so identical input can be replayed
without applying anything again. Conflicting venue identities, uncorrelated
fills and duplicate trade identities within a revision are rejected.
A report with no outcome for a possibly sent order cannot resolve that order.

| Verification | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest -q python/packages/quant-execution/tests/test_bybit_reconciliation.py python/packages/quant-data/tests/test_reconciliation_store.py python/packages/quant-data/tests/test_command_ledger.py` | 0 | 64 passed. Real projector and migrated SQLite fixtures exercised partial fill, fill and cancel settlement, unchanged identity, duplicate replay, malformed or conflicting reports, and rollback of another order in the same revision. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript, Bundle, generated SDK and tooling gates passed. |
| `pnpm security:deps` | 0 | No known vulnerabilities reported. pip-audit skipped six editable workspace distributions. |
| `pnpm run sbom` and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both CycloneDX inventories regenerated. |

All order and execution evidence in these tests was synthetic. The real
authenticated Bybit report producer, exchange order acknowledgement latency,
and live restart reconciliation still require integration and Testnet evidence.

Final-source `pnpm python:test` exited 0 with 574 passed and 11 warnings
in 62.46 seconds. `pnpm python:lint && pnpm python:typecheck`,
`git diff --check`, and the redacted Gitleaks change scan exited 0.
