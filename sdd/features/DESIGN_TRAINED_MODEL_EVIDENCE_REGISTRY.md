# Durable trained-model evidence

AT-024, AT-029 and AT-030 require persistent model versions and training,
validation and isolation evidence. The offline CLI currently produces
archive files without a queryable version identity or an attachment
fence. [Define](DEFINE_BYBIT_AI_QUANT.md)

## Decisions

- Store research-only model versions and append-only evidence in
  SQLite. The version digest binds the fitted coefficient state,
  training sample digest, code identities, symbol, horizon, dataset,
  execution assumptions and source/license information. Evidence
  retains the exact report text, isolation receipt and input digests.
  Identical imports are idempotent. A training report and its version
  are committed in the same transaction.
- Verify the actual file byte digests in the isolation receipt and
  independently reproduce the supported offline study from the
  validated dataset and spec before writing. An isolation receipt
  describes the run and its declared runtime. It confers no
  deployment authority.
- A CPCV attachment must match the version's feature and fit code,
  source dataset bytes, costs, horizon and ridge penalty. Keep
  research model records separate from Testnet approvals. Preserve
  failed experiments as reproducible evidence.
- Alembic adds two immutable tables with parent checks and protection
  against SQL replacement. Refuse downgrade while research records
  exist. Verify upgrade and offline recovery on disposable SQLite
  copies. Leave the running SOLUSDT session's database at its existing
  schema while the worker records observations.

## Implementation and verification

| Files | Responsibility |
| --- | --- |
| Alembic migration, `models.py`, and `model_evidence_store.py` | Immutable version and evidence records, checksums and readback |
| `research_model_artifacts.py` and `research_cli.py` | Validate report and isolation bytes, reproduce studies, require matching model identity and expose research CLI commands |
| Model registry process tests, research runbook and build report | Test tampering, retries, matching evidence attachment, migration and recovery |

Record the existing isolated BTCUSDT ridge study. Run CPCV again at
its retained penalty and attach that exact report. Verify export,
backups, and the independent Testnet approval gate.
