# BUILD REPORT: Causal selector comparison

## Metadata

| Attribute | Value |
| --- | --- |
| Feature | Dynamic selector score and chronological comparative research |
| Date | 2026-12-03 |
| Scope | Selector/research portion of the authorized parallel economic-acceptance build |
| Define | [Project acceptance](../features/DEFINE_BYBIT_AI_QUANT.md), AT-019 |
| Design | [Economic acceptance](../features/DESIGN_STRATEGY_ECONOMIC_ACCEPTANCE.md), [scoped design](../features/DESIGN_CAUSAL_SELECTOR_STUDY.md) |
| Frozen audit | [Prior quality review](STRATEGY_QUALITY_REVIEW_2026-12-02.md) |
| Status | Component implemented; targeted checks passed; integrated workspace Verify Gate belongs to the parent build |

## Mode Selection

The parent assigned this bounded selector/research worker in the authorized parallel
build. Implementation and the later independent review remain separate. No new
agents, dependencies, accounts, migrations, commits or venue orders were created.
The existing historical engine and native target replay contract are reused.

## Summary

Ranking now uses the already after-cost OOS risk-adjusted score in its own units.
The confidence bonus and second subtraction of a one-way fee fraction are removed.
Confidence retains its independent bounds, audit output and the Bybit owner's
existing roster confidence filter. Score bounds, readiness, regime filtering,
freshness, deterministic ties, cooldown, hysteresis and callers are retained.
Missing scores cannot construct a candidate; zero and negative scores abstain.

The new offline CLI seals the entire candidate/symbol/date matrix and then runs the
deployed `select_strategy` on every causal hourly snapshot. Past-only native
qualification shares `EconomicWindow.rejection_reasons()` with promotion, while
explicitly omitting full-promotion later-fold and paper approvals that are unavailable
at those historical decision times. It remains a process-local research fixture.
Every abstention, refresh, switch, selector fill and mark is recorded. All fixed
candidates and cash/passive controls use the same execution and funding model.

Actual funded symbol equity, P&L, capital/exposure weights, return correlations and
common-peak portfolio drawdown contributions are reported. P&L and drawdown
contributions reconcile to portfolio equity. Separately funded fixed-candidate
family baskets have actual weights and P&L, with summed component-account capital;
they are not a capital-equivalent reallocation of the selector budget. Selector family lot attribution and
ensemble diversification are explicitly unidentified under netting and partial fills.

## Task Execution

| Task | Files | Result |
| --- | --- | --- |
| Correct score units and sign | `strategy_selector.py`, `test_strategy_selector.py` | Positive net score is required; metadata cannot flip its sign |
| Seal complete research scope | `research_selector_spec.py` | Full input, default, selector/research source hashes and native version are pinned; nested mutation is rejected again at the callable boundary |
| Seal behavior dependencies | `research_selector_dependencies.py` | Explicit engine/regime/registry/evidence/DCA/parsing source chain, recursive strategy and execution sources, actual native/numeric/parser runtime versions |
| Replay causal selection | `research_selector_study.py` | Native past-window qualification, hourly deployed selector, persistent switch state, delayed native targets |
| Reconcile funded portfolios | `research_selector_metrics.py` | Native symbol contributions reconcile; distinct family/ensemble limitations are explicit |
| Expose ordinary CLI | `research_selector_cli.py`, three registration changes in `research_cli.py` | Schema, freeze and replay commands execute before any database/account path |
| Document and verify | Study tests, runbook section, design and this report | Targeted native and caller regression evidence below |

All new handwritten source modules are below 500 lines. No historical engine source
was modified by this worker. No dependency changes require a new SBOM in this scope;
workspace scans and SBOM generation remain part of the parent Verify Gate.

## Drift Detected

The original score combined quantities without a common horizon or unit. The design
now records why net Sharpe is ranked directly. The study's past-window eligibility is
deliberately narrower than full executable promotion. The report labels the simulated
registry as `process_local_selector_contract_fixture`, authority `none`, and output
`research_only`; it creates no approval, paper receipt, account or grant.

