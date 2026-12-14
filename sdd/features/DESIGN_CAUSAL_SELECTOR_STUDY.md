# Causal dynamic selector comparison

This scoped design implements the selector and comparative-research portion of
[economic acceptance](DESIGN_STRATEGY_ECONOMIC_ACCEPTANCE.md) and the frozen
[quality review](../reports/STRATEGY_QUALITY_REVIEW_2026-12-02.md). It is a retrospective,
account-free research entry point, not a promotion or trading authority.

The observed drift is a score that mixed annualized net Sharpe with reviewer
confidence and a one-way fee fraction. Ranking now uses the existing bounded net
Sharpe directly. Confidence and expected costs retain their validated audit fields;
zero/negative or absent economic evidence cannot acquire positive edge from either.
Existing regime filters, readiness, age, tie order, cooldown and hysteresis remain.

`research_selector_spec.py` owns the immutable full symbol/date/candidate matrix,
common assumptions and hashes. `research_selector_study.py` owns past-only native
qualification and hourly calls to the deployed selector with persistent switch
state. The existing native `replay_research_targets` contract applies delayed
targets to exactly the fixed strategies' execution and funding model; the historical
engine is reused without modification. `research_selector_metrics.py` sums funded
symbol sleeves and reconciles contributions. The CLI module binds schema, seal and
replay to the existing account-free research CLI. These modules keep research state
out of approval ledgers and execution owners.

`research_selector_dependencies.py` seals the complete behavior-bearing engine chain
(including regime classification, registry, DCA, evidence and input/cost parsing),
all recursive strategy and execution package sources, and actual Python, native,
numeric and parser runtime versions. Workspace package versions do not stand in for
editable source. The existing strategy/default hashes are retained, while recursive
fingerprints cover future subpackages. A changed dependency refuses an earlier seal.
Source manifest values use the explicit `sha256:<hex>` algorithm label; runtime
version strings retain their original values.

Single-window qualification reuses `EconomicWindow.rejection_reasons` plus at least
30 observations. It deliberately does not simulate full promotion's later-fold or
paper approvals, which would otherwise consume future information. Every result
states this limitation. Qualification ends by its decision time, snapshots exclude
the current candle, and the configured signal delay precedes execution. Controls
and fixed candidates share dates, capital, sizing, costs and settled funding. All
declared cells, abstentions and failed candidates remain visible. Input changes and
code changes invalidate the seal; fresh retrospective seals are distinct experiments.

Portfolio P&L, actual weights and common-peak drawdown contribution use native
equity and reconcile exactly. Family baskets consist of independent fixed-strategy
sleeves; selector family lot attribution and ensemble diversification are explicitly
unidentified under partial fills and netting. Shared dates and rolling qualifications
are not treated as independent trials.

Verification includes selector sign/unit/tie regressions, frozen scope/assumption
refusals, native portfolio reconciliation, future-candle perturbation and the normal
CLI. The eight public quality-review archives and all 19 declared defaults provide
the retrospective example. The workspace Verify Gate remains the parent build's
responsibility. Software-design diagnostic: 10/10, all eight rows satisfied; each
module hides its own validation, causal timeline or equity reconciliation decision.
