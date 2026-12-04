# Durable handoff to the Nautilus Testnet strategy

The native admission flow claims a durable command but has no Nautilus
strategy handoff. Add a second one-shot ledger event immediately before the
owner-loop strategy submission. Revalidate account generation, reconciliation
revision, emergency state, reservation and risk expiry under the same account
write fence. Load the canonical command from the ledger, preserve its client
order ID and reject a second handoff. Map only a server-owned cached linear
USDT instrument. Any ambiguous local submit outcome protects the account and
leaves the original identity for reconciliation.

Wire the pinned Nautilus Bybit data and execution factories in a dedicated
node builder. Explicit credentials and Testnet Linear configuration are
required, with zero automatic HTTP retries. The builder constructs a node
without starting it. The owner uses the standard Strategy submission path.
Record a monotonic local-to-acceptance sample only when the exact pending
order produces a native acceptance with a venue order ID.

Manifest includes the native ledger/command ledger, the native order mapper
and strategy/node builder, engine handoff coordinator, test fixtures and
verification receipt. Tests exercise native routing with the sandbox venue,
and construct the pinned Bybit client without connecting it. Live Testnet
authorization, startup owner composition and cancel handling remain separate.

Execute o **SDD Build by RDD**.
