# Scheduled model evolution

The scheduled research worker now executes a candidate study after a degradation trigger when the operator enables `run_candidate_experiments`. It publishes the study in the same immutable evidence as the review and resumes pending work after a restart. It reads the same research registry and adds no settings or permissions to the venue execution path. The project retains the older schedule identity when the setting is absent or false.

## Public Testnet rehearsal

A disposable SQLite backup of the registered BTCUSDT model processed seven closed public archive windows in separate CLI invocations. The 2026-11-23 00:00 UTC review triggered a candidate. The trigger's last label was at 03:00 UTC. The candidate holdout's first feature was at 06:00 UTC, so the scheduled experiment became eligible in the review ending 2026-11-25 12:00 UTC. The four-penalty purged study selected 10.0 from its development windows. Both fits were scored against the same 47 observations and the same execution costs.

| Holdout measure | Frozen model | Candidate |
| --- | ---: | ---: |
| Forecast mean absolute error | 100.83 bps | 102.78 bps |
| Native net return | +1.6224% | 0.0000% |

The original model remained registered and the venue approval table was empty. The CLI recovered the review receipt by its UTC end and exported the exact input by SHA-256. An independent `model-study` invocation reproduced the full study report. A database restore retained the completed experiment, exact input bytes and status. [Machine receipt](evidence/scheduled-model-evolution-2026-11-26.json)

## Verification

| Command | Exit | Result |
| --- | ---: | --- |
| Credential-free `quant-engine-research model-schedule`, `--review-at`, `--input-at`, `--status`, and `model-evidence` | 0 | Seven public windows, durable queue and completion. The one-window command initially exited 1 and succeeded when retried. |
| `quant-engine-research model-study --input … --spec …` | 0 | The result exactly matched the embedded study. |
| SQLite `Connection.backup` and `quant_data.sqlite_recovery.restore_sqlite` | 0 | Restored research status and exact archived bytes. |
| `pytest -q --tb=short python/apps/quant-engine/tests/test_research_model_schedule.py -k 'not postgres'` | 0 | Two passed. Includes cancellation before publication, restart, a disjoint holdout, and one study for sustained degradation. |
| `pytest -q` with the exact PostgreSQL selectors from `.github/workflows/ci.yml` | 0 | 35 passed on the local PostgreSQL 17.12 cluster with Unix socket access. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | Full local Bundle, TS, Python, OpenAPI, dependency and secret gates passed. Python completed with 818 passes and 35 skips. The PostgreSQL cases ran in the separate matrix. Both dependency audits reported no known vulnerabilities. Python skipped six editable workspace distributions. |
| `pnpm run python:typecheck` | 0 | No errors, warnings or informational messages. |
| `pnpm run sbom` and `python python/packages/quant-data/scripts/sbom.py` in the locked environment | 0 | Regenerated TS and Python inventories. |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` with each installed CLI | 0 | Official install, upgrade, rejected-upgrade recovery, downgrade and removal on `0.2.2-rc.5` and `0.2.3-alpha.2` in disposable profiles. Fixture state hashes matched. |

## Remaining acceptance

The study records research evidence. Candidate registration, prospective paper validation and operator approval each have dedicated commands and evidence. Running the worker continuously still requires the intended deployment database and supervisor. The intended DSH Profile upgrade, authenticated venue acceptance and current hosted CI remain open. [Current acceptance audit](ARCHITECTURE_IMPLEMENTATION_AUDIT_2026-11-19.md#current-acceptance-summary)
