# Scheduled model performance review

AT-030 requires periodic degradation detection and a retained bounded response.
The frozen model CLI records a supplied archive, while a separate operator
currently has to collect the archive, choose a window and remember progress.
The schedule closes that gap for registered public Testnet research models.
[Define](DEFINE_BYBIT_AI_QUANT.md) · [Frozen review](DESIGN_FROZEN_MODEL_REVIEW.md)

An explicit UTC first window end and hourly cadence identify consecutive
scheduled reviews. The schedule digest binds the immutable model and training
evidence plus degradation thresholds. A window is due after its final forecast
outcome candle has closed, with five seconds for publication. Later jobs wait
for earlier due windows. Each review uses the original holdout's sample count.
The worker can run one due window or wait for subsequent windows as a local
service. SIGTERM and SIGINT stop the wait and release ownership. Transient
public data failures leave the same window due and trigger a bounded retry.

Collect exact closed candles and aligned hourly settlement history from the
fixed Bybit Testnet public endpoints. Reuse the registered training input as
the cost, sizing and partition template after verifying its exact digest.
Check the current venue instrument constraints and funding period against it
before accepting a new archive. Preserve the configured cost model. Validate
contiguity, scope and completeness before the frozen evaluator runs. Use the
existing candidate proposal on degradation. A proposal carries the original
experiment specification and comparison version for an independent future
validation. This service owns no deployment approvals or order transport.

Alembic adds one append-only run table. The successful input bytes, their
checksum, the configured schedule and the existing evidence reference are
committed in the same SQLite transaction as the evaluation record. Scope the
local process lock to the schedule. A restarted worker resumes from the last
committed end. Status reports the latest receipt and next due window. Archived
inputs can be exported without making a public request. Back up and verify the
migration on a disposable copy of the BTCUSDT registry.

| Files | Responsibility |
| --- | --- |
| `bybit_klines.py` and `bybit_paper_market.py` | Reuse bounded public reads and prove exact history ranges |
| `research_model_review.py` | Provide the original immutable review window facts to both entry points |
| `research_model_schedule.py` and `research_cli.py` | Compute readiness, collect, resume, report and shut down |
| Alembic `0013_model_review_runs`, `models.py` and `model_evidence_store.py` | Atomic schedule journal and durable input export |
| Tests, runbook and build report | Scope fences, timing, refresh, durable replay and process receipts |

Exercise two windows from public BTCUSDT data, then restart the worker and
confirm its next due time and original evidence. Verify interrupted fetch
recovery, exact input readback, independent archival replay and zero approval
changes. Review scheduling and candidate research remain separate from
authenticated Testnet execution.
