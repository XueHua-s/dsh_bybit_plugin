# Testnet operator cancellation build report

## Metadata

| Attribute | Value |
| --- | --- |
| Feature | Testnet operator cancellation |
| Date | 2026-11-23 |
| Brainstorm | [Bybit AI Quant](../features/BRAINSTORM_BYBIT_AI_QUANT.md) |
| Define | [Bybit AI Quant](../features/DEFINE_BYBIT_AI_QUANT.md) |
| Design | [Operator cancellation](../features/DESIGN_TESTNET_OPERATOR_CANCEL.md) |
| Status | Implemented and exercised offline. Authenticated venue acceptance remains open. |

## Mode Selection

Direct build in the current workspace under the user's standing continuation.
The change crosses the CLI, durable account fence and pinned native adapter.
An isolated database and sandbox were used for runtime testing.

## Summary

An expiring launcher approval names one original order command. The worker
checks its key permissions, reconciles fresh signed reports, and matches the
original strategy, instrument, side, venue ID and quantities in the Nautilus
cache. SQLite journals freeze and cancel before handoff. Order settlement
continues through the signed REST and private stream, preserving prior fills
and reservations until the signed outcome is terminal.

## Task Execution and Files Changed

| Area | Changes | Evidence |
| --- | --- | --- |
| Durable cancel authority | `native_cancel.py`, `native_recovery.py` | Append-only freeze and cancel claims, replay protection, blocked activation while unresolved |
| Worker and launcher | `bybit_operator_cancel.py`, `bybit_operator_frame.py`, `bybit_operator_order.py`, `bybit_owner.py`, `bybit_owner_bootstrap.py` | Mutually exclusive single-order and cancel approvals, canonical scope and expiry, protected receipts |
| Execution | `bybit_preflight.py`, `bybit_native_node.py` | Signed key checks, native order recovery and cached identity checks |
| Verification | `test_bybit_operator_cancel.py`, `test_bybit_operator_order.py`, `test_bybit_owner_process.py`, `test_bybit_order_mapper.py` | Sandbox, pinned adapter restart projection and migrated SQLite regressions |
| Operator docs | English and Chinese READMEs, Testnet runbook, architecture audit | Launcher fields, receipt meanings, and remaining acceptance |

The code uses the existing Alembic revision 0007 emergency journal. No
production migration was run. The test process applies migrations to an
isolated SQLite file before starting either worker.

## Drift Detected

The architecture required protected explicit cancellation, while the
previous worker supported a single IOC submission. The launcher now
supports an explicit cancel command for an existing order. Global stop
controls and separately authorized reduction or closing remain open.

## Verification Results

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-testnet --help` | 0 | Packaged CLI shows mutually exclusive order and cancel approvals |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_operator_cancel.py python/apps/quant-engine/tests/test_bybit_operator_order.py python/packages/quant-execution/tests/test_bybit_order_mapper.py` | 0 | 25 focused tests passed, including terminal private event persistence and native cache restoration |
| `pnpm python:lint` | 0 | Ruff checks and formatting passed |
| `pnpm python:typecheck` | 0 | Pyright reported zero errors, warnings or information items |
| `pnpm python:test` | 0 | Final full rerun passed 643 tests with 11 existing dependency deprecation warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Bundle, TypeScript, generated SDK and tooling checks passed |
| `pnpm run security:deps` | 0 | No known third-party vulnerabilities found. The Python scanner skips six editable workspace packages |
| `pnpm run sbom` | 0 | npm CycloneDX regenerated |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Python CycloneDX regenerated |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` | 0 | 36 commits scanned with no findings |
| Tracked diff and untracked task files piped to `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow` | 0 | No findings |
| `git diff --check` | 0 | Tracked diff passed whitespace validation |

## Acceptance Test Verification

| Requirement | Result |
| --- | --- |
| AT-014 Nautilus is the exchange command authority | Local native cancel used the actual sandbox. The pinned adapter recovered the original client and venue order IDs from an injected native report. |
| AT-015 Uncertain outcome retains original identity | Replacement process returned the prior cancel claim. New exposure remained fenced while the target order was unresolved. |
| AT-016 Session and environment separation | Scoped authorization and ledger lookup are Testnet-only. The native cancel uses the configured instrument and matching strategy. |
| AT-022 Emergency lifecycle | Verified freeze-before-cancel and partial fill preservation locally. Global emergency control, separate position reduction, and closing remain open. |

## Advisor Ledger

No formal external review was performed.

## Issues Encountered

Initial fixture verification queried the upper-case normalized ledger state
in the append-only private stream table. The fixture now checks that table's
preserved venue state. The focused suite passed with the corrected query.

## Deviations from Design

None within the operator cancellation slice.

## Final Status

Local implementation and sandbox acceptance completed. Authenticated Bybit
Testnet cancellation, broader emergency controls, and autonomous DSH
execution still require acceptance. No operator credentials were loaded,
no exchange commands were sent, and there was no commit or push.
