# Combinatorial purged cross-validation for factor models

AT-026 and §15 require combinatorial purged validation where applicable.
The rolling ridge study checks chronological prediction and retains the
final holdout. It does not measure how the development-period results
vary across combinations of training and test groups.
[Define](DEFINE_BYBIT_AI_QUANT.md) · [Purged model study](DESIGN_RESEARCH_PURGED_MODEL.md)

## Decisions

- Use the same labelled factor rows and one declared ridge penalty.
  Partition the eligible development sample into balanced chronological
  groups, then evaluate every combination of the configured number of
  test groups. Stop development before its last label reaches the final
  holdout signal cutoff. Keep the rolling study independent.
- Exclude closed training information intervals that intersect a test
  interval, including a shared endpoint. Exclude additional training
  cutoffs for the declared embargo after test label resolution. Guard
  later training features that still look back into the test interval,
  even if the declared embargo is shorter than the feature history.
  Save exact test spans, retained entry indices, deletion counts and
  fit digests. Fit standardization and coefficients on retained rows only.
- Assemble complete paths by grouping each test group's predictions in
  combination order and assigning occurrence rank to path number. Every
  tested group occurrence belongs to exactly one path. Replay each
  chronological path with the shared Nautilus matching and cost model.
  Retain forecast errors and native metrics, and report their observed
  distribution.
- Some combinations train on development rows later than a tested block.
  These paths diagnose sensitivity within development. They remain
  separate from chronological forecasting, the final holdout and
  deployment review.
  [Combinatorial purged cross-validation](https://www.wiley.com/en-in/advances-in-financial-machine-learning-p-9781119482109) · [Author's published path example](https://patentimages.storage.googleapis.com/ce/74/ec/0b64c67b335639/US20190294990A1.pdf)

## Implementation and verification

| Files | Responsibility |
| --- | --- |
| `research_cpcv.py` | Group combinations, purging, embargo, path assembly and report |
| `research_cli.py` | Typed offline study command and schema |
| `test_research_cpcv.py` | Verify the interval rules, one-use assignment, holdout isolation and real replay |
| Research runbook, bilingual README, and build receipt | Reproduce and interpret the public-data experiment |

Verify the six-group, two-test-group case on archived BTCUSDT data.
Require 15 fits and five complete paths, and replay the packaged
study in the credential-free, network-disabled research runtime.
