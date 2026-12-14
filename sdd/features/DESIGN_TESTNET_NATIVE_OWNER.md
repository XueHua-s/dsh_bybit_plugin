# Testnet native node in the independent owner

Date 2026-11-23. The durable handoff design built a Testnet node without
starting it. The account observer already owns the database lock, private
stream and generation. Running a separate node against the same account
would leave two lifecycle authorities. Extend `quant-engine-testnet` with
an explicit, scoped native mode under the existing owner and lock. The
existing command without a native symbol remains an account observer.

The signed Testnet API identity check returns the exact credential pair used
to build the pinned node on the worker's main event loop. Bybit data and
execution stay inside that node. The strategy subscribes to quote ticks only
for configured instruments. The owner reports connection, queue and latency
facts without activating the account or exposing order controls. Node readiness
requires cached instruments, started engines and active public, private and
trade sockets. A startup deadline, node exit or subsequent transport loss
ends the worker in protection. A service supervisor can replace it, and the
next generation reconciles through the existing signed reader.

The pinned constructor installs its own signal callbacks and default executor.
Restore the process owner's callbacks immediately after construction, before
starting the node. On shutdown, protect durably, close the private reader and
stop the node on its loop before releasing the database lock. The owner emits
terminal success only after cleanup succeeds. Suppress raw adapter logs and
keep diagnostics to process facts and fixed reasons.

Manifest covers the native node and runtime, the reconciliation owner's
composition and CLI, subprocess tests, runbook, bilingual summaries and Build
receipt. Verify the real pinned factory without dialing and exercise the owner
in a fresh process against local signed-read and socket fixtures, including
identity refusal, loss after connection and SIGTERM. Authenticated Bybit
transport, order entry, cancel and venue timing remain separate acceptance
checks.
