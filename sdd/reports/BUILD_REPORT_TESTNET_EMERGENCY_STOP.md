# Testnet emergency freeze and stop build report

## Metadata

| Attribute | Value |
| --- | --- |
| Date | 2026-11-23 |
| Feature | Durable Testnet emergency freeze and managed-order stop |
| Brainstorm | [Bybit AI Quant](../features/BRAINSTORM_BYBIT_AI_QUANT.md) |
| Define | [Bybit AI Quant](../features/DEFINE_BYBIT_AI_QUANT.md) |
| Design | [Emergency stop](../features/DESIGN_TESTNET_EMERGENCY_STOP.md) |

## Mode Selection

Direct implementation in the current worktree. Cross-process tests use
isolated migrated databases, recorded Bybit responses and actual Nautilus
sandbox orders. The operator control process carries no Bybit credentials.

## Summary and files changed

| Area | Files and behavior |
| --- | --- |
| Journal | `native_entry_control.py`, `native_ledger.py`, `native_recovery.py` retain the account-wide latch independently of connection state and protect new approvals |
| Operator control | `bybit_control_cli.py`, `bybit_entry_gate.py`, `local_database_lock.py`, engine `pyproject.toml` serialize the local control command and final opening handoff |
| Native worker | `bybit_owner.py`, `bybit_operator_order.py`, `bybit_operator_cancel.py`, `bybit_stop_drain.py` bind entries to a revision and cancel verified prior managed orders through the existing durable native path |
| Verification | `test_bybit_emergency_control.py` exercises the installed control CLI and separate worker including restart and protected reduction |
| Operator docs | English and Chinese READMEs, Testnet runbook and architecture audit |

The previous worker protected individual action windows. It had no
durable account-wide stop or cross-process ordering for a freeze. The
existing Alembic schema supports the new journal events. No operator
database was migrated.

## Verification results

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-testnet-control --help` | 0 | Installed CLI exposes status, freeze, stop and resume |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_emergency_control.py python/packages/quant-data/tests/test_native_position_exit.py` | 0 | 7 focused tests passed |
| `pnpm python:lint` | 0 | Ruff checks and formatting passed |
| `pnpm python:typecheck` | 0 | Pyright reported zero errors, warnings or information items |
| `pnpm python:test` | 0 | 655 tests passed, with 11 existing dependency deprecation warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Bundle, TypeScript, generated SDK and tooling checks passed |
| `pnpm run security:deps` | 0 | No known third-party vulnerabilities found. The Python scan skips six editable workspace packages |
| `pnpm run sbom` | 0 | npm CycloneDX regenerated |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Python CycloneDX regenerated |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` | 0 | 36 commits scanned with no findings |
| Tracked patch and untracked task files piped to `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow` | 0 | No findings |
| `git diff --check` | 0 | Tracked diff passed whitespace validation |

## Acceptance evidence

- The control process froze and resumed while a worker waited for signed
  instrument preflight. The original opening authorization then failed
  closed. A fresh frame carrying the resumed revision filled in Nautilus.
- Online and offline stop requests each canceled a prior managed sandbox
  order by its original identity. Restart preserved the stop and the
  durable cancellation. Resume was denied while the offline stop had
  unresolved orders.
- The frozen worker still completed a separately authorized reduce-only
  sandbox order. The freeze revision stayed unchanged.

## Open acceptance

Authenticated Testnet venue acceptance and connecting the DSH scheduler
to the same execution latch remain open. The stop operates on the selected
Testnet session and verified native scope. Orders handed to Nautilus
before a stop can still reach the venue and require reconciliation. The
automatic drain waits for complete signed evidence and a matching native
cache while the freeze continues to block entries.
No operator credentials were loaded, no Bybit order was sent, and there
was no commit or push.
