# Protected native Testnet owner recovery

The architecture requires automatic recovery and operational health checks.
[Define](DEFINE_BYBIT_AI_QUANT.md) AT-005, AT-010, AT-012, AT-015 and AT-022
cover observability, bounded shutdown, account protection, reconciliation
and emergency control. The existing private stream reconnects on its own.
The pinned Nautilus node ends the process on transport loss, runtime exit or
startup timeout. The runbook delegates replacement to an external supervisor
without supplying a recovery loop that can reuse an inherited credential
while discarding the current launcher grant.

## Design decisions

- The existing worker keeps its exclusive database lock while it retires
  a failed native attempt, waits, and constructs replacements. Each attempt
  creates a new stream, native node and status listener. The stream advances
  the durable generation before a replacement can become ready. The owner
  re-verifies the signed Testnet identity for every new native node.
- Default to two replacement attempts over one CLI lifetime, with one and
  two seconds of interruptible backoff. Allow `--native-restart-limit` from
  zero to three. Recover known transport, node, startup and background
  faults only after successful teardown and durable account protection.
  Invalid identity, configuration, storage and teardown failures exit to
  the service supervisor. Preserve normal shutdown on SIGINT or SIGTERM
  during both an attempt and its backoff.
- Only the first attempt receives an operator action or strategy execution
  grant. The replacement advertises observation and advisory planning through
  a newly scoped capability. It has no proposal socket. Reconciliation and
  the existing durable emergency-stop cancellation policy can still process
  claims from the same account. Native submission recovery follows the
  original durable order IDs and does not resend uncertain work.
- The supervisor owns process signals, the service thread pool, backoff and
  sanitized lifecycle events. Nautilus installs loop callbacks and an
  executor during construction. Restore the supervisor callbacks and pool
  after construction. Dispose each native kernel and its separate executor
  without closing the service loop. An unverified teardown prevents retry.
- Report a native restart count in stdout and the authenticated status. The
  DSH card shows native connection state and restart count separately from
  entry mode. The updated SDK also accepts older owners that omit the counter.
  An earlier strict SDK needs the updated Bundle to read the expanded status.
  The original market, order and reconciliation monitoring retains its
  existing sources and units. No prompt, dependency or database schema changes.

## Files and acceptance evidence

| Files | Responsibility |
| --- | --- |
| `bybit_owner_supervisor.py`, `bybit_owner.py`, `bybit_owner_bootstrap.py` | Native attempt lifecycle, protected recovery and CLI wiring |
| `bybit_native_node.py` | Tear down the per-node kernel and executor |
| `bybit_status_api.py`, `bybit_status_server.py`, Testnet OpenAPI and TypeScript generated contract, `client-engine.ts` | Publish and display measured restart state |
| `test_bybit_owner_process.py`, `test_bybit_strategy_execution_process.py`, `testnet-observation-process.ts` | Prove restart, budget, lock and shutdown behavior in a real isolated process with Nautilus Sandbox and signed local fixtures, then read the recovered status from the built DSH Host |
| `README.md`, `README.zh-CN.md`, Testnet owner runbook, architecture audit and Build report | Record CLI, behavior, limits and executed checks |

The process gate should exercise recovery after a native transport fault,
database lock ownership during backoff, generation advancement, protected
shutdown during backoff, exhaustion of the restart budget, and observation
without reuse of a first-attempt execution grant. Verify checked-in contracts,
protected logs, the full local Verify Gate, and dependency and secret scans.
Authenticated venue recovery and replacement after process kill remain
external acceptance.
