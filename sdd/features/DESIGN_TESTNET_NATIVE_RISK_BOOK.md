# Signed Testnet risk book and atomic reservation admission

Date 2026-11-23. The current native admission checks the reconciliation
revision. Two approvals against that revision can still omit each other's
reservation. Capture the current reconciliation, pending reservations and
last approval under the existing account write fence. Pass that immutable
view into the engine's evidence source. Recompute its version under the same
fence when writing an approval. Reject a changed risk book before persisting
the command. A veto can be journaled without creating a reservation.

Derive equity and available margin from the explicit signed USDT risk-capital
fields. Enrich signed position reports with venue mark, leverage, liquidation
price and the actual read timestamp. For a nonempty position book, unavailable
or inconsistent risk fields block admission while the underlying report stays
available for operator reconciliation. Value long and short positions gross.
An open exchange order must match a durable reservation by original client ID,
symbol, side and outstanding quantity. Every local reservation must be present
in the evaluator context at no less than its durable value, charged at the
engine's existing 1x margin assumption. An approved active command without a
reservation invalidates the risk book. The cooldown floor includes previous
approval time, persisted private activity and timestamps from the current
venue reports. Preserve original IDs for retried or uncertain orders.

The evidence source still supplies proposed and pending-order liquidation
estimates, loss history, correlation and intent-specific market facts. The
signed account view supplies private capital and exposures. Merely receiving
empty positions or a connected socket does not grant activation.

The manifest covers signed report normalization, a quant-data risk book,
native ledger and engine admission, regression tests and the verification
receipt. Existing reconciliation payloads remain readable. Race one pair of
independent SQLite writers against the same risk view, then resnapshot and
prove that approval is recalculated with the first reservation included.
[Bybit position schema](https://bybit-exchange.github.io/docs/v5/position)
and [open-order schema](https://bybit-exchange.github.io/docs/v5/order/open-order).
