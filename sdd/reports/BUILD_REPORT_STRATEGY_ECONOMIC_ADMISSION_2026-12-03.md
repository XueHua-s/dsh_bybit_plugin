# BUILD REPORT: Strategy economic admission

## Metadata

| Attribute | Value |
|---|---|
| Feature | Python strategy promotion economics and evidence provenance |
| Date | 2026-12-03, Asia/Singapore |
| Author | SDD Build worker, delegated by coordinator |
| BRAINSTORM / DEFINE | Existing project [definition](../features/DEFINE_BYBIT_AI_QUANT.md), especially comparable evidence and explicit approval |
| DESIGN | [Strategy economic acceptance](../features/DESIGN_STRATEGY_ECONOMIC_ACCEPTANCE.md) |
| Prior audit | [Independent strategy review](STRATEGY_QUALITY_REVIEW_2026-12-02.md), baseline `127aabcea97d321bf2f6fa9aa5fbe8e2b2767cd8` |
| Status | Component implementation complete; integrated workspace Verify Gate and release owned by coordinator |

## Mode Selection

| Signal | Observation |
|---|---|
| Scope | Python evaluation, history, frozen candidate review, default approval, regression fixtures and approval runbook |
| Coupling | Shared promotion models, immutable ledger digests, native fills and approval CLI |
| Security surface | Research evidence must not become an executable approval through self-reported metrics |
| LLM prompt items | None in this component |
| Execution mode | Parent-authorized worker, sequential implementation and native regressions; no child agents |
| Independent review | Coordinator review identified legacy canonical digest regression; corrected and frozen regressions added |

The coordinator authorized the implementation and later required independent native replay and actual prospective paper proof for default approvals. No further trading or account authority was granted. No credentials, user runtime state, live orders, commits or pushes were used.

## Summary

The versioned economic policy is shared by installed defaults and changed candidates. A held-out window requires usable fills, ready signals, a defined positive after-cost Sharpe, positive net return and excess over cash and same-budget native passive long. Changed candidates also compare against installed defaults. At least two subsequent independent folds must be informative, a strict majority of all declared folds must win, and mean excess over every required control must be positive. With two declared folds both must win. Abstentions remain in the denominator and evidence. Risk observations remain available; no arbitrary drawdown threshold was added.

Default executable approval now requires `--archive` and `--paper-session`. Native replay reproduces strategy and controls from the exact archive. The prospective journal must match the sealed evaluation, source evaluation, artifact digest, scope, actual native simulated fills, sample times and recomputed net return/drawdown. Optional `--paper-database` / `--paper-postgres-service` preserve the separate research ledger. Candidate approval independently reproduces its native archive comparison in addition to the existing isolated replay and prospective journal checks.

Approval and roster reload use the same economic eligibility methods. Incomplete, losing and legacy research remains readable and recordable. Historical v1 reports retain their original canonical bytes and digest; no prior approval is silently upgraded.

## Task Execution

| Task | Executor | Status | Evidence |
|---|---|---|---|
| Native controls and policy | Worker | Complete | `research_economics.py`, native history / candidate replays |
| Promotion and roster reload gates | Worker | Complete | `EvaluationReport.require_testnet_eligible`, `CandidateReview.require_testnet_eligible` |
| Default / candidate provenance | Worker | Complete | Native reproduction, immutable prospective paper proof, ordinary CLI regressions |
| Legacy immutable canonical form | Worker after independent review | Complete | Two original-model frozen byte fixtures, CLI and ledger round trips, owner refusal |
| Approval operating instructions | Worker | Complete | Prepare / Record sections and rollback argument clarification in approval runbook |
| Full workspace Verify Gate / schema regeneration | Coordinator | Pending at this component handoff | No claim of a release or installation |

## Files Changed

Under `python/apps/quant-engine/src/quant_engine/`:

| File | Action | Purpose |
|---|---|---|
| `research_economics.py` | Create | Versioned native evidence, data-only per-window reasons, folds policy and controls |
| `research_default_review.py` | Create | Independent default archive replay and prospective paper journal proof |
| `research_evaluation.py` | Modify | Economic / digest bindings, nullable unavailable score, legacy canonical compatibility |
| `research_history.py` | Modify | Attach native economics and preserve undefined OOS score |
| `research_lab_models.py` | Modify | Optional economic evidence on retained candidate validation |
| `research_candidate_validation.py` | Modify | Exact candidate/default/native cash/passive measurements |
| `research_candidate_review.py` | Modify | Reproduce actual archived comparison and reuse positive paper fill verification |
| `strategy_review.py` | Modify | Candidate controls, context, freshness and economic promotion check |
| `research_cli.py` | Modify | Required archive / paper session and optional separate paper proof database |

