# Independent Testnet reconciliation owner

The authenticated private stream and signed report join are available as
engine libraries. Add a dedicated operator entry point to own their process
lifetime, so reconnect and periodic reconciliation run without a DSH Tool or
dashboard request.

The worker binds an explicit trusted Testnet profile to a pre-migrated SQLite
database. The operator launcher hands the credential pair through an inherited
pipe, with byte and time limits and no argv, environment or logging path.
Take an exclusive database ownership lock before creating the account session.
The worker starts protected and emits only bounded, credential-free JSON
health facts. A healthy private stream drives periodic signed reconciliation.
SIGINT and SIGTERM stop intake, await inflight work, fence the account and
release the lock. No listener or order-entry action is exposed. Venue order
authorization and the final live trading service remain separate.

Manifest: operator CLI, credential provisioning and owner lifecycle, package
entry point, isolated process tests, bilingual README, runbook and receipt.

Execute o **SDD Build by RDD**.
