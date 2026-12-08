# PostgreSQL storage for the Demo owner

## Requirement and drift

The project storage requirement (§19) calls for PostgreSQL and Alembic-backed operational storage. The Demo owner currently accepts a local SQLite file even though the Demo account, command, cancellation, and metric tables already support PostgreSQL. Its launch path also cannot use the PostgreSQL owner and entry gates used by Testnet.

## Design decision

Add `--postgres-service` as a storage selector for `quant-engine-demo`. The operator prepares the database with Alembic and supplies a trusted libpq service name. SQLite keeps its existing launch flag. Move backend and owner-lock selection into `open_bybit_database`. The caller selects an exclusive venue scope and consumes the engine, entry gate target, and owner lease. This keeps the advisory lock namespace and SQLAlchemy connection lifecycle out of the owner startup code.

Demo keeps the local UID lock in both modes for operators switching storage on one host. For PostgreSQL the backend lease covers the database, including other service aliases to that database. The existing Demo UID uniqueness constraint and reconciliation generation fence protect persisted identity. Opening a session and advancing its generation use the lease's physical PostgreSQL connection. Loss triggers protected teardown. Cleanup fences its own generation so a successor can resume from the stored receipt. The final native order and cancellation gates verify database ownership before their adapter calls.

The signed Demo identity, permission checks, action-specific inherited pipes, risk veto, and read-only DSH capability remain part of the launch contract. This work requires no new schema revision.

## Acceptance and file manifest

- `bybit_database.py`, `bybit_demo_owner.py`, `bybit_owner.py`, and `research_cli.py` share the backend selection and preserve the existing Testnet lock namespace.
- Quant engine process fixtures and the PostgreSQL CI job exercise the existing Demo IOC and cancellation recovery on both backends, plus lease loss and an alias attempting to own the same database. SQL assertions check persisted receipts and native event counts. The fixtures use signed synthetic responses and the Nautilus Sandbox.
- `docs/runbooks/demo-reconciliation-owner.md` and the bilingual READMEs document the service selector, exclusive ownership and operator recovery. `sdd/reports/BUILD_REPORT_POSTGRESQL_DEMO_OWNER.md` records the Verify Gate commands, exit codes and remaining release conditions.
