# Testnet strategy and target planning build report

2026-11-23. Direct build in the current working tree against the existing
[Define](../features/DEFINE_BYBIT_AI_QUANT.md) and the
[strategy planning design](../features/DESIGN_TESTNET_STRATEGY_PLAN.md).

The private launcher frame binds reviewed built-in strategy versions to
the native Testnet profile, account and session. The engine checks the
parameter digest, approved evaluation reference and review metrics. It
reads a canonical 128-candle hourly window from the fixed unsigned Bybit
Testnet Kline route, then joins recent native funding and a fresh signed
reconciliation. The planner computes targets using launcher-owned gross,
symbol and turnover ceilings. It preserves unselected positions and the
separate phases of a reversal. An entry revision or private generation
change while fetching evidence invalidates the plan.

The Testnet read API, generated SDK and DSH tool expose the candidate scope,
result and provenance. `quant_brief` can attach a native advisory plan for
an approved subset. Existing simulated decisions retain their normal path.
The implementation adds no migrations or exchange permissions.

One full run reproduced a timing-dependent emergency-control receipt
during signed preflight. Entry dispatch already refused the order. The
owner now checks the control revision as soon as signed preflight returns
and again after acquiring risk estimates, preserving the revocation reason
and avoiding further signed reads once revocation is observed.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-openapi --testnet --output contracts/openapi/quant-testnet.v1.json` | 0 | Exported the Testnet OpenAPI contract without a listener |
| `pnpm sdk:generate` | 0 | Generated Testnet SDK types and runtime schema |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check` | 0 | All three checked-in engine contracts match their FastAPI apps |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript lint, build, typechecks, unit and SDK tests, Bundle closure and tooling checks |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Host test sources typechecked |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache` | 0 | Actual built Host and isolated Nautilus sandbox owner returned the target plan, validated its scope and withheld it after a freeze |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 1, 0, 0 | Initial run started the probe before the official HMR service was ready. After the probe declared HMR as an injection requirement, install, upgrade, failed-update restore, downgrade and removal passed twice with state preservation. The Host checked registration of the new strategy tool. |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_emergency_control.py python/apps/quant-engine/tests/test_bybit_strategy_plan_process.py` | 0 | 11 targeted tests, including an in-flight authorization revocation and rejection of plan results from an older entry revision |
| `pnpm python:lint` | 0 | Ruff checks and format check passed on the final source |
| `pnpm python:typecheck` | 0 | Pyright reported no errors, warnings or information items |
| `pnpm python:test` | 1, 0, 0 | The first run recorded 661 passes and the emergency receipt mismatch. The final run after the entry checks passed all 663 tests with 11 dependency deprecation warnings. |
| `uv run --project python --locked python -` | 0 | Direct public Kline compatibility probe obtained 128 contiguous closed BTCUSDT Testnet candles with a resolver that aborts if invoked |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects` | 0 | Nx discovered all nine projects |
| `pnpm run security:deps` | 0 | No known third-party vulnerabilities. Python audit skipped six editable workspace packages. |
| `pnpm run sbom` | 0 | Regenerated the npm CycloneDX inventory |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Regenerated the Python CycloneDX inventory |
| `git diff --check` and task-patch `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow` | 0 | No whitespace or credential findings |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` | 0 | 36 commits scanned without findings |

## Remaining acceptance

This path produces advisory plans. Durable proposal acceptance, historical
selection cooldown, independent review-artifact production, the link from
a fresh plan into native order admission, and signed venue tests are open.
No exchange credentials or write requests were used. No commit or push.
