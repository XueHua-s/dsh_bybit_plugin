# Operator-authorized Testnet conditional exits

## Drift and acceptance

Project brief §12 requires stop, take-profit, and stop-loss orders. The signed owner can observe conditional orders and block conflicts, but the existing operator frame can only place an immediate limit reduction. The pinned Nautilus Bybit bridge derives the venue trigger direction from side and native order type. Its Python single-order submission path leaves the price reference to the pinned client, which uses `LastPrice` by default.

- Add independently reviewed `stop_loss` and `take_profit` actions to the existing Testnet private exit frame. Each action binds the exact one-way position, a positive fixed quantity, trigger and limit prices, and independent risk limits. An expired or mismatched authorization does not dispatch.
- Use a fresh actual native last trade to confirm the trigger starts on the correct side. Recheck the quote, instrument rules, quantity, fees, available funds, maximum notional, spread, depth, and the adverse difference between trigger and price limit. Gaps can leave a triggered limit unfilled.
- Dispatch a reduce-only Nautilus `STOP_LIMIT` or `LIMIT_IF_TOUCHED` order under its original ledger client ID. Persist intent and distinguish it from an ordinary IOC exit. A submitted conditional order can remain active after the frame expires.
- Accept matching signed working, triggered, filled, and cancelled reports. Keep the original identity and reservation through protected restart. Refuse contradictory conditions, and block entry until the pending exit settles. Permit a separate existing cancellation approval for the original order, subject to signed and native cache identity.
- Check the launcher, risk limits, actual native sandbox placement and triggering, a limit gap, signed fixture recovery after restart, and cancellation. Demo and Mainnet conditional submission require their own owner wiring and verification.

## Implementation decision

The command JSON retains the reviewed trigger and its order class. Existing command fingerprints remain byte-compatible. The existing position-exit path retains generation fencing, admission, dispatch, and audit responsibilities. The deterministic evaluator uses the trigger as the limit's price reference for conditional orders, and the native preparation path independently rereads the recent last trade. Signed settlement binds the condition through the normal order identity. The native cache checks the same order type and trigger before cancellation while it is still waiting. These additions use the existing ledger schema and the existing trusted private descriptor.

The Testnet data client disables Nautilus's unused instrument-status poll. With the upstream default, initialization waits for the full venue status catalog even after loading the scoped instrument and connecting its WebSocket. The scoped instrument load, ongoing instrument updates, and live market subscriptions still run. This override applies to Testnet.

[Bybit conditional orders](https://bybit-exchange.github.io/docs/v5/order/create-order) · [Nautilus Bybit adapter](https://nautilustrader.io/docs/latest/integrations/bybit/#orders-capability) · [Pinned native WebSocket mapping](https://github.com/nautechsystems/nautilus_trader/blob/v1.231.0/crates/adapters/bybit/src/websocket/client.rs)
