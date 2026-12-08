# Offline SQLite recovery evidence

Date 2026-11-23. The SQLite portion of AT-006 now has a verified restore path
for the backup emitted by the existing Alembic upgrade command. Every operation
in this receipt used synthetic databases and a temporary working directory.

The restore validates the staged image against the original upgrade receipt's
SHA-256. It then checks integrity through a read-only SQLite connection and
publishes atomically at a new filename. Publication refuses an existing or
concurrently created destination. The offline image checks are shared by the
migration and restore boundaries. Temporary directories contain any files
created during validation and are cleaned up on success or failure.

| Verification | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest -q python/packages/quant-data/tests/test_migrations.py python/packages/quant-data/tests/test_sqlite_recovery.py` | 0 | 19 tests passed. The operator CLI restored an actual Alembic backup byte for byte. Direct queries confirmed original schema, strategy metadata, trade fill, and risk-event audit records. An upgrade of the recovered copy preserved the records and extracted strategy config. Rejection tests covered checksum, empty or unreadable image, WAL, sidecars, occupied and racing destinations. |
| Temporary CLI rehearsal with `pnpm db:upgrade <source> --revision 0001_initial`, `pnpm db:upgrade <source>` and `pnpm db:restore <backup> <new-database> --sha256 <receipt-sha256>` | 0 | All three commands succeeded on the initialized fixture. Recovery preserved its pre-upgrade revision and seeded audit row. The migration CLI emitted its existing Python runpy warning. |
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff accepted 129 formatted files. Pyright reported no errors, warnings or information messages. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Nx, TypeScript, tooling and Bundle checks passed. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm nx show project quant-data --json` | 0 | Nx resolved the dedicated, uncached restore target. |

The first CLI rehearsal used a zero-byte placeholder instead of an initialized
SQLite file. The protected migration rejected it at the journal-sidecar gate
(exit 1). The successful rerun initialized a proper temporary SQLite file
with `PRAGMA user_version=0` before taking the backup. The first Ruff run
also reported an import-group formatting issue (exit 1), corrected above.

The workflow for selecting a recovery database is documented in
[the recovery procedure](ADR_MIGRATION_BACKUP.md#recovery-procedure).
This receipt does not certify PostgreSQL recovery, switching an active service
to a recovered database, or recovering exchange-side state. No production
or active Harness data was accessed.

`pnpm run sbom` and
`uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json`
both exited 0. `pnpm security:deps` exited 0 with no known npm or Python
vulnerabilities reported. The Python audit skipped six editable workspace
packages. `git diff --check` and the redacted scoped Gitleaks scan exited 0.

Final-source `pnpm python:test` exited 0 with 565 passed and 11 warnings
in 63.26 seconds. `pnpm --dir apps/dsh-plugin run bundle:lifecycle` exited 0
on official DSH 0.2.2-rc.5, including Host activation, successful upgrade,
failed-update restoration, removal and preservation of fixture state.
