# Scheduled model reviews on public Bybit Testnet data

2026-11-23. Partial acceptance for AT-030.
[Design](../features/DESIGN_SCHEDULED_MODEL_REVIEW.md) ·
[Runbook](../../docs/runbooks/strategy-research-approval.md#schedule-public-testnet-model-reviews)

`model-schedule` uses a digest-bound training template and an explicit
UTC cadence, with a single-cycle mode and an interruptible watch mode. It
waits for all labels to resolve, fetches exact public candle and funding
pages, checks the registered assumptions and calls the frozen evaluator.
A fetch failure leaves the earliest unfinished window due. A SQLite
transaction publishes the evidence and exact input bytes together. The
authenticated trading and approval APIs remain independent of this CLI.

## BTCUSDT process evidence

The watch process used the registered BTCUSDT ridge model and a 12-hour
cadence on a disposable research database. Each due review used 47 hourly
samples. The first window ended November 22 at 12:00 UTC and was within
the chosen thresholds. The second ended November 23 at 00:00 UTC. Its
native return fell 113.82 basis points behind the common-window baseline
and triggered the retained candidate study. The candidate references the
original model and fixed penalty grid. Approvals stayed at zero.

| Window end UTC | Result | Evidence SHA-256 |
| --- | --- | --- |
| 2026-11-22 12:00 | Within tolerances | `d1349ef4ccb92a85587a5fe16a0c8c59190082815c8222e36ebecf80a13deddf` |
| 2026-11-23 00:00 | Degraded native return | `916254f025f3211bf9fa256bb9df74f71ad331d589368a6508ef9092e7002255` |

The worker stopped on SIGTERM with exit 0. On restart it waited for the
next end at November 23 12:00 UTC, ready at 16:00:05 UTC. A concurrent
process was refused while the restarted worker held the schedule lock.
The recovered database returned both exact input files. Running each
export through the independent `model-review` entry point returned the
same evidence. The latter also matched an independently migrated Linux
wheel install with networking disabled. Receipts are in the ignored path
`python/apps/quant-engine/dist/research/scheduled-model-review-btcusdt-20261123`.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python -` with `model-schedule --watch`, `--status`, `--input-at` and `model-review` | 0 | Actual public input, two due windows, stop and restart, byte-identical export and independent replay |
| `upgrade_sqlite` and `restore_sqlite` via `uv run --project python --locked python -` | 0 | Verified `0012` to `0013` on a disposable copy, then restored both completed runs and the exact input bytes from the new backup. |
| `uv build --project python --all-packages --wheel` and bounded `docker run --network=none --read-only` | 0 | The installed wheels applied Alembic `0013` and returned the exact degraded evaluation reference from the archived input |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff, format and Pyright passed. Initial formatting failure after the migration assertions was corrected. |
| `uv run --project python --locked pytest -q --tb=short` on the schedule, model artifacts, public funding and migration tests | 0 | 20 passed. Injected provider and SQLite publication failures preserved the due window. The initial run exited 1 because the expected table inventory omitted `research_model_review_runs`. |
| `pnpm python:test` | 0 | 715 tests passed with 283 upstream warnings after correcting the migration inventory. The initial run exited 1 with the same inventory failure. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TS, tooling, Bundle and offline contract checks passed |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | 14 native observation, planning and execution sandbox process tests passed |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Official temporary-profile lifecycle and generated-code isolation passed |
| `pnpm run security:deps`, `pnpm run sbom` and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. No known dependency vulnerabilities reported, with six editable Python workspace packages skipped. |
| `git diff --check`, redacted `gitleaks git`, working files through `gitleaks stdin`, and local archive through `gitleaks dir` | 0 | No reported credential matches or tracked whitespace errors |

## Open acceptance

The rehearsal used two already closed windows. Running the next new window
requires its later prices. An always-running research installation, the
candidate's forward validation, and venue execution approval remain separate
acceptance work.
