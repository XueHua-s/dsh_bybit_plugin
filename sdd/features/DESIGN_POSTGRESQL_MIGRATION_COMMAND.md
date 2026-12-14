# PostgreSQL migration command

The production storage requirement uses Alembic, with an independently confirmed target and a backup and recovery procedure. The production workers can connect to an already migrated PostgreSQL target. `quant_data.migrations` currently exposes an operational command for SQLite only, so the PostgreSQL recovery runbook lacks an equivalent command for upgrading the verified candidate.

Extend the existing CLI with a trusted libpq service selector and explicit database, schema and starting revision confirmations. Scope migration SQL to the confirmed schema. Take a transaction-scoped lock to serialize two invocations and verify the resulting revision inside the migration transaction. PostgreSQL rolls back a failed upgrade. Reuse the forward-only Alembic history check. Keep the SQLite snapshot and replacement behavior through its existing launcher.

Apply the command to a new provisioned database or a restored candidate in the documented maintenance procedure. The existing logical archive and SHA-256 recovery procedure supplies the backup. The command takes no raw connection string. Diagnostics expose fixed failure information and a successful revision. Service enrollment and production cutover remain operator actions.

The PostgreSQL matrix tests wrong target and revision, migration lock contention, fresh initialization, a second run against the confirmed revision, and durable receipt retention across an upgrade. Update the migration runbook and bilingual READMEs with a usable invocation and record the real checks in the build report.
