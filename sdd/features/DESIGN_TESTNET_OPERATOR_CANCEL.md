# Operator-authorized Testnet cancellation

Date 2026-11-23. The worker can submit one operator-authorized IOC order and
settle signed reports. The AT-022 emergency lifecycle still lacks a way to
freeze new exposure while requesting cancellation of an already open order.

Add a separate expiring launcher authorization for a single durable order
command ID. A worker taking this action remains protected. It verifies
current Testnet order permissions and takes a fresh signed reconciliation
with a healthy, drained private stream. The target must be an open
Testnet command owned by this account session. Match its client ID, venue ID,
instrument and filled quantity to the active Nautilus cache. Pin the node's
strategy claim to configured instruments so Nautilus can recover the strategy
owner of a venue order after a worker restart. The exact ledger and cache
guards still decide which command may be canceled.

Using the existing append-only emergency event table, record the freeze and
cancel claim before native dispatch. Match an identical replay to the prior
claim and refuse a different target under the same request ID. Do not change
the submit command, reservation or position at handoff. Normal signed order
and fill reports settle its remainder; an order can also fill while the cancel
request is in flight. Block fresh exposure while a claimed cancel has a
nonterminal order. A fresh explicit cancellation can query and target the
same order under a new request ID after an uncertain result. Never send a
category-wide cancel or an automatic position close.

Manifest covers the append-only cancel store, activation guard, trusted
launcher parser and owner integration, Nautilus cache and native cancellation,
subprocess and storage regressions, bilingual README and the runbook.
The existing Alembic 0007 schema holds the new events. Live venue acceptance
and position-reduction and close authorization remain separate requirements.

[Bybit cancel order](https://bybit-exchange.github.io/docs/v5/order/cancel-order) and
[NautilusTrader Bybit integration](https://nautilustrader.io/docs/latest/integrations/bybit/).