Under `python/apps/quant-engine/tests/`: created `test_research_economics.py`, `test_research_evaluation_legacy.py` and two `fixtures/legacy_strategy_evaluation_v1_{complete,draft}.json` files; updated `test_research_approval_process.py`, `test_research_candidate_paper.py`, `test_candidate_strategy_approval.py`, `test_bybit_strategy_adjustment_process.py`.

Updated `docs/runbooks/strategy-research-approval.md` Prepare / Record instructions, with a small corresponding rollback argument correction. This worker did not edit selector, cohort, DSH Client, generated contracts, SBOM, release metadata or root documentation.

## Drift Detected

| Finding | Decision | Action |
|---|---|---|
| Default approval trusted native control claims without an archive input | Coordinator approved closing provenance gap | Required archive replay before immutable executable approval |
| Default paper receipt could be asserted in supplied JSON | Coordinator approved actual prospective proof | Required completed paper session with native fill and digest verification |
| Added optional null fields changed legacy v1 canonical hashes | Independent review: APPLIED | Omit only new absent/null economic fields; preserve all original nullable fields |

## Verification Results

All commands below ran from the repository root with only Demo/Testnet/Mock research fixtures.

### Core economic and legacy compatibility regressions

`python/.venv/bin/python -m pytest -q -p no:cacheprovider python/apps/quant-engine/tests/test_research_evaluation_legacy.py python/apps/quant-engine/tests/test_research_approval_process.py python/apps/quant-engine/tests/test_research_economics.py`

Exit **0**: **15 passed**, 120 existing Pandas deprecation warnings, **49.73 s**. Includes actual native historical fills, actual prospective paper fills, normal approval / rollback, controls, undefined/zero/negative evidence, majority / mean excess stability, tamper rejection, canonical bytes and owner legacy refusal.

### Native owner and immutable parameter review regressions

`python/.venv/bin/python -m pytest -q -p no:cacheprovider python/apps/quant-engine/tests/test_candidate_strategy_approval.py python/apps/quant-engine/tests/test_bybit_strategy_adjustment_process.py python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py python/apps/quant-engine/tests/test_bybit_strategy_transitions_process.py`

Exit **0**: **9 passed, 4 skipped**, 360 existing Pandas warnings, **158.16 s**. Skips require PostgreSQL test configuration. Tests cover candidate approval with independent replay, actual fixture owner fills, delayed inputs, immutable settings, rollback, running-owner approval view and recovery. Positive candidates use deterministic liquid oscillating data with faster variants, not claimed profitable metrics.

### Public research and paper regressions

`python/.venv/bin/python -m pytest -q -p no:cacheprovider python/apps/quant-engine/tests/test_research_history.py python/apps/quant-engine/tests/test_research_lab_api.py python/apps/quant-engine/tests/test_research_candidate_paper.py python/apps/quant-engine/tests/test_research_paper_trial.py`

Exit **0**: **15 passed, 7 skipped**, 315 existing warnings, **190.87 s**. Host/PostgreSQL environment-selected tests skipped. This batch preceded the final canonical-only correction. Following that correction:

`python/.venv/bin/python -m pytest -q -p no:cacheprovider python/apps/quant-engine/tests/test_research_paper_trial.py -k 'seals_only and complete'`

Exit **0**: **1 passed, 7 deselected**, 30 existing warnings, **6.78 s**. Ordinary prospective publication still seals the exact source report.

### Lint, typecheck and source size

`python/.venv/bin/ruff check` against all nine changed source modules and six changed test modules: exit **0**, all checks passed.

`python/.venv/bin/pyright --pythonpath python/.venv/bin/python --project python` against the same files: exit **0**, **0 errors / 0 warnings**. Earlier plain `pyright` invocations did not discover the workspace interpreter and failed unresolved imports; they were not counted as successful verification.

