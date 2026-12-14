# Verified SQLite recovery from an Alembic backup

The existing Bybit Define requires AT-006 to prove that restoring a backup
preserves strategy settings, trade history and append-only audit data. The
current migration creates and verifies an offline SQLite backup, but its test
only reads that backup in place. No operator command publishes a verified
recovery copy or detects an occupied recovery target.

## Decision and file manifest

- `quant_data.sqlite_recovery` owns the offline restore. Require the source,
  the SHA-256 from the upgrade receipt, and an explicit new destination.
  Verify the staged bytes and SQLite integrity before publication. Keep the
  stage on the destination filesystem, with owner-only permissions. Publish
  with a hard link that fails on an occupied target, including one that
  appears while validation is running. Restore retains the snapshot's
  original Alembic revision. Upgrade is a separate operation.
- `quant_data.sqlite_snapshot` shares byte hashing, rejecting SQLite
  sidecars, and read-only integrity verification between migration and
  recovery. It closes the SQLite handle before either caller publishes.
- Wire the CLI through the workspace and Nx. Document backup provenance,
  recovery rehearsal and operator cutover in the migration ADR and both
  READMEs. This increment covers the existing SQLite data store. PostgreSQL
  deployment and its native backup/restore flow are pending.
- Exercise the actual command against a temporary Alembic backup. Verify
  restored strategy metadata, fill and risk-audit records directly and after
  applying current migrations to the recovery copy. Verify failure on a
  wrong digest, corrupt input and existing or racing destinations.

The directory must be controlled by the operator and support hard links.
Verify with targeted recovery and migration tests, the Python workspace test,
lint and type gates, workspace discovery and a redacted secret scan.

Execute o **SDD Build by RDD**.
