# Testnet strategy reductions and reversals

2026-11-23. Implemented against [Define](../features/DEFINE_BYBIT_AI_QUANT.md)
and [Design](../features/DESIGN_TESTNET_STRATEGY_TRANSITIONS.md).

The trusted launcher can authorize bounded IOC reductions and two-leg
reversals. A reversal records two native order identities. The owner checks
the exact filled closing quantity, signed position evidence, Nautilus
flatness, and the entry-policy cooldown before it refreshes the strategy.
Independent risk still evaluates the opening leg. The first sandbox run
reached the independent `trading_cooldown` veto after a completed close.
The owner now waits using the same trade clock as independent admission.

Process fixtures produced a partial position reduction, a full close and
opposite entry, a freeze before the opposite entry, and a restart after the
close with the original opening authorization still provisioned. The freeze
and restart fixtures kept signed flatness unavailable until after the
interruption. Neither generated an opening command. The positive reversal
used two distinct persisted orders, and observation recovered both fills
after restart. The TypeScript SDK fixture preserves separate close and
entry states while the entry is pending.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-openapi --testnet --output contracts/openapi/quant-testnet.v1.json` and `pnpm sdk:generate` | 0 | Generated the Testnet action scope and separate leg receipt |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Checked all three FastAPI contracts |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Build, lint, type checking, Bundle, unit, SDK and tooling checks |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | 13 process checks, including all four sandbox transition scenarios |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py` | 0 | Repeat of the built Host path with prompt checks for the action scope and opening-leg receipt |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_strategy_transitions_process.py python/apps/quant-engine/tests/test_native_risk_context.py` | 0 | 10 tests passed after the cooldown correction and before the restart scenario was added |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff and Pyright passed |
| `pnpm python:test` | 0 | 668 tests passed with 11 upstream deprecation warnings |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 temporary-profile CLI and Host lifecycle preserved synthetic state through upgrade, rollback, failed upgrade and removal |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Dependency audits reported no known vulnerabilities. The Python audit skipped six editable workspace packages. Both SBOMs regenerated. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow`, task files and patch scanned via `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow`, and `git diff --check` | 0 | No secret findings or tracked whitespace errors |

## Migration and budget rehearsal

`uv run --project python --locked python -` ran `upgrade_sqlite` on a
disposable database from `0008_native_strategy_requests` to
`0009_strategy_reversals` and ran `restore_sqlite` to a fresh path. The new
table and pre-existing synthetic trade were present after migration. The
verified backup copy retained revision `0008`, the synthetic trade, and the
receipt SHA-256. A separate invocation of the same Python command exercised
the grant parser. It accepted two single-order attempts at the fixture
ceiling and one two-leg attempt, and rejected two two-leg attempts over
24 USDT. Both invocations exited 0.

## Open acceptance

Authenticated Bybit Testnet venue execution and recovery, including partial
reversal-close outcomes from the exchange, require external acceptance.
Production-model evaluation and the research/promotion lifecycle are open.
No exchange order, active-profile mutation, active database migration, commit
or remote push occurred during this stage.
