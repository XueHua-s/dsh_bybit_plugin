# Testnet emergency freeze and managed-order stop

Date 2026-11-23. The previous worker protects individual operator order
windows and can cancel one identified order. AT-022 still needs a durable
account-wide entry freeze and reconciliation of managed outstanding orders.

Use a separate local operator command against the same migrated SQLite
database and exact Testnet session/account. `freeze` disables new entries.
`stop` additionally authorizes cancellation of the worker's previously
admitted open orders. `resume` requires the current freeze revision and
leaves ordinary signed readiness and risk gates in force. An operator
request ID can be replayed safely. Stop intent and progress survive worker
restarts. Cancellation and separately authorized position exits can still
run while entries are frozen. Positions are never flattened by a stop.

The append-only emergency journal is the source of the entry control
state. Keep it independent of the transient session protection reason so
reconciliation, process shutdown and generation changes cannot clear it.
Use one local interprocess lock to serialize control writes and the final
opening-order window through the synchronous Nautilus handoff. The opening
authorization carries the expected control revision and is checked against
the process's initial and current state. A freeze followed by a resume
invalidates an older authorization. Stop does not
retract a local handoff that preceded it. Reconcile those orders by their
original client IDs and cancel verified remaining quantities.

When the protected native worker observes an active stop, it checks signed
key permissions and a fresh complete account revision before canceling
one verified managed order through the existing durable cancel path.
Journal each target once per stop revision. Report uncertain or uncovered
orders without canceling orders outside the signed identity and native
instrument scope. Require resolved pre-stop obligations before resuming.

Manifest covers the entry journal, ledger guards, local interprocess lock,
CLI, native stop drain and observation, isolated process/database tests,
README and runbook. The existing Alembic journal stores all control events.
The current DSH background scheduler runs simulated research. Connecting
future DSH Testnet scheduling to this entry latch remains part of its
separate execution bridge acceptance.
