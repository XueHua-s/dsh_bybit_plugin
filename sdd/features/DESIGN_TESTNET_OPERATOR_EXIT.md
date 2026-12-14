# Operator-authorized Testnet reductions and closes

Date 2026-11-23. The existing Testnet worker has native IOC submit and a
protected cancellation path. AT-022 still requires separate authorization
for position reductions and closes.

One expiring launcher frame scopes an IOC reduce-only order to one session,
instrument, signed position side and exact expected position size. A
reduction authorizes a positive quantity smaller than the signed position.
A close authorizes the position's entire confirmed size. A changed size,
side, profile, intent or scope fails closed. An IOC can fill partially, in
which case another explicit authorization is required for a new attempt.

Keep new exposure protected throughout the operation. Check signed Testnet
key permissions, account mode, position/fee evidence, recent signed wallet
and current instrument rules. Independently enforce price, precision,
minimum and maximum quantity, notional, executable depth, spread, slippage
and fee affordability. Opening-position limits such as gross exposure or a
daily-loss brake do not grant or veto this separately protected action.
Confirm the same exact one-way position at both the signed ledger and native
cache boundaries. Refuse competing reservations or open orders on that
instrument. The native strategy sets both IOC and reduce-only.

Reuse the durable command/reservation and one-shot dispatch claims. Preserve
prior order fingerprints by including the expected position quantity only
in newly authorized exit commands. Append the protected action to the
existing emergency journal. Bind each dispatch to that command and the
current generation/revision. Keep the same client order ID on recovery and
use signed reports to settle the original command. An IOC fill receipt is an
order result. Position evidence remains separately reconciled.

Manifest covers the signed position projection, protected ledger guard,
exit risk policy, launcher/bootstrap, native position guard, sandbox
regressions and operator documentation. The existing Alembic schema stores
the new intent and journal facts.

[Bybit order semantics](https://bybit-exchange.github.io/docs/v5/order/create-order)
and [NautilusTrader Bybit integration](https://nautilustrader.io/docs/latest/integrations/bybit/).
