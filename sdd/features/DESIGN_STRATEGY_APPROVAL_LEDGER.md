# Research evidence and Testnet strategy approval

2026-11-23. The original §§10, 15 and 23 and [Define](DEFINE_BYBIT_AI_QUANT.md)
AT-024 to AT-026 and AT-029 require validated strategy promotion with retained
provenance and rollback. The `format_version: 1` launcher roster currently
attests to reported metrics and a SHA-256, even when the database has never
seen the evaluation. An explicit execution grant can use those claims. The
research lifecycle must supply a recorded evaluation and approval before that
roster can drive a native order.

## Decisions

- Record a canonical JSON evaluation with hypothesis, source and license,
  strategy and model versions, exact implementation and defaults hashes,
  dataset identity, cost model, and structured isolated experiment,
  historical, out-of-sample, walk-forward, final Nautilus and paper receipts.
  Report references are content hashes. Preserve incomplete and failed reports
  while requiring all stages for approval.
  Validate separate train/test times, ordered non-overlapping walk-forward
  test windows, minimum OOS evidence and chronological stage results before
  approving. Stage summaries and provenance are supplied by the operator or
  evaluation pipeline. An operator must inspect the referenced underlying
  evidence before approving. The engine verifies structure, consistency and
  identity, and does not independently reproduce supplied experiment results.
- Only a reviewed implementation already present in `quant-strategies` can
  be enabled for Testnet by this path. Bind the built-in package source and
  canonical default configuration to the approved report. Untrusted source,
  report text and hypotheses remain data. No evaluation file imports or
  executes code. A successful report does not grant account or order access.
- Use append-only Alembic tables for evaluations and scoped deployment events.
  The current deployment is the latest event for Testnet session, profile,
  account, symbol and strategy ID. Local operators can record, inspect,
  approve or explicitly restore an earlier approved record by revision.
  Approval and rollback compare the expected current revision and record a
  fresh opaque review reference. Serialize with the native owner database
  lock so active launches cannot retain superseded approvals. Failed actions
  leave the previous version intact. Reapplying an event at a stale revision
  cannot amend history.
- Advisory launches may still load a launcher roster. Before arming automatic
  execution, match every roster entry in symbols covered by the grant against
  its current audited evaluation and approval. Bind version, configuration,
  implementation, evaluation time, approval reference and selector inputs.
  An old database remains usable for observation and independent manual
  operations. Evaluation storage and execution validation require the new
  revision. The finite risk and entry-control grants remain separate.
- Keep the journal in quant-data, evaluation semantics and the credential-free
  operator CLI in quant-engine, and strategy calculation in quant-strategies.
  Neither the DSH Host nor the built-in strategy modules need a credential,
  approval writer, filesystem access to evidence, or native execution API.

## Files and acceptance

| Files | Responsibility |
| --- | --- |
| `quant_data/research_ledger.py`, `quant_data/models.py`, Alembic `0010_strategy_approvals`, schema tests | Immutable evaluation and approval records, fenced rollback and backup compatibility |
| `quant_engine/research_evaluation.py`, `quant_engine/research_cli.py`, `quant-engine/pyproject.toml` | Validate a complete result document, compute the installed code identity, and expose bounded local lifecycle commands |
| `quant_engine/bybit_strategy_policy.py`, `quant_engine/bybit_owner.py` | Require the current qualified record on the native Testnet execution path |
| `quant_engine/bybit_operator_frame.py`, `bybit_strategy_execution.py`, `bybit_strategy_plan.py`, `bybit_status_api.py` | Reuse duplicate-key rejection and shared symbol/evidence types across launcher and research boundaries |
| Research ledger and Testnet strategy process fixtures | Rehearse real CLI approval, mismatched or missing evidence, supersession and rollback, owner refusal, original positive sandbox execution and migration/restore |
| Testnet owner and research runbooks, English/Chinese README, architecture audit and Build report | Document actual validation, review input and remaining gates |

Use disposable SQLite migrations and sandbox fixtures. Verify no model or
generated code runs in the owner and no sample report is installed as a real
approval. Production evaluation automation, unified cost reproduction,
extended model execution and scheduled strategy evolution remain required
product acceptance.
