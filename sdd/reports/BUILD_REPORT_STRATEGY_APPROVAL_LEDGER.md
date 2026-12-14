# Research evaluation and Testnet approval ledger

2026-11-23. Built against [Define](../features/DEFINE_BYBIT_AI_QUANT.md) and
[Design](../features/DESIGN_STRATEGY_APPROVAL_LEDGER.md).

`quant-engine-research` accepts bounded evaluation JSON and retains each
canonical report in SQLite. A scoped approval event records the evaluation
digest, review reference and revision. Rollback appends a new event restoring
a prior approved evaluation. The Testnet owner matches every roster entry for
the granted symbols to its current approved evaluation, review, installed
built-in implementation and selector inputs before it starts the native node.
The owner lock prevents changes to its approval view while it remains active.

Process tests exercised incomplete evidence, a mismatched implementation,
training/testing overlap, a stale expected revision, a profile scope mismatch,
and a superseded roster. The rollback test preserved the earlier evidence
and proved that a previous roster requires the new rollback review reference.
The built Host-to-Nautilus sandbox workflow refused a launcher-only roster
before opening the account and then worked through the approved report path.
Tests retained the existing independent risk, finite execution grant and
entry-control gates.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_approval_process.py` | 0 | Two CLI, immutable history, rollback, scope and temporal evidence tests passed |
| `uv run --project python --locked quant-engine-research schema` | 0 | Installed workspace command exported the schema for draft and complete reports |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | TypeScript build, lint, types, unit and SDK, Bundle and tooling checks |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Matched all three unchanged FastAPI contracts |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | All 14 Testnet process tests passed with the built Host probe |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff and Pyright passed after replacing adjacent-pair `zip` with `pairwise` |
| `pnpm python:test` | 0 | 673 tests passed with 11 upstream deprecation warnings |
| `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Pinned container denied host-file access, network and a writable root for the generated-code fixture |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 official disposable CLI and Host lifecycle preserved synthetic state |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Dependency scans found no known vulnerabilities. Python excluded six editable workspace packages. Both SBOMs regenerated. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow`, task patch plus scoped untracked files via `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow`, and `git diff --check` | 0 | Secret scans reported no findings and the tracked patch passed whitespace checks |

## Migration and recovery

`uv run --project python --locked python -` built a temporary quant-data wheel
using `uv build --wheel python/packages/quant-data --out-dir <temp>`. Using
the wheel's migrations, the rehearsal advanced a disposable SQLite database
from `0009_strategy_reversals` to `0010_strategy_approvals`. It verified the
new tables and the existing synthetic trade, then restored a fresh copy of
the old schema with the exact receipt checksum and the same trade. The
rehearsal exited 0. The research process test separately restored recorded
approval history to a fresh path and read the restored active revision.

## Open acceptance

The new gate validates the structure and consistency of supplied evaluations
and requires explicit human review. The positive experiment receipts in the
process tests are synthetic. Automated and reproducible evaluation runs on
real datasets, historical cost validation, production-model evaluation,
scheduled evolution, and authenticated venue acceptance remain open. No
active database migration, real strategy promotion, exchange order, commit
or push occurred during this stage.
