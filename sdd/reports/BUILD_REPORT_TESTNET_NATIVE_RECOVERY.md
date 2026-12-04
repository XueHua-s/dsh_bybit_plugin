# Protected native Testnet owner recovery

2026-11-23. Implemented the recovery path in
[Design](../features/DESIGN_TESTNET_NATIVE_RECOVERY.md) against
[Define](../features/DEFINE_BYBIT_AI_QUANT.md).

The independent CLI now rebuilds a failed Nautilus node under an exclusive
database lock. The default budget is two replacements per launch. The worker
protects the account and closes the prior listener, private stream and native
node before retrying. Each replacement verifies identity, advances the
reconciliation generation, and issues a new observation capability. Operator
actions and strategy grants apply to the first attempt only. The
status API and DSH card expose the native restart count.

The process fixture ran an authorized order through Nautilus Sandbox and
withheld the exact signed order and execution reports across a simulated
transport loss. The replacement kept the original dispatch behind the
reconciliation fence, denied the old observation and proposal capabilities,
and settled the same ledger order only after its matching reports became
available. The ledger and strategy queue each retained one original request.
Other process tests verified the lock during backoff, bounded retry exhaustion,
and graceful SIGTERM shutdown during backoff. The built DSH Host obtained the
replacement's status and advisory plan through the updated generated SDK.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-openapi --testnet --output contracts/openapi/quant-testnet.v1.json` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm sdk:generate` | 0 | Regenerated the local Testnet contract and TypeScript artifacts |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Plugin and SDK builds, lint, type checking, unit, Bundle and tooling gates |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Matched all three FastAPI contracts |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | All 14 Testnet process tests passed with the built Host probe enabled |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py -k native_restart` | 0 | Reconciled the unresolved order across native replacement and read the recovered status through the built Host |
| `pnpm --dir apps/dsh-plugin exec node --experimental-strip-types --input-type=module` with a stdin React rendering check | 0 | Engine card rendered the connected native state and restart count, and accepted an older response without the counter |
| `uv run --project python --locked quant-engine-testnet --help` | 0 | Installed workspace CLI lists the 0–3 restart-limit option |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff and Pyright passed |
| `pnpm python:test` | 0 | 671 tests passed with 11 upstream deprecation warnings on the final run |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official DSH 0.2.2-rc.5 temporary-profile install, upgrade, rollback, failed-upgrade recovery and removal preserved synthetic state |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | No known dependency vulnerabilities reported, six editable workspace packages skipped by the Python audit, and both SBOMs regenerated |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow`, working patch and scoped untracked files via `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow`, and `git diff --check` | 0 | Secret scans reported no findings and the tracked patch passed whitespace checks |

An initial version of the unresolved-order fixture returned a linear payload
for every order query, including the collateral checks for other categories.
Preflight rejected it before dispatch. That focused test and the concurrent
full Python run exited 1. The corrected fixture preserves the ordinary signed
responses and withholds only exact-order report lookups. The focused rerun
passed with the original production gates active.

## Open acceptance

Exchange-authenticated Bybit Testnet recovery and service-supervisor recovery
after a kill still require venue or deployment acceptance. The broader
research and promotion lifecycle and production-model evaluation are open.
This stage used an offline sandbox and disposable SQLite databases. No active
profile, live order, user database migration, commit or push was involved.
