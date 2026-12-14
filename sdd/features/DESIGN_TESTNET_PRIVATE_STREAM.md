# Authenticated Testnet private stream

Signed REST reconciliation needs an independent source of private order and
execution events and a way to detect gaps. Add an engine-owned asynchronous
reader for the fixed Bybit Testnet private endpoint. Verify the account over
the signed read provider before authenticating the socket with the same
credential. Wait for authentication and both linear subscriptions; heartbeat
expiry, invalid frames, overflow and disconnect revoke readiness and advance
the durable generation. Reconnect with bounded backoff. Use the existing
native-event DTO and keep private evidence separate from REST settlement.

The reader owns a bounded buffer per generation. Collect REST outside the
socket loop. Commit only if the generation and buffered view are still
current, and consume the buffer only after storage succeeds. If events arrive
while committing, protect the account before reporting success. Completing a
report does not activate trading. Platform ownership and live credential
provisioning remain separate acceptance steps.

Manifest includes the signed provider and wire mapper, engine session and
private stream, dependency floor for the locked WebSocket client, isolated
socket/SQLite tests, SBOM and verification receipt. Wire references are the
official [connect](https://bybit-exchange.github.io/docs/v5/ws/connect),
[order](https://bybit-exchange.github.io/docs/v5/websocket/private/order)
and [execution](https://bybit-exchange.github.io/docs/v5/websocket/private/execution)
specifications.

## WebSocket upgrade limits and short-lived connections

The connector discarded HTTP upgrade status while enforcing direct
connections. A 429 therefore entered the ordinary reconnect loop without its
`Retry-After` delay. A socket that authenticated and subscribed also reset
reconnect backoff even when it immediately disconnected. Both behaviors can
increase connection pressure while an account owner needs to recover. [Bybit
WebSocket connection limits](https://bybit-exchange.github.io/docs/v5/ws/connect#ip-limits)

- Reuse the existing Bybit HTTP cooldown rules when the private WebSocket
  upgrade receives HTTP 429 or an explicit `access too frequent` 403. The
  connector passes only a duration to the owner. The owner waits for the
  later of its existing backoff and the exchange cooldown, using an
  interruptible monotonic wait. Socket upgrade redirects remain denied and
  private response bodies and headers stay in the transport. [Bybit rate
  limits](https://bybit-exchange.github.io/docs/v5/rate-limit)
- Apply exponential backoff until a subscribed connection has run for a
  heartbeat interval. Fence each lost subscribed generation before reconnect.
  The owner stays protected during cooldown and the replacement connection
  must use the existing signed reconciliation path.
- Exercise rejected and accepted upgrades over loopback through the production
  connector. Verify both exchange cooldown and repeated short connections,
  including immediate shutdown during a long cooldown.

Execute o **SDD Build by RDD**.
