# BRAINSTORM: DSH Autonomous Mainnet Agent

## Intent

Extend the existing Bybit DSH Bundle from protected Mainnet observation and
operator-triggered orders to a bounded, unattended Mainnet agent. After the
operator completes one setup and activation flow, DSH may run research,
strategy selection, risk checks, order dispatch, reconciliation and recovery
without per-order conversation approval.

## Current evidence and drift

- Existing Mainnet owner, Nautilus execution, risk admission, private stream,
  durable command ledger, emergency stop and conditional exits are present.
- Existing DSH background scheduling is limited to internal paper and Testnet.
- Mainnet activation currently creates a time-limited entry grant through a
  one-time approval tool.
- The original Define artifact explicitly kept Mainnet disabled. The user's
  latest instruction changes that product requirement and is authoritative for
  this feature.
- The previously pasted API credentials are compromised and are excluded from
  all implementation and verification.

## Chosen direction

Reuse the existing DSH scheduler and Mainnet owner. Add a separate live
automation contract that carries a reviewed strategy scope and an expiring
operator policy to the native owner. The model can propose decisions, while
the owner remains authoritative for identity, freshness, instrument rules,
position transitions, risk, idempotency and venue reconciliation.

## Non-goals

- No unrestricted model access to credentials or raw order transport.
- No direct TypeScript order path that bypasses the native owner.
- No claim of profitable trading from backtests.
- No automated use of the exposed credentials.

## Open acceptance boundary

The repository can prove the live path with fixtures and read-only Mainnet
checks before a real order. The first real order, fill, reduce-only close and
post-fill recovery remain a user-operated acceptance step because they change
financial state.
