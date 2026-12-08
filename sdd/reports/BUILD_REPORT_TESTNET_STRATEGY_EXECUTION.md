# Build report for bounded Testnet strategy execution

2026-11-23. Direct build against [Define](../features/DEFINE_BYBIT_AI_QUANT.md)
and [Design](../features/DESIGN_TESTNET_STRATEGY_EXECUTION.md).

The DSH background Agent selects reviewed symbols during a currently
authorized Testnet cycle. The separate local submission principal queues
the request in SQLite. The independent owner recomputes and records the
allocation, derives a rounded IOC increase, and rechecks the target against
the final signed account book. Independent risk and the existing Nautilus
handoff retain order authority. The per-grant attempt budget and entry
revision remain mandatory. Request and plan evidence are retained by the
database. A restart reads the durable native order identity without replaying
prior-generation strategy work.

The full process proof uses the built DSH Host, a controlled Agent, the
real private capability and HTTP boundaries, and Nautilus sandbox execution.
The test confirmed one `0.001` quantity fill, denial of an observation-only
token at submission, extra-field and foreign-Origin rejection, original-ID
replay, conflicting-input refusal, attempt cap, freeze, plan immutability,
and recovery with the grant removed. The test reenacts the commit gap
between native handoff and final strategy-receipt write. Restart now permits
rebinding the same loopback port after the previous listener exits.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-openapi --testnet --output contracts/openapi/quant-testnet.v1.json` and `pnpm sdk:generate` | 0 | Generated the typed submission and receipt SDK |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check` | 0 | Checked all three FastAPI contracts against the workspace |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Build, lint, SDK, unit, Bundle and tooling checks |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Typechecked the packaged-Host process assertions |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | Nine native status, plan and strategy request process tests passed |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py` | 0 | Standalone repeat with the actual built Host passed |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff checks and formatting passed. Pyright reported zero errors. |
| `pnpm python:test` | 0 | 664 tests passed with 11 upstream deprecation warnings |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official DSH CLI and Host proved install, upgrade, rollback, failed-update recovery and removal with six synthetic state files preserved. The default package registered receipt observation and left proposal submission disabled. |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Scans found no known third-party vulnerabilities. Python skipped six editable workspace distributions. Both inventories regenerated. |
| Task-patch `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow`, `gitleaks git --redact --no-banner --ignore-gitleaks-allow`, and `git diff --check` | 0 | No leaks or whitespace errors |

Initial attempts found the old migration head assertions, a TypeScript
status-code mismatch, and a same-port restart failure after a request. The
final runs passed after correction. An initial combined Host test stopped
the Agent submission at the entry gate. The isolated repeat and a second
combined uncached run passed. The tests retained the gate and never bypassed
the grant or entry revision.

## Migration and recovery

`uv run --project python --locked python -` executed `upgrade_sqlite` on a
disposable initialized SQLite file, seeded a synthetic trade event at
`0007_native_execution_state`, and applied `0008_native_strategy_requests`.
Readback confirmed revision `0008`, the new table, and the existing trade
event. `restore_sqlite` copied the verified pre-migration backup to a new
destination. Its SHA-256, revision `0007`, and original trade count agreed.
The first setup attempts failed on an uninitialized file and a missing
synthetic audit timestamp. The corrected rehearsal exited 0. No active
database was targeted.

## Open acceptance

Authenticated Bybit Testnet venue execution and recovery, automated
reductions and two-phase reversals, continuous evaluation of the production
model, and the broader original research and deployment requirements remain
open. Mainnet retains its closed trading boundary. This work used no live
exchange credentials or order requests. No commit or remote push was made.
