# Public Testnet trade observations

## Drift and acceptance

Brief §11 requires access to public trades. The native execution owner uses a latest trade for order-risk checks. The independently deployed market service and its DSH observation tools expose current tickers, depth and liquidations. They lack a recent trade window that the operator and research Agent can read without accessing a private owner.

- Subscribe to `publicTrade` for the engine's configured public Linear Testnet instruments. Validate the subscribed symbol, timestamps, exact price and quantity, taker side and message limits. Deduplicate a replay by trade ID while preserving distinct trades that share a cross sequence. Reject conflicting replays and malformed batches atomically.
- Expose at most 60 trades matched in the preceding minute from the currently acknowledged WebSocket connection. Order the projection newest first. Clear the tape on reconnect and indicate when an in-window trade exceeded capacity. A live quiet subscription can return an empty window. An unacknowledged or disconnected subscription is unavailable.
- Observe the bounded tape through the market engine's existing loopback capability, a generated and validated SDK method, and `quant_get_market_trades` in DSH. Keep it in the public Testnet evidence path and reuse the existing connection heartbeat and supervisor.
- Verify batching, shared sequence and deduplication, stale data, reconnect, authentication, SDK rejection and Host outcomes. Run a credential-free live public Testnet probe and record the actual results independently of the fixtures.

## Implementation decision

The trade tape owns event identity, validation, sorting and retention. It is rebuilt with each WebSocket connection and feeds the read-only service without adding per-trade writes to the ticker persistence queue. This observation supports future market research. It carries a bounded window with an explicit observation start and capacity flag, so consumers can distinguish quiet periods and incomplete samples. [Bybit public trades](https://bybit-exchange.github.io/docs/v5/websocket/public/trade)
