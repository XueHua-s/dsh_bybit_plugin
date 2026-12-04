# ADR: Protected SQLite migration boundary

## Decision

Alembic upgrades for the quant-data package run through
`quant_data.migrations.upgrade_sqlite`. The caller must pass an existing SQLite
file explicitly. The module snapshots that file to a uniquely named backup,
upgrades an isolated candidate copy, checks SQLite integrity, then atomically
replaces the target. A failed upgrade leaves the original file untouched and
retains the verified backup for inspection or recovery. The source is opened
with `BEGIN EXCLUSIVE` and held through the final source hash and atomic
replace. This blocks SQLite readers/writers that honor the database lock; the
caller must still stop service processes and raw file writers for a maintenance
window.

Existing `-journal`, `-wal`, or `-shm` sidecars and databases in WAL journal
mode are refused. The command rechecks sidecars and the source hash immediately
before replacement.
Alembic URLs are built with SQLAlchemy `URL.create`, so valid SQLite paths with
query, fragment, percent, or whitespace characters are not parsed as URL syntax.

Destructive downgrades are refused when either `strategy_versions` or
`trade_events` contains rows. Empty fixture databases may still downgrade for
schema tests.

## Rationale

The previous Alembic task pointed at a package-relative default database and
the test only checked an empty schema. A deep data-plane boundary owns target
selection, backup, candidate migration and downgrade policy together, so
callers cannot accidentally invoke a bare Alembic command against a user file.
The boundary is SQLite-only until a PostgreSQL backup/restore contract is
implemented and verified separately.

## Recovery procedure

1. During the maintenance window, identify the offline SQLite database and stop
   the service that owns it. Run
   `pnpm db:upgrade /absolute/path/database.sqlite` for an authorized upgrade.
   Retain the printed backup path and SHA-256 in the maintenance record. Store
   the backup and its receipt in a restricted location.
2. Restore into a new path on a local filesystem that supports hard links.
   Substitute the backup, a new recovery path, and the checksum from the receipt.

   ```sh
   pnpm db:restore /secure/backup.sqlite /secure/recovered.sqlite --sha256 "$BACKUP_SHA256"
   ```

   The command verifies SHA-256 and SQLite integrity before the recovered copy
   appears. It refuses existing destinations, including symlinks, and databases
   with journal, WAL or SHM sidecars. The recovery copy keeps the backup's
   original schema revision and is created with owner-only permissions.
3. Inspect the restored Alembic revision, strategy settings, trades and audit
   records. If the chosen service version requires a newer schema, apply
   `pnpm db:upgrade /secure/recovered.sqlite` to that copy. Validate it in an
   isolated environment. Keep the original database and backup until an
   authorized service cutover points to the verified copy.

## Evidence and limits

`python/packages/quant-data/tests/test_migrations.py` runs only against
`tmp_path` SQLite files. It proves strategy configuration, trade history and
audit rows survive `0001_initial` → `head`, verifies the backup checksum and
integrity, rejects a non-empty downgrade, refuses all three sidecars, WAL mode,
and an active SQLite writer, detects a source-file race before replacement,
preserves special-character paths, and proves a failed revision does not alter
the source. No target database migration was run.

## PostgreSQL offline recovery

The verified physical recovery path covers a dedicated PostgreSQL 17 cluster
with WAL and tablespaces in its data directory. Archive the entire cluster
during a maintenance window. Keep service connection settings and any
separately stored server configuration with the recovery record.

1. Record the source identity, PostgreSQL version, Alembic revision and audit
   counts. Stop the application writers, then stop the source database with
   the service manager or `pg_ctl -m fast -w stop`. Use the confirmed data
   directory for the archive.
2. Put the archive and its SHA-256 in a restricted backup location. Restore
   from the verified archive into a new, empty location on a compatible host.
   Set the data directory owner to the PostgreSQL service account and use
   mode `0700`. For external tablespaces or WAL, the backup must include
   those locations and the original layout.
3. Start the restored PostgreSQL instance on an isolated socket. Check the
   original revision, order and audit records, and verify immutable rows are
   protected. Apply the proposed upgrade to the restored cluster, then check
   the revision and derived counters. Keep the source and the archive until
   cutover completes.

The isolated rehearsal recovered three orders and six audit events, migrated
the clone from revision 0023 to 0024, and restarted the source with its original
revision and records. Production backup tooling and restoration on the
deployment environment remain open. [Rehearsal evidence](BUILD_REPORT_POSTGRESQL_SCHEMA.md)

## PostgreSQL logical recovery

Use the logical archive for recovery into another PostgreSQL instance. Stop
service writers before recording the source revision and row counts and taking
the backup for an upgrade. Configure the source and fresh recovery database as
distinct libpq services. Confirm both identities and provision the recovery
roles and grants independently. The archive retains the database objects and
records that the rehearsal checks. [pg_dump documentation](https://www.postgresql.org/docs/17/app-pgdump.html)

```sh
umask 077
BACKUP_DIR="$(mktemp -d)"
pg_dump --format=custom --no-password --no-owner --no-privileges \
  --dbname=service=bybit-quant-source --file="$BACKUP_DIR/quant.dump"
```

Record the archive SHA-256 alongside the revision and counts in a restricted
location. Use an archive from the identified source and compare the digest
against that record before restoration. Review the archive contents with
`pg_restore --list`, then restore into the independently provisioned empty
database in one transaction. [pg_restore documentation](https://www.postgresql.org/docs/17/app-pgrestore.html)

```sh
pg_restore --single-transaction --exit-on-error --no-password \
  --no-owner --no-privileges --dbname=service=bybit-quant-recovery "$BACKUP_DIR/quant.dump"
```

Verify the pre-upgrade revision, orders, audit events, sequences and protected
tables in the restored database. Keep service writers stopped. Use the trusted
recovery service and independently verified database name, schema and current
revision for the upgrade. Use `base` for the starting revision of a newly
provisioned empty schema.

```sh
uv run --project python --locked --extra postgres python -m quant_data.migrations \
  --postgres-service bybit-quant-recovery \
  --confirm-database "$RECOVERY_DB_NAME" --confirm-schema "$RECOVERY_SCHEMA" \
  --from-revision "$RECOVERY_ALEMBIC_REVISION"
```

The command uses Alembic head by default. For an intermediate rehearsal, pass
`--revision` with an explicit forward target. It verifies the target before DDL
and returns the committed revision. Recheck the authoritative records and
projection rebuilds before switching service connections. Retain the archive
and the original database during the rollback window. [Logical restore rehearsal](BUILD_REPORT_POSTGRESQL_RUNTIME.md#逻辑备份与恢复)

### Online recovery rehearsal

For a recovery exercise while the source is serving, keep a repeatable-read,
read-only transaction open and export its snapshot with `pg_export_snapshot()`.
Capture the source revision and fingerprints of the tables in that transaction.
Pass the exported snapshot to `pg_dump --snapshot` so the comparison and archive
cover the same committed data. Hold the exporting transaction open until the
dump finishes. Verify the archive digest, restore in a transaction to a separate
instance, and compare the recovered rows before migrating. A planned cutover uses
a fresh backup after stopping the source writers. [Synchronized snapshots](https://www.postgresql.org/docs/17/app-pgdump.html#APP-PGDUMP-OPTIONS) · [Deployment recovery exercise](BUILD_REPORT_POSTGRESQL_RUNTIME.md#2026-11-30-桌面部署库恢复)
