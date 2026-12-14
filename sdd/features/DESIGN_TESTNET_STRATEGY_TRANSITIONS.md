# Testnet strategy reductions and reversals

2026-11-23. The current strategy owner can materialize an opening or an
increase. DEFINE AT-014, AT-015, AT-020 and AT-022 also require safe
position transitions, independent risk, durability and emergency control.
The operator exit path already authorizes IOC reduce-only commands against
a single signed one-way position and the matching Nautilus position.

## Decisions

- Extend the private strategy grant with `position_actions`. Existing
  grants default to `increase_only`. `rebalance` authorizes a single
  position-bound reduction or increase. `reverse` authorizes both, including
  one full close and one separately checked entry for the same request.
  Reserve two per-order notional ceilings per attempt for `reverse` within
  the existing aggregate 24 USDT grant budget.
- Prefer eligible reductions to increases. Build reduce-only orders from
  the signed position, requested exposure, current instrument, depth and
  exit limits. Automation obeys the entry revision even for reductions.
  Keep the separately authorized emergency/manual exit path.
- Persist the reversal target and a distinct deterministic opening key
  before submitting the close. The owner waits for a fully filled close
  and matching signed and native flat positions. A partial or unconfirmed
  close cannot advance. Wait out the entry cooldown using the same private
  trade evidence as independent admission. Recompute on fresh evidence and
  preserve the original target direction and cap. Recheck signed and native
  flatness under the entry lock just before the independent risk handoff.
- Persist the recomputed plan before the second handoff. Expose the
  original close receipt and a separate reverse-entry receipt. Expiry,
  freeze, a changed generation or a changed signal prevents the second leg.
  Restart recovers both identities for observation without replaying a leg.
- Add an Alembic-managed reversal record. Preserve old strategy requests
  and receipt shape. Verify only disposable SQLite with the current backup
  and recovery mechanism. Exercise actual sandbox fills, partial or
  unconfirmed state, freeze and receipt recovery.

## Runtime prompt

Revise `background-testnet-v1.ts` for the configured DSH model. Inputs are
the current cycle ID, grant status and engine plan. The Host scheduler
consumes one request or abstention. Allow a requested reduction or reversal
only when the owner advertises the corresponding grant scope. A reversal
receipt must distinguish the two commands. Controlled-Agent process checks
cover the existing entry route. Transition process checks drive the real
owner and sandbox; production model evaluation remains a separate gate.
