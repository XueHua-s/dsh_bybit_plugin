# DSH Testnet status bridge and scheduling fence

Date 2026-11-23. The Testnet worker has a durable entry latch and native
order receipts, while DSH sees only the independent public market service
and synthetic internal paper. The Testnet scheduler does not consult the
entry latch. This is drift from AT-013, AT-022, AT-027 and AT-028.

Expose a separate optional, read-only FastAPI listener in the existing
Testnet owner process. Bind a numeric loopback socket before provisioning
a same-user capability through the protected Unix socket protocol already
used for paper. Use a distinct Testnet scope. Expose coherent, redacted
status and the durable order receipt by original request ID. The Host uses
generated OpenAPI types and runtime validation, checks the environment and
session, and keeps capabilities outside tool and dashboard values.

When the Host is configured for this bridge, a Testnet background wake-up
reads current positive scheduling state before creating or starting an AI
session. Bind the cycle to the observed entry-control revision and recheck
before journaling a background proposal. Unavailable, frozen, stale,
changed or wrongly scoped evidence blocks the cycle or its proposal.
The configured scheduler still runs the existing simulated research
contract. Exchange proposal intake must separately bind validated strategy
selection, authoritative target sizing and trusted operator policy. The new
listener grants only status and receipt observation.

Add an observation-only Host tool and a view on the authenticated DSH
bridge. Expose bounded connection, reconciliation and entry-control facts.
Ship no credential or opening authority in the Bundle configuration.

Manifest covers the common local capability protocol, owner status server
and native request reader, FastAPI contract and generated SDK, DSH Host
configuration and scheduler gate, isolated end-to-end checks and docs.
The existing database schema and original submit/cancel/exit permissions
are sufficient for this bridge. Authenticated venue execution, DSH
proposal submission and browser acceptance remain separate gates.
