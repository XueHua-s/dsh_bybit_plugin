# Recover the DSH background scheduler

The architecture requires recoverable Agent execution and protected operation when an order outcome is uncertain. The current Host scheduler owns its timer, retry counter, active cycle and receipts only in memory. A restart can drop those protections. Internal-paper submission also needs a cycle check immediately before dispatch, after asynchronous fixture reads.

## Acceptance

- When two Hosts share a local Profile state path, only one can run the opt-in scheduler. A stopped or killed owner releases the lease. A waiting Host can resume the saved cadence or the failure policy.
- Before a scheduled decision reaches the local journal or an authenticated Python mutation, the Host durably records the original identity. A restart queries only that identity. A missing or inconclusive receipt keeps model dispatch disabled. An interrupted turn without a pending write restarts after applying the failure budget.
- A confirmed local journal decision, terminal internal-paper receipt or authenticated Testnet strategy receipt gives the same evidence as the ordinary tool path. A Testnet queue receipt confirms durable admission only. Subsequent order handling belongs to the native owner.
- Local state is scoped to the configured state path and scheduler environment. Corruption fails closed. Disabled, Demo and Mainnet Profiles do not acquire a scheduler lease. Credentials, prompts and raw responses are excluded from the checkpoint.

## Design

One local SQLite write transaction holds the Profile lease. It carries no application data and needs no schema. Checkpoints use a versioned, atomically replaced JSON sidecar, flushed before dispatch. SQLite releases the transaction when the owning process terminates. This avoids time-based takeover of a paused but still-running Agent and keeps local runtime coordination separate from the Python execution ledger. The lease covers both environments that may share the Profile state file. A separate checkpoint for each environment keeps the original correlation through configuration changes. Use a local filesystem for the Profile state path. [SQLite transaction behavior](https://www.sqlite.org/lang_transaction.html) · [Node SQLite API](https://nodejs.org/download/release/v22.20.0/docs/api/sqlite.html)

Extract per-cycle receipt reservations from the scheduler into one module. That module owns pending, committed and ambiguous writes. The scheduler owns eligibility, cadence, Agent lifetime and backoff. Host tool handlers pass the exact generated identity at the dispatch boundary. Recovery uses the existing read-only authenticated Python or local journal interfaces. It never constructs another mutation. An uncertain Agent shutdown retains the local lease until cleanup is confirmed or the Host exits.

## File manifest and gate

Change the Host scheduler and its contract, extract receipt and checkpoint modules under `apps/dsh-plugin/src/lib/`, wire the Host dispatch and observation paths, and add process coverage under `apps/dsh-plugin/test/`. Update the bilingual READMEs, operator runbook and audit with measured scope. No prompt changes or Alembic revisions are needed for the local lease.

Run the built Host scheduler tests, including competing Node processes and hard-stop recovery. Run `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`, `pnpm --dir apps/dsh-plugin run typecheck:tests`, the packaged paper/strategy fixture tests and DSH Bundle activation. Record external or unavailable acceptance separately.