`git diff --check -- <changed files>`: exit **0**. Source counts include CLI **497**, history **497**, evaluation **304**, economics **206**, default review **86** lines. Every changed handwritten source stays within 500 lines. The new modules hide native benchmark construction and approval proof behind smaller interfaces; all eight design-philosophy diagnostic rows were checked, with no remaining failed row (10/10 for this component).

### Verify Gate

Component targeted tests, lint and typecheck are green. Integrated workspace Verify Gate, regenerated OpenAPI/client artifacts, security scans, package lifecycle and actual UI delivery are separate coordinator acceptance work; this report does not substitute for them.

## Acceptance Test Verification

| Scenario | Result |
|---|---|
| Zero holdout fills / unavailable or nonpositive net Sharpe / nonpositive return | Reject, independently of confidence |
| Losing to cash / native passive long / installed default | Reject applicable held-out comparison |
| One exceptional fold carries otherwise losing folds | Reject strict-majority stability |
| Majority wins but negative mean excess | Reject mean-excess stability |
| Minority abstention with two informative winners among three folds | Retain abstention and permit policy evaluation |
| Claimed altered control with recomputed digest | Normal default CLI rejects native replay mismatch |
| Claimed paper trades without a native prospective journal | Normal default CLI rejects |
| Changed candidate / native approved parameter rollback | Pass with constructive native fixtures |
| Historical complete / incomplete v1 bytes, digest, re-record | Preserve original byte/hash identity |
| Legacy prior administrative approval read / activation | Read succeeds; activation rejects missing economics |

## Advisor Ledger

Independent coordinator review found a high-impact canonical compatibility regression from additive null fields. **APPLIED:** narrowly suppress the two newly introduced optional null fields in canonical v1 serialization, retaining all earlier nullable fields. Frozen fixtures were produced with the original `127aabc` model and original process-test producer, pinned at 2026-12-02 00:00 UTC:

| Original fixture | Bytes | SHA-256 |
|---|---:|---|
| Complete v1 | 2702 | `5943fae581141f6c18b3addfb34abcea15c596347a9e7a8043b89f0f74a7776f` |
| Draft v1 | 757 | `e301dae06092590f1f2050493ebb02e999fd47be3210b94a5c3e64a7223fbd49` |

These are explicitly synthetic historical compatibility fixtures and do not establish trading eligibility.

## Issues Encountered

Initial approval fixtures were economically losing or tied with defaults; tests correctly refused them. They were replaced with native constructive data, preserving every gate. A later batch hit an existing 20-second CLI subprocess cold-start timeout on restored-ledger `status` under concurrent native load. That batch was interrupted (exit 2); the same immutable status read then returned correctly (exit 0), and the final serialized approval / native batches passed without increasing timeouts or weakening assertions. Earlier temporary same-ledger paper fixtures changed execution-command counts; final tests use an independent research ledger, matching the supported approval architecture.

## Deviations from Design

No unresolved behavior deviation. The coordinator selected strict-majority later-fold wins with positive mean excess, rather than requiring every fold to win; the versioned policy implements that declared choice. Archive and prospective proof requirements close the existing trusted-report gaps. No new database migrations or runtime generated-code execution were introduced.

## Blockers

No unresolved blocker within this component. Full workspace and release acceptance remains with the coordinator. Optional PostgreSQL / built Host tests require their configured environments.

## Final Status

### Overall: COMPONENT COMPLETE; INTEGRATED ACCEPTANCE IN PROGRESS

Implemented and verified the delegated economic promotion, evidence provenance and legacy compatibility scope. No release, installation, account acceptance, commit or push is claimed here. Coordinator regenerates schemas/client artifacts and runs the workspace gate before delivery.

## Full-suite caller verification

Three negative CLI tests for model-only evidence initially reached argument parsing and exited 2 because they lacked the new archive and paper-session arguments. The model-registry and native model-paper tests now supply their own valid historical archive and a scoped session. Each still requires the strategy approval command to reach its business checks, refuse the model-only evidence with exit 1 and leave the approval ledger empty. This correction changed two test files. `pytest -q test_research_model_artifacts.py` passed four tests. `pytest -q test_research_model_paper.py` passed four tests with one PostgreSQL-dependent skip. The separately provisioned PostgreSQL CI selection passed all 53 tests. Ruff and Pyright both passed the updated files. The aggregate report records the complete project gate. [Integrated acceptance](ACCEPTANCE_2026-12-03.md)
