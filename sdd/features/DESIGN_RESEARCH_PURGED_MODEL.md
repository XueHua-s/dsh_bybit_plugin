# Trained factor model with purged chronological validation

AT-024, AT-026 and AT-030 call for model and data identities, validation
against leakage, and final native replay under common costs. Existing
parameter sensitivity calibrates deterministic rules. This stage fits a
model on the already implemented five-factor Alpha158 subset.
[Define](DEFINE_BYBIT_AI_QUANT.md)

## Decisions

- Fit a standardized ridge regression with an unpenalized intercept
  and training-only means and scales. Use Decimal arithmetic at fixed
  precision. Reuse the existing independent factor implementation.
  The only tunable model hyperparameter is the regularization penalty.
  [Ridge regression](https://www.stat.berkeley.edu/~ryantibs/timeseries-f23/lectures/smoothing.pdf)
- Index every sample by signal cutoff, execution open, and the open at
  the label horizon. Label the return between the execution and horizon
  opens. Permit a calibration row only if its label end strictly precedes
  the earliest next-fold signal cutoff. Stop the last development block
  before any of its labels reach the final holdout cutoff. This covers
  actual label overlap under chronological validation.
  [Purging and embargo](https://catalogimages.wiley.com/images/db/pdf/9781119482086.excerpt.pdf)
- Rank penalties by aggregate out-of-sample squared forecast error in
  expanding development folds, then lock the penalty and refit on
  admissible training rows. Report the untouched holdout against the
  training-mean forecast. Pass the chosen model's holdout forecasts
  through the existing native execution engine with a documented
  round-trip-cost deadband. Compare to the installed deterministic
  factor strategy over the same period.
- Retain parameter and coefficient state, fit and validation boundary
  times, per-forecast evidence, data and cost hashes, code hashes and
  native execution metrics. Keep the artifact in research. The study
  produces no deployable evaluation, account access or order authority.

## Implementation and checks

| Files | Responsibility |
| --- | --- |
| `research_ridge.py` | Deterministic train-only standardization and ridge fitting |
| `research_model_study.py` | Causal samples, purged fitting, holdout scoring and artifact identity |
| `research_history.py`, `research_cli.py` | Native replay of research targets and bounded offline CLI entry |
| `test_research_model_study.py` | Known model fit, exact purge boundaries, holdout perturbation, and native CLI contract |
| Runbook, bilingual README and Build report | Reproduce the archived public-data study and document its scope |

Verify the model experiment on the archived BTCUSDT dataset, compare the
legacy replay to its earlier bytes, and repeat the packaged model study
in the network-disabled runtime. Combinatorial purged cross-validation
and promotion of a trained model remain separate stages.
