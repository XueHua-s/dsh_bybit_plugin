# Settle original Testnet commands from reconciled reports

AT-015 requires accounting for the original possibly sent order before
reactivation. The current store retains reports and private events separately,
but it does not transition a native command or settle its reservation.

Inside the reconciliation transaction, apply complete order reports only
to native commands owned by the account and identified by their original
client order ID. Check symbol, side, original quantity, venue identity and
the sum of matching execution quantities. Use the append-only command event
namespace to bind a stable venue ID digest and deduplicate cumulative states
across snapshots. Progress orders and shrink or release their reservations
using confirmed fills. Keep snapshots and private events separate.
Conflicts roll back all settlement work in the revision and persist the
supplied snapshot as protected. Identical replays retain the original report
digest and cannot apply twice. A missing order leaves its outcome unresolved.

Manifest: order-report settlement module, reconciliation store, existing
native recovery query, focused projector/ledger integration tests, and build
report. The transport supplies normalized reports. Test with migrated
temporary SQLite databases. The authenticated live venue adapter and live
Testnet evidence are separate acceptance gates.

Execute o **SDD Build by RDD**.
