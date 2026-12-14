# DEFINE: DSH Autonomous Mainnet Agent

## Problem

The Bundle has a protected Mainnet owner but its DSH scheduler cannot run a
continuous live strategy loop. The product goal requires one-time activation
followed by bounded unattended operation with durable recovery and audit.

## MUST requirements

1. Add a `live` scheduler environment with explicit opt-in configuration.
2. Keep the default Bundle and every non-live Profile protected and inactive.
3. Give the background Agent only market, research and proposal tools. It must
   not receive credentials or a raw order tool.
4. Deliver proposals to the Mainnet owner through an authenticated,
   idempotent, durable request boundary.
5. Require the owner to re-check account identity, current reconciliation,
   instrument precision, available margin, policy limits, exposure, freshness,
   private-stream health and strategy approval before dispatch.
6. Route every accepted order through Nautilus and the existing Mainnet ledger.
7. Reconcile accepted, filled, partially filled, cancelled and uncertain
   requests by request ID. Never resubmit an uncertain request with a new ID.
8. Stop new entries on stale data, lease loss, generation change, policy expiry,
   reconnect failure, risk breach, database error or ambiguous order state.
9. Support graceful shutdown, restart recovery, emergency stop and strategy
   rollback without deleting credentials, settings, history or audit data.
10. Expose live loop state, CPU, memory, reconnects, order latency, risk vetoes,
    reconciliation age, durable proposal queue depth, latest proposal age and
    strategy version in the DSH status surface.
11. Provide unit, process, isolated native-owner, Bundle and security evidence.
12. Keep the first real Mainnet order as a user-operated acceptance step and
    record the resulting venue evidence without publishing credentials.
13. Permit unattended same-direction exposure reductions and flattening only
    through the existing independent risk, Nautilus, ledger and signed-position
    checks. A single proposal must never reverse an open position.
14. Accept a proposal whose plan revision is older than the latest private-stream
    observation when the grant and account generation are still valid. The owner
    must atomically bind the request to the latest complete revision, re-read the
    latest complete snapshot before dispatch, and retain proposal, bound and
    dispatch revisions in the durable audit and request receipt.
15. Recognize the operator-approved Bybit Unified account combination of
    `ContractTrade` with `Order` and `Position`, and `Derivatives` with
    `DerivativesTrade`, when those are the only active scopes. Require the
    signed key, verified subaccount, independent authorization and reviewed
    USDT perpetual scope at the existing checkpoints.
16. Allow an operator to select an existing local HTTP CONNECT proxy for
    Mainnet signed reads, private reconciliation and Nautilus. The route must
    preserve TLS verification, pinned Bybit endpoints and independent authority.
17. Deliver all six workspace wheels together. The engine shall declare the
    minimum execution distribution that includes its Mainnet network support.
    Installation from the verified download shall work without the checkout.

## Out of scope

- Testnet performance acceptance.
- Unbounded autonomous leverage or transfer/withdrawal permissions.
- Any strategy performance guarantee.

## Acceptance tests

- `live` scheduler is disabled by default and rejected without a live owner.
- The Agent allow-list excludes credentials, activation, cancellation and raw
  order submission tools.
- A proposal with stale generation, wrong UID, unknown strategy version,
  changed reservation, stale market data or expired grant is refused.
- The same request ID is idempotent across retries and restarts.
- A failed dispatch leaves the owner protected and queryable.
- Lease loss and WebSocket loss retire the native runtime and resume protected.
- Restart recovery replays the durable request and reconciles the venue state.
- A Host crash after persisting the request ID and before sending it can recover
  once the owner has durably closed the missing ID. A late POST for that ID
  conflicts and creates no command. If intake already won, recovery waits for
  the original receipt to settle.
- A lower same-direction target and a flat target produce quantity-capped
  reduce-only IOC orders no larger than the fresh signed position.
- A stale position, changed generation, opposite-side target, or
  position race produces no order handoff.
- A proposal using a stale-but-not-future plan revision is accepted only after
  the owner binds the latest complete revision under the account write fence.
- An idempotent retry compares the original proposal revision and intent, then
  returns the original receipt even when the account has reconciled again.
- The receipt exposes proposal, bound and dispatch-evaluation revisions, while
  any final revision or transport change prevents Nautilus handoff.
- Mainnet owner process and DSH Host shut down cleanly.
- The Mainnet status card reads a capability-authenticated proposal queue count,
  last timestamped proposal age and strategy version, and durable session risk
  veto count. The old status endpoint shape remains available, and an owner
  started before the timing migration does not receive an invented proposal age.
- Existing Bundle install, upgrade, rollback and uninstall preserve state.
- When a signed Mainnet Unified subaccount key reports the exact approved
  combination, the owner shall continue its eligibility and private-stream
  checks. If the combination includes any other active permission or evidence
  fails identity checks, then the owner shall deny the key.
- A real Mainnet order is tested only after the user completes local takeover.
- A configured local proxy routes Mainnet HTTPS and WebSocket connections
  consistently. Invalid addresses are refused before signing or network access.
- Given a clean Python 3.12 environment and a verified artifact set, the
  installed launcher shall load link, preflight and protected startup help
  without a Profile, account or live connection. If any required module is
  absent, the CI download shall be withheld. Existing Bundle 1.8.3 shall
  continue to work with the new native pair.

## Verify Gate

`pnpm run verify && UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short && git diff --check`

The gate is incomplete until the live-specific process tests and the
read-only Mainnet owner preflight have executed successfully.

## LLM Prompts

`LLM Prompts: true`

The scheduled live agent is a loop. Its prompt contract and independent
verification sequence are recorded in
`apps/dsh-plugin/src/prompts/bybit-quant/background-mainnet/LOOP_SPEC.md`.
The runtime prompt is versioned at
`apps/dsh-plugin/src/prompts/bybit-quant/background-mainnet-v1.ts`.
