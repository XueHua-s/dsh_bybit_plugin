# Native Testnet market evidence and reservation valuation

Date 2026-11-23. The prepared native order uses a scoped catalog and exact
amounts, but it currently allows stale or missing market evidence. Project the
cached Bybit USDT perpetual quote, funding update and instrument rules on the
owner loop. Reject missing or future evidence, crossed or empty quotes,
unknown minimum notional and expired funding periods. Reject a limit order
whose price excludes the observed executable side, whose size exceeds the
visible level or whose observed executable notional misses the venue minimum.

The risk evaluator already charges the larger of executable price and limit.
Persist that same price in the durable reservation so the next assessment and
partial-fill settlement cannot understate the approved exposure. Round the
derived reservation upward to ledger precision. Keep the persisted order size
and price exact. Use the engine's evaluation time for freshness checks and
require positive funded preflight evidence for the command's own instrument
at admission and again at handoff.

The Bybit adapter routes funding updates from perpetual tickers. Subscribe to
funding alongside quotes for the preconfigured instruments and enforce both
exchange and local timestamps. Keep the market projection independent of
account, session activation and policy. The eventual context source must pair
it with coherent private and risk-budget evidence before evaluating an order.

The signed wallet adapter originally relabelled account-level USD totals as
USDT. The Bybit wallet contract distinguishes USD totals and coin equity. Store
the raw totals with their currency and add USDT risk capital only when the
wallet contains usable, priced USDT collateral. Cap the converted totals by
the relevant coin evidence, exclude bonuses and locked amounts, and round
down. Preflight fails closed when a positive balance has no supported USDT
valuation. Reconciliation can still preserve and settle the signed report.
Historical wallet rows retain their prior shape. The new risk capital fields
identify the explicitly converted amounts.
[Bybit wallet balance contract](https://bybit-exchange.github.io/docs/v5/account/wallet-balance).

Manifest covers the execution market and wallet projections, native strategy,
signed Bybit reader and report normalizer, Testnet session, engine admission
and handoff, shared reservation valuation, regression tests and build receipt.
Separate signed transport fixtures from the report joins to respect the
repository's source length limit. An authenticated venue receipt and a complete
risk context producer remain required by the original execution design.