An initial portfolio implementation attempted to pass aggregate marks without lots
through the single-instrument episode calculator. The native regression rejected
funding without an episode position. Portfolio equity risk now operates directly on
summed funded equity, and costs are summed from the actual native sleeves. No
invented multi-instrument lots or family attribution are used.

## Verification Results

Commands ran from the repository root. The final static checks cover the five new
research modules, selector, shared research CLI and both changed/new tests.

| Command | Exit | Evidence |
| --- | ---: | --- |
| `python/.venv/bin/python -m pytest -q -p no:cacheprovider python/apps/quant-engine/tests/test_strategy_selector.py python/apps/quant-engine/tests/test_research_selector_study.py` (initial) | 1 | 27 passed; 2 failed at the aggregate episode/funding mismatch described above; corrected |
| `python/.venv/bin/python -m pytest -q -p no:cacheprovider python/apps/quant-engine/tests/test_strategy_selector.py python/apps/quant-engine/tests/test_research_selector_study.py python/apps/quant-engine/tests/test_research_cohort.py python/apps/quant-engine/tests/test_bybit_strategy_adjustment.py python/apps/quant-engine/tests/test_portfolio.py` | 0 | 51 passed; includes the 29-observation delay boundary plus five local dependency changes, a Pydantic version change and recursive future submodule fingerprints. 330 upstream Pandas deprecation warnings |
| `python/.venv/bin/python -m pytest -q -p no:cacheprovider python/apps/quant-engine/tests/test_bybit_strategy_plan_process.py` | 0 | 9 real caller/process regressions passed |
| `python/.venv/bin/pyright --pythonpath python/.venv/bin/python python/apps/quant-engine/src/quant_engine/research_selector*.py python/apps/quant-engine/src/quant_engine/strategy_selector.py python/apps/quant-engine/src/quant_engine/research_cli.py python/apps/quant-engine/tests/test_research_selector_study.py python/apps/quant-engine/tests/test_strategy_selector.py` | 0 | No errors or warnings |
| `python/.venv/bin/ruff check python/apps/quant-engine/src/quant_engine/research_selector*.py python/apps/quant-engine/src/quant_engine/strategy_selector.py python/apps/quant-engine/src/quant_engine/research_cli.py python/apps/quant-engine/tests/test_research_selector_study.py python/apps/quant-engine/tests/test_strategy_selector.py` | 0 | All checks passed |
| `git diff --check -- python/apps/quant-engine/src/quant_engine/strategy_selector.py python/apps/quant-engine/src/quant_engine/research_cli.py docs/runbooks/strategy-research-approval.md` | 0 | No whitespace errors |
| `python/.venv/bin/python -m quant_engine.research_cli selector-study-schema` | 0 | Ordinary schema entry point |

The causal native regression perturbs the entire future OHLCV and funding suffix,
reseals it as a distinct retrospective experiment, and verifies that the first 12
decisions and three past qualification checkpoints are unchanged. It checks each
evaluation endpoint against its decision time and each execution against the delay.
It also checks every funded portfolio's exact P&L and drawdown reconciliation.

The reproduction harness initially supplied previous CLI output JSON files through a
broad temporary-directory glob; `selector-study-freeze` refused them (exit 1). The
corrected harness supplies the eight explicit raw input paths. This was an input
selection mistake in the evidence harness, not a skipped or relaxed CLI check.

The final source-matched native retry initially hit the harness's 120-second wall
allowance and was terminated without a pass claim. The identical frozen plan and
CLI command were retried with a 600-second allowance. No evidence criteria changed.
That v2 calculation was subsequently stopped after independent review found missing
regime/native-source dependencies in the seal. The final v4 seal covers the full
reviewed behavior chain; both cost scenarios record dependency hashes before and
after replay. External package versions trust the installed package bytes, while
workspace editable source is pinned by content rather than package version.

## Frozen Public Example

The existing audit pack is read unchanged. Both Testnet symbols and all four date
blocks, with all 19 frozen default candidates, remain in each comparison. Each symbol
starts with 10,000 simulated USDT and the archive's 25% exposure ceiling. Qualification
uses up to 168 past hours and refreshes every 24 hours. The first qualification has
167 available observations because its terminal mark must be known before the
one-hour delayed execution. Evaluation covers the original 168-hour holdout.
All six strategy-allowed regimes and confidence 0.8 are research declarations;
this does not assert separately validated per-regime or paper-approved eligibility.

