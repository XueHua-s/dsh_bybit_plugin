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

Execute o **SDD Build by RDD**.
