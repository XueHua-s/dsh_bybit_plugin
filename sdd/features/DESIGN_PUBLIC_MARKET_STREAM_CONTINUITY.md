# Public market stream continuity

## Drift and acceptance

Section 11 of the project brief requires snapshot and delta handling, sequence checks, gap recovery, and heartbeat monitoring. The independent Testnet engine only subscribed to tickers. It could merge a delta received after reconnect with values from the previous connection. The DSH public REST order book is a separate point-in-time read.

- A new socket starts a new generation. Ticker snapshots replace previous fields, orphan deltas are ignored, and disconnected or outdated generations are unavailable. Regressive exchange timestamps and backwards cross-sequence are ignored. A malformed ticker frame on a symbol with an established snapshot forces resynchronization before subsequent deltas can affect its quote.
- The engine subscribes to the public linear 50-level book for its configured symbols. It applies deltas only after a snapshot, uses exact decimal prices and sizes, and reconnects for a new snapshot after invalid or discontinuous updates. The engine treats a skipped update ID as a gap and does not assume the exchange cross-sequence is contiguous.
- The socket sends Bybit application heartbeats every 20 seconds. The stream reconnects if a configured symbol produces no usable ticker for 45 seconds or a depth snapshot does not arrive within 45 seconds of subscribing. Prolonged ticker queue backpressure also reconnects to obtain a fresh snapshot.
- The existing unsigned DSH market read tool also accepts `kind: trades` for spot or linear recent trades. The page is bounded to 60 entries, retains decimal precision and venue timestamps, and validates category, symbol, and unique execution IDs. [Bybit recent trades](https://bybit-exchange.github.io/docs/v5/market/recent-trade)
- The authenticated market API and generated SDK expose a fresh, bounded depth snapshot; the DSH Host exposes it as a read tool. Stale, uninitialized, and disconnected books return HTTP 503. The existing public REST market tool retains its spot and on-demand coverage.

## Implementation decision

Transport owns connection identity, heartbeats, and recovery. The depth-book module owns wire validation and atomic updates. Transport materializes ticker deltas within each connection. The service drains these events into its existing database projection. Depth is ephemeral because it is invalid on disconnect and must be rebuilt from the exchange snapshot. API and DSH reuse their existing local authority and schema validation.

References: [Bybit order book](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook), [Bybit tickers](https://bybit-exchange.github.io/docs/v5/websocket/public/ticker), [Bybit WebSocket connection](https://bybit-exchange.github.io/docs/v5/ws/connect).
