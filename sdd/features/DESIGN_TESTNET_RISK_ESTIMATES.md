# Native Testnet risk estimates

Date 2026-11-23. Native admission still requires an estimate source for
proposed orders, pending reservations and correlations. Add an engine-owned
implementation using the account's verified mode and configured leverage,
Bybit's tier and fee evidence, fresh Nautilus mark/quote/funding observations,
and the same signed wallet and position revision used by the ledger.

For cross-margin USDT one-way contracts, estimate the distance to an
account stress limit. Shock every gross leg adversely, include pending
orders and the proposal, and charge mark drift, adverse fill basis, fees,
one funding period and maintenance at the stressed aggregate symbol tier.
Use available margin as the budget. Ignore hedging benefits, margin already
held on positions and tier deductions. Use a downward-rounded search for the
largest covered adverse shock, capped at 100 percent. This is a conservative
stress estimate under the stated scenario. Bybit's actual liquidation process
uses live account-wide maintenance margin and can change independently.

Use authenticated read-only account mode, leverage, fees and out-of-scope
exposure checks. Keep full-notional reservation arithmetic and check configured
venue leverage separately against the policy and stressed risk tier. Refuse
unsupported portfolio or isolated margin modes and hedge-mode symbols at
this admission boundary. The existing native order schema has no explicit
hedge position index. The reader cannot change the venue's settings.

Calculate Pearson correlation from 48 consecutive paired hourly mark-price
returns over 49 fully closed candles. Align histories by their actual hour.
Missing hours, stale evidence or undefined correlation block multi-symbol
admission. The native context source consumes already acquired references and
therefore performs no network reads on the native order loop.

Manifest covers the GET-only reference reader, native mark cache projection,
reservation pricing facts, cross-margin stress calculation, paired-return
correlation, concrete engine context integration, tests and build receipt.
Production activation and the authenticated Testnet venue lifecycle still
require separate acceptance.
[Bybit cross-margin rules](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process?tabIndex=2),
[risk tiers](https://bybit-exchange.github.io/docs/v5/market/risk-limit) and
[mark-price candles](https://bybit-exchange.github.io/docs/v5/market/mark-kline).
