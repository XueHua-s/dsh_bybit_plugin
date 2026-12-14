# Frozen model performance review

2026-11-23. Partial acceptance for AT-030.
[Design](../features/DESIGN_FROZEN_MODEL_REVIEW.md) ·
[Runbook](../../docs/runbooks/strategy-research-approval.md#review-a-frozen-model-on-later-data)

`model-review` checks the registered fit and a specific training receipt,
requires a strictly later evaluation, and reuses the frozen coefficients.
Native replay uses the registered instrument and cost model. A result
with degraded relative performance retains a rerun proposal and the
prior model reference. The append-only research record carries the
scheduled window end, exact data digest, forecasts, native metrics and
bounded threshold policy. The same inputs return the same evidence key.

## Archived BTCUSDT replay

The public archive was cut 72 candles earlier for the training run. Its
final held-out label resolved at 2026-11-20 04:00 UTC. The subsequent
review measured 47 hourly samples from 2026-11-21 02:00 UTC, with the
final marking open at 2026-11-23 01:00 UTC. All outcomes used closed
candles. The threshold configuration was 5 basis points of forecast
gap increase and 20 basis points of native return gap increase.

| Comparison | Original holdout | Later review | Change in gap |
| --- | ---: | ---: | ---: |
| Forecast MAE, model minus training-mean baseline | −0.474 bps | +0.828 bps | +1.302 bps |
| Native net return gap, factor baseline minus model | −114.366 bps | +132.816 bps | +247.182 bps |

The later native model returned −1.301%, while the factor baseline
returned +0.028%. The native check triggered. The proposal uses the
original four-hour horizon and four declared ridge penalties. Testnet
approvals and risk settings were untouched. The threshold result measures
relative performance over these two windows. The candidate experiment
needs a fresh forward archive.

Version `32fbb8ef79fe988f8737aeb7251085cb542b961a347fc223d66c9f23881c38f8`
retains final review evidence
`9d05a2336ed10f3e6af4f69793a5d34cda2a281833c163d8ca801d82297a7e96`.
The Linux container wrote to a disposable SQLite copy on tmpfs. Its
version and review keys matched the restored macOS copy. The final
original report hashes to
`3e7b6c0c8f75e0943a688bf1e56f7a22b7ae3ba9eddee8f94fcfe12a045608ff`.
See the ignored local archive
`python/apps/quant-engine/dist/research/frozen-model-review-btcusdt-20261123`.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv build --project python --all-packages --wheel` and bounded `docker run --network=none --read-only` | 0 | Truncated training report matched host bytes. Final review from packaged wheels had the same artifact and evidence digest. |
| `model-record`, `model-review`, and `model-evidence` via `uv run --project python --locked quant-engine-research` | 0 | Validated the later windows, successful retries, export bytes and zero approval rows |
| SQLite `upgrade_sqlite` and `restore_sqlite` via `uv run --project python --locked python -` | 0 | Reopened and used a verified snapshot of the working research registry |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_model_artifacts.py` | 0 | 4 passed. Covered fresh and overlapping periods, cost mismatch, threshold logic and idempotency. |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff, formatting and Pyright passed |
| `pnpm python:test` | 0 | 712 passed with 271 existing dependency warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TS, Bundle, tooling and OpenAPI checks passed |
| Redacted `gitleaks git`, scoped working files through `gitleaks stdin`, local archive through `gitleaks dir` and `git diff --check` | 0 | No reported credential matches or tracked whitespace errors |

The initial archive run refused a zero-byte SQLite database. After
initializing its SQLite header, Alembic upgraded and verified it. An
initial lint pass caught a missing import, and a test formatting pass
found an incorrectly placed assertion. Both were corrected before the
verified reruns.

## Open acceptance

The CLI is ready for a scheduler that stages new closed data. A running
schedule, execution of the proposed fresh experiment, model-driven paper
and bounded changes to an approved strategy still need acceptance evidence.
