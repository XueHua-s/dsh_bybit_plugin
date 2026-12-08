# Testnet restart and admission reconciliation fence

AT-015 requires resolving a possibly sent order before retry. Generation
changes currently protect the account but leave in-flight native commands
marked dispatching. Activation can clear protection based on a complete
account snapshot even if it contains no resolution of those commands.
Native admission also refreshes the generation/revision after calculating
risk, which can bind a decision to different evidence.

Move the account's scoped in-flight native commands to reconciliation-required
in the same transaction as the generation fence. The native ledger takes a
conditional account-row write lock before claiming dispatch, so restart and
claim serialize on the same row. Preserve identities, fills and reservations. Require those commands to have a known outcome before activation.
The existing immutable ledger transition remains the durable audit source.
Keep decision inputs bound to the generation/revision captured before risk
evaluation and invalidate process-local preflight when a generation changes.
The native ledger already rechecks generation and revision transactionally.

Manifest includes the data recovery boundary, native ledger and reconciliation store,
engine admission and Bybit session, data and engine regression tests and the
build receipt. Test with migrated temporary SQLite fixtures. The venue adapter
and ingestion of verified venue outcomes remain future integration gates.

Execute o **SDD Build by RDD**.
