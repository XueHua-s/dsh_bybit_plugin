# Testnet strategy and target planning

2026-11-23. DEFINE AT-011, AT-012, AT-013, AT-017, AT-019 and AT-020 require
trusted market evidence, validated strategy selection and bounded portfolio
targets. The Testnet owner now serves reconciliation status. Its Host sends
bars into the general research API, whose family results are intentionally
research-only. Only the synthetic service has an approved strategy catalog.

## Decisions

- Let the Testnet owner accept a bounded strategy roster from a separate
  inherited launcher pipe, scoped to Testnet, session, profile and account.
  The operator attests that the exact built-in version and default parameters
  passed independent OOS and paper review. A SHA-256 evaluation reference
  identifies the reviewed artifact, and a second digest pins the default
  parameters against drift. Store the roster for this owner lifetime.
- Read exact contiguous closed hourly Testnet OHLCV from the official public
  Kline route without signing. Validate bounds, scope, timestamps and decimals
  and derive a canonical candle digest. Use the precise current native funding
  value for each selected market. Acquire from the owner's configured scope.
- The Host offers up to four candidate symbols. The Python selector verifies
  approved strategy metadata, age, sample count, market and regime. The
  existing planner allocates targets from one fresh signed account projection
  and launcher-owned ceilings. Preserve omitted positions. Pending/unmatched
  orders, missing pricing or capital, and stale or frozen account state deny
  the plan. Check the generation and entry revision after candle I/O.
- Bind the returned in-memory advisory plan to a scope, entry revision,
  reconciliation revision, per-symbol candle digest and evaluation
  reference. Preserve the split between reductions and fresh-risk rechecks on
  reversals. The observational plan carries no native order authority.
- Use the existing authenticated Testnet read listener and generated SDK.
  Expose a dedicated Host read tool. Accept typed identifiers from the Agent.
  Neither browser nor Agent supplies data, model binaries, risk settings,
  account facts or claimed approvals. Keep the existing entry latch and
  explicit order authorization boundary.

Implementation manifest covers `bybit_klines.py` and the fixed public GET
path, Testnet strategy policy and planner, owner/bootstrap/status wiring,
generated observation SDK, one DSH Host tool, regressions and operator docs.
No schema migration is required for the read contract. Durable proposal
acceptance, selection cooldown history, evaluation artifact production and
independent risk dispatch are subsequent gates.

Verify a native sandbox with a trusted fixture policy and raw Kline responses,
scope and authorization checks, freeze/restart protection, and built Host
lookup. A public Testnet GET can independently check response compatibility.
Sources include the [official Bybit Kline contract](https://bybit-exchange.github.io/docs/v5/market/kline).
