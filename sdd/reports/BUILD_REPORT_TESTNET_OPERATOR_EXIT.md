# Testnet operator position exit build report

## Metadata

| Attribute | Value |
| --- | --- |
| Date | 2026-11-23 |
| Feature | Testnet operator reduction and full-position close |
| Brainstorm | [Bybit AI Quant](../features/BRAINSTORM_BYBIT_AI_QUANT.md) |
| Define | [Bybit AI Quant](../features/DEFINE_BYBIT_AI_QUANT.md) |
| Design | [Operator position exit](../features/DESIGN_TESTNET_OPERATOR_EXIT.md) |

## Mode Selection

Direct build in the current workspace under the user's continuation.
Runtime verification used isolated SQLite databases and a pinned Nautilus
sandbox with signed Bybit fixtures.

## Summary and files changed

| Area | Files and behavior |
| --- | --- |
| Trusted launch | `bybit_operator_exit.py`, `bybit_operator_frame.py`, `bybit_operator_order.py`, `bybit_owner.py`, `bybit_owner_bootstrap.py` restrict an expiring action to one verified position, size and instrument |
| Execution | `bybit_native_node.py`, `native_handoff.py`, and `admission.py` gate exact side and native cache size and retain a sole native IOC reduce-only handoff |
| Evidence and risk | `bybit_projection.py`, `bybit_report_reader.py`, `bybit_reconciliation.py`, `bybit_http_provider.py`, `bybit_risk_reference.py` preserve signed one-way index, recent evidence, maximum order size and signed reduce-only confirmation. `position_exit.py` checks executable price, slippage, spread, depth, notional and fee balance |
| Durability | `commands.py`, `ledger.py`, `native_ledger.py`, `native_position_exit.py`, `native_settlement.py`, and `native_recovery.py` persist the bounded exit, forbid competing orders, fence new exposure and expire unsent exit reservations safely on restart |
| Verification | `test_bybit_operator_exit.py` and `test_native_position_exit.py` exercise the production CLI path, native execution, authorization mismatch, durable settlement and recovery |
| Operator docs | English and Chinese READMEs, Testnet runbook, architecture audit |

The command's expected position quantity is additive to its canonical
payload. Prior order fingerprints remain valid. The existing Alembic 0007
schema holds the new journal facts. Migrations ran only against isolated
test targets.

## Drift detected

The existing protected worker could submit or cancel but had no separately
authorized route to reduce or close a position. The new launch mode keeps
the account protected, and verifies balance, signed rules, execution costs
and the exact position at the ledger and native boundaries.

## Verification results

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-testnet --help` | 0 | Installed launcher exposes the mutually exclusive exit approval |
| `uv run --project python --locked pytest -q python/packages/quant-data/tests/test_native_position_exit.py` | 0 | Three durable-boundary tests passed |
| `pnpm python:lint` | 0 | Ruff checks and formatting passed |
| `pnpm python:typecheck` | 0 | Pyright reported zero errors, warnings or information items |
| `pnpm python:test` | 0 | 651 tests passed, with 11 existing dependency deprecation warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Bundle, TypeScript, generated SDK and tooling checks passed |
| `pnpm run security:deps` | 0 | No known third-party vulnerabilities found. Six editable workspace packages were skipped by the Python scan |
| `pnpm run sbom` | 0 | npm CycloneDX regenerated |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Python CycloneDX regenerated |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` | 0 | 36 commits scanned with no findings |
| Tracked diff and untracked task files piped to `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow` | 0 | No findings |
| `git diff --check` | 0 | Tracked diff passed whitespace validation |

## Acceptance evidence

- The protected worker submitted a partial reduction from a sandbox
  position, and a separate full close reached a flat signed position
  projection. Both orders settled as IOC reduce-only under their original
  IDs, and a replacement process returned the stored receipt.
- A changed position size or side, hedge-mode position and excessive
  notional failed closed. A report without the signed reduce-only flag
  could not settle the original exit.
- An exit that never acquired a dispatch claim expired on generation
  change. The ledger released its reservation and preserved its audit.

The initial storage test fixture tried to migrate a zero-length SQLite
file. Initializing the test database via SQLite resolved the fixture issue.
No formal external review was performed.

## Open acceptance

Authenticated Testnet reductions and closes, global emergency freeze,
and automated Host execution remain open. No operator credentials were
loaded, no Bybit order was sent, and there was no commit or push.
