# Frozen model performance review

AT-030 requires periodic degradation checks and a bounded response. The
trained-model registry retains a fitted version and its original holdout.
It currently has no way to measure that same fit against later outcomes.
[Define](DEFINE_BYBIT_AI_QUANT.md)

## Decisions

- A schedule supplies an explicit UTC window end to a one-shot
  research CLI. It reads a registered fit and its chosen training receipt,
  checks installed model and feature fingerprints and reuses existing
  causal features and Nautilus execution. Its first signal cutoff must be
  later than the last resolved label in the original holdout. Every new
  outcome must be observed in closed data. Cost and instrument assumptions
  remain identical to the registered fit. The review uses exactly as many
  samples as the original holdout, within the supported 30–168 hour range.
- Compare the frozen model's forecast MAE and native return against both
  its earlier held-out result and common-window baselines. Expose the
  measured current and prior differences. The reviewed configuration
  declares the tolerances. The gap to the baseline must deteriorate
  beyond the relevant tolerance and the current model
  must trail the corresponding baseline for that check to trigger. This
  detects performance degradation given the selected measures. Causes
  and significance require further evidence.
- An immutable review binds the version, original evidence, new dataset,
  replay assumptions, policy, predictions and native traces. Identical
  retries produce the same evidence digest. A degraded or impaired review
  records a candidate experiment to rerun the original parameter grid
  on fresh development and independent held-out data. It cites the existing
  version as its comparison and rollback reference. Review never changes
  effective parameters, risk ceilings, approval or execution state.

## Implementation and verification

| Files | Responsibility |
| --- | --- |
| `research_model_artifacts.py`, `research_model_review.py`, `research_cli.py` | Reuse the registered fit identity and reproduce a bounded later window |
| `model_evidence_store.py` | Retain the locally computed report in the existing immutable evidence table |
| Registry process tests and research runbook | Verify strict temporal scope, identical retry, retained comparison and independent approval |

Use a pre-registered chronological cut of the archived public BTCUSDT
series to exercise the full review. Keep the later data out of the fit and
retain the original study. The review remains an offline evidence action.
