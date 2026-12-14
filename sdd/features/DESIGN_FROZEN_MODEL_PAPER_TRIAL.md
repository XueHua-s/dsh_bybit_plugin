# Prospective paper evidence for a frozen model

The prospective paper runner currently accepts an installed rule-based
strategy with a `StrategyEvaluation` digest. The trained-model registry
supports historical replay and scheduled degradation reviews. It lacks a
prospective Sandbox path for its immutable ridge fit. This limits evidence
for AT-024 through AT-026 and AT-029.
[Define](DEFINE_BYBIT_AI_QUANT.md) · [Existing paper design](DESIGN_PROSPECTIVE_PAPER_EVIDENCE.md)

An explicit `model-paper-trial` binds a registered version, its matching
purged training evidence, the exact training input and a new paper session.
Check method, fit, factor code, native engine and market identity. Compare
public instrument constraints and funding cadence with the training input.
The paper target scales under the intersection of the archived exposure
fraction and the existing independent paper owner limits. Retain the
registered signal delay, horizon and two-sided cost band. Forecasts use
the same closed Alpha158 factor inputs as the historical fit. A forecast
starts after the original holdout's final label has resolved. Each UTC
entry hour has a single frozen prediction, while fresh books continue to
drive price validation, risk admission and local execution. Store the
feature window digest and any native order receipt with each observation.

Gather hourly label outcomes from subsequently observed closed candles.
Report the model and training-mean absolute errors for resolved forecasts
and count open horizons separately. Quote samples, hourly forecasts and
resolved labels have independent counts. A short trial can establish native
execution and cash accounting while its forecast outcomes are still open.

Reuse the existing spawned Nautilus Sandbox, risk checks, public funding
settlement and append-only paper journal. On clean shutdown the registry
receives a `model_paper` evidence document in the same transaction as the
terminal journal seal. A trial with no fills records its observed facts and
zero trades. Failed or interrupted sessions keep observations and a
protected state. Model evidence never enters the strategy evaluation table
or Testnet approval roster. The existing tables store the new evidence.
Alembic `0014_paper_journal_guards` adds the SQL replacement guard missing
from the earlier paper journal triggers. Prior session digests remain readable.

| Files | Responsibility |
| --- | --- |
| `research_model_paper.py` | Bind the retained fit, generate causal predictions, resolve outcomes and publish the research receipt |
| `research_paper_trial.py`, `research_cli.py` | Reuse the native process with model-specific signal input and add CLI entry points |
| `paper_trial_store.py`, `model_evidence_store.py` | Cross-check training identity and atomically seal paper evidence |
| Alembic `0014_paper_journal_guards` | Reject SQL replacement of existing paper rows regardless of SQLite's recursive trigger setting |
| Research tests, runbook, bilingual README and build report | Prove exact historical/online forecast parity, native admission, journal integrity, label boundaries and approval isolation |

Run an immediate public BTCUSDT paper probe for execution and separate
deterministic tests for resolved forecast outcomes. Then start an isolated
longer public trial that covers the model horizon and public funding
boundary. The trial uses simulated funds and public observations.
