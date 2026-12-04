# PostgreSQL model registry

The storage requirement covers immutable model versions and research evidence. Alembic already provisions that schema on PostgreSQL. The record, attach, review and lookup CLI operations and the research Lab's source connector currently select SQLite only.

Reuse the current ledger, transaction serialization and digest verification. Offer the trusted libpq service selector for the model CLI and a distinct model source selector for `quant-engine`. Open the Lab source with PostgreSQL read-only transactions. Preserve the existing content-addressed outputs and the separate result artifact store. Batch schedules and prospective trials remain on their existing entry points.

Verify the normal CLI with concurrent identical registration, retrieval of the original evidence and lookup through the actual Lab read path. Use a PostgreSQL write attempt to test the source connector's read-only behavior. Keep the results and the release limits in the build report.