| Equal-date two-symbol portfolio | Base costs | Doubled execution costs |
| --- | ---: | ---: |
| Dynamic deployed selector mean net return | −0.89494% | −0.23680% |
| Cash | 0% | 0% |
| Same-budget passive long | +1.72157% | +1.67033% |
| Fixed default ensemble | −1.25948% | −1.30041% |
| Positive dynamic date blocks | 2 / 4 | 1 / 4 |
| Dynamic strategy switches | 20 | 17 |
| Abstention signal hours, across 1,344 hours | 100 | 195 |

Stressed costs recompute past qualification and can change the selection path. Their
better dynamic return is not a fixed-trade-path cost improvement. Date blocks reset
capital and are not concatenated or treated as independent repeated trials. Leaving
October out raises the base mean to +0.08222%; the complete primary comparison keeps
October and the secondary leave-one-date-out means are reported for every date.
These observations do not establish a deployable edge.

The final four normal CLI commands (freeze/replay for each cost scenario) all exited
0. The full argv, per-cell results, result checksums and exact exit codes are retained
in the [26 KB compact receipt](evidence/selector-study-native-2026-12-03-v4-evidence.json).
The [base frozen plan](evidence/selector-study-native-2026-12-03-v4-base-frozen.json)
and [stressed frozen plan](evidence/selector-study-native-2026-12-03-v4-double_execution_costs-frozen.json)
each contain the full 72-source/24-runtime manifest. Complete ordinary CLI JSON output
is preserved losslessly as [base results](evidence/selector-study-native-2026-12-03-v4-base-result.json.gz)
and [stressed results](evidence/selector-study-native-2026-12-03-v4-double_execution_costs-result.json.gz).
The base/stressed native replay durations were 38.714 and 38.23 seconds.

Both scenarios' before/after dependency digest was
`74e47d774397f75b309bf6875aa9fd582685da6ce3e8041ef4203dd19947a80c`,
equal to each sealed `research_sha256`. All portfolio and family P&L reconciliation
errors were zero. Source and gzip checksums and canonical report hashes were verified.
The independent reviewer checked the expanded behavior chain with no further required
dependency gaps. Prior pre-hardening v1 outputs remain as an earlier experiment; v4's
entire economic content equals v1 after excluding only the changed study/artifact
digests. Unfinished v2 files were removed, with the input/refusal and timeout history
retained in this report and the compact receipt.

## Verify Gate Receipt

`pnpm run verify` is the integrated project gate and is owned by the parent build.
This component report does not attest that it passed or that external product,
installation, paper, Testnet or signed-venue acceptance is complete. Independent
review and final release checks remain part of that integrated build.

## Public source digest notation

The final repository secret scan treated one unlabelled public workspace-source
SHA-256 as a credential pattern. Its value was independently checked against the
actual source. Source entries now use the explicit standard `sha256:<hex>` notation;
runtime values are unchanged and no scanner exception was added. The final v4
replay compares equal to every prior v3 economic output field after excluding only
the changed study and artifact digests.
`gitleaks dir /private/tmp/bq-final-150.s8qwrrih/v4-source-digest-scan --redact --no-banner --ignore-gitleaks-allow --report-format json --report-path /private/tmp/bq-final-150.s8qwrrih/v4-source-digest-scan.json`
exited 0 with no findings on copies of the two final manifests. The independent
whole-repository security gate remains the parent build's responsibility.

The prior v3 behavior digest was
`ec3b4c2e1322bc670c4c9f2b09b52491b83d60696140dd7c666c4d532d5b8934`.
All six original v3 files are retained outside Git beside the delivery:
prior v3 receipt at `~/.local/state/bybit-quant/dsh-deployments/2026-12-03-1.5.0.bp0m8etj/evidence/prior-v3/selector-study-native-2026-12-03-v3-evidence.json`.
