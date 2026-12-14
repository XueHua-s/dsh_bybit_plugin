# Protected Demo position exits

## Drift and acceptance

The project brief requires reduce-only trading, stop-loss and take-profit, and isolated Demo execution. The Demo owner currently launches native IOC entries and cancellations. The Testnet owner already has a private position-exit authorization and a signed order lifecycle for conditional exits.

- The Demo launcher accepts one short-lived private exit frame bound to its Demo account, profile, session and instrument. The frame authorizes a fixed reduction, full close, stop-loss limit or take-profit limit and includes a reviewed taker-fee ceiling.
- The Demo owner keeps entry protected. It rechecks signed Demo credential scope, cross-margin mode, current position, wallet and instrument rules. Native market evidence and the deterministic risk calculation bound release of the original durable order ID. Conditional exits use a fresh LastPrice, a price limit, GTC and reduce-only.
- The pinned Nautilus adapter uses its Demo REST execution path and the production public market stream used by Bybit Demo. Demo order reports settle only against the Demo ledger and order identity. Replacement owners reconcile an unresolved order without sending it again. A separate cancellation approval refers to the same command and client order IDs.
- Verify protected owner dispatch, adverse conditions, matching and conflicting reports, replay, and cancellation with sandbox execution and fixture-signed Demo reads. Verify the Demo REST order translation on an isolated loopback mock.

## Implementation decision

Reuse the existing private operator exit, native risk ledger, protected handoff, and signed cancellation. Carry the environment through risk-book reads and permit a Demo reduction only when it binds the exact position. Demo uses its existing approved fee ceiling because the standard private fee-rate endpoint is unavailable there. The signed cross-margin check still runs. This uses the existing `0024_demo_order_metrics` baseline and persistent command JSON. Mainnet uses a separate approval store and stays outside the Demo launcher.

The pinned Nautilus Demo HTTP writer carries direction and trigger price, and omits the general `triggerBy` field. Bybit documents the field as optional. The Demo Nautilus client supplies that compatibility field through one fixed signed REST request for the two scoped conditional types. The standard native adapter still owns order admission, events, private reports, queries and cancellation. No retry or redirect may carry that request. The same engine configuration turns off the unused one-time global status seed, leaving scoped instrument loading and live subscriptions in place.

[Bybit Demo API](https://bybit-exchange.github.io/docs/v5/demo) · [Bybit order contract](https://bybit-exchange.github.io/docs/v5/order/create-order) · [Pinned Nautilus HTTP submission](https://github.com/nautechsystems/nautilus_trader/blob/v1.231.0/crates/adapters/bybit/src/http/client.rs#L2393-L2497)
