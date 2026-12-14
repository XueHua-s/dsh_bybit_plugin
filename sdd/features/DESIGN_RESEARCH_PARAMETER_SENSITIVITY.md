# Strategy parameter sensitivity

AT-024, AT-026 and AT-030 require reproducible experiments and evidence
before parameter changes can enter a deployment review. The existing
replay evaluates installed defaults and reports fixed-window results.
This increment adds predeclared parameter grids and chronological
selection evidence. [Define](DEFINE_BYBIT_AI_QUANT.md)

## Decisions

- Use one built-in strategy, immutable archived data, and the existing
  Nautilus matching and cost model. Build a bounded Cartesian grid from
  declared numeric axes and include the installed defaults as the
  baseline. Validate numeric kinds against strategy metadata and apply
  the evaluator's existing cross-parameter validation. Keep the exposure
  ceiling and execution assumptions fixed across candidates.
- In each development fold, rank the eligible candidates on an expanding
  historical calibration window, using the net hourly Sharpe ratio. Fix
  the selection before evaluating that fold. Report all development
  results for sensitivity analysis. Require full signal coverage,
  positive Sharpe, a filled order and intact equity. Allow abstention.
  Resolve ties by canonical candidate identity.
- Reserve the final chronological block for the selected variant and
  default baseline. Calibration ends before the first signal cutoff of
  each validation block. The last development fold also ends before the
  final holdout cutoff. The gap is the modeled signal delay plus one
  hour. Feature windows use only closed market observations available
  at their own cutoff. This covers chronological parameter selection.
  Supervised label-interval purging and combinatorial cross-validation
  require a separate labeled model experiment.
- Hash normalized configurations, strategy implementation and evidence.
  Produce a standalone research artifact with no deployable evaluation
  or approval. The current default replay and historical approval
  identities keep their existing semantics.
  [Rolling-origin validation](https://otexts.com/fpp3/tscv.html)

## Files and verification

| Files | Responsibility |
| --- | --- |
| `research_history.py` | Share preparation and native replay for a bounded historical window |
| `research_parameter_sensitivity.py`, `research_cli.py` | Validate the grid, fit the chronological selections and emit reviewable evidence |
| `test_research_parameter_sensitivity.py` | Verify strict configuration types, chronology, withheld holdout selection and native CLI integration |
| Research runbook, bilingual README and build report | Explain metrics, prove repeatability and record the public-input study |

Replay a predeclared SMA grid on the archived BTCUSDT input. Change
the holdout data in a controlled fixture and verify that selection
and development metrics remain identical. Run the packaged study
in the existing network-disabled research runtime.

## VectorBT calibration screen

The original brief assigns batch parameter screening to VectorBT in §6.3 and
§15. The existing study sends every candidate directly to Nautilus. Add an
opt-in screen to `quant-engine-research sensitivity`. The screen processes a
column for each candidate using the native replay's delayed, closed-bar
targets, common opening prices and exposure limit. It uses the configured
taker fee and an aggregate spread, slippage and impact cost. Portfolio return
and observed order count are preliminary results. Funding settlement,
instrument increments, margin and depth remain part of the subsequent native
validation.

VectorBT receives each embargoed calibration window through its final mark.
Every shortlisted candidate and the default advance to native calibration
and rolling validation. The unchanged native eligibility predicates pick the
final candidate for holdout, with abstention possible. The report binds the
screen's version, inputs, scope and measurements to the selection digest.
Changing only the holdout must leave both screens and native selections intact.

Use the audited VectorBT 1.2.2 release in the workspace's explicit research
extra. Its upstream license is Apache 2.0 with Commons Clause. The default
engine, DSH Bundle and published engine wheel omit the dependency. Operators
provision the upstream package separately in an offline research runtime.
Check the research dependency graph and include it in CycloneDX. [Upstream license](https://github.com/polakowo/vectorbt/blob/16eae937db92ce990db544af5ac9434b1b1f4226/LICENSE.md) · [Release metadata](https://pypi.org/project/vectorbt/1.2.2/)
