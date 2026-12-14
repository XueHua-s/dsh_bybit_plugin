# Authenticated Testnet reconciliation reports

The reconciliation store can settle a complete joined report but the signed
Testnet provider previously counted pages without producing the report rows.
Connect the existing GET-only provider to the session's known native orders.

Collect USDT-linear open orders and positions across pages, the Unified
wallet, and the exact original order when an unresolved client ID is absent
from open orders. Query realtime by that ID before falling back to order
history. Fetch trade executions by verified venue order ID. Bind one resolved
credential to the whole batch and confirm its expected account identity first.
Normalize and return only known fields. Use fixed Testnet routes, reject
redirects, cap pagination and reconciliation work, and reject mismatched IDs.
Missing evidence keeps the snapshot incomplete. Private-stream health remains
explicit input from an engine-owned caller. Signed REST reads alone cannot
activate trading or supply private-stream evidence.

Manifest includes the signed provider, report reader, engine session,
reconciliation-store lookup, isolated provider-to-ledger integration tests,
and build evidence. Production credentials and venue writes are outside this
slice. Official references cover
[open orders](https://bybit-exchange.github.io/docs/v5/order/open-order),
[order history](https://bybit-exchange.github.io/docs/v5/order/order-list),
[trade history](https://bybit-exchange.github.io/docs/v5/order/execution), and
[positions](https://bybit-exchange.github.io/docs/v5/position).

Execute o **SDD Build by RDD**.
