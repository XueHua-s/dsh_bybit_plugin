# Testnet reconciliation worker

The worker reconciles a single trusted Bybit Testnet USDT-linear account in
an independent process. It has no HTTP listener. Its lifecycle is independent
of Harness and dashboard requests. The worker starts with account protection
and keeps the account protected during observation.

## Launch

Prepare the Testnet ledger and migrate it during the maintenance window.
The example below uses a dedicated SQLite file. [SQLite and PostgreSQL maintenance](../../sdd/reports/ADR_MIGRATION_BACKUP.md)

### Local operator launcher

Run `configure` in a private terminal with the independently checked Testnet UID. Both credential prompts hide the entered values. The launcher stores the scoped record under `~/.local/state/bybit-quant/bybit-owners/testnet/` with mode `0600`. Use a new `--credentials-file` with the same profile reference for a replacement key pair. You can set `--credentials-file` to the same explicit path outside the checkout on all three commands.

```sh
uv run --project python --locked quant-engine-bybit-owner configure \
  --environment testnet --profile-ref testnet-read-profile --expected-uid "$TESTNET_UID"

uv run --project python --locked quant-engine-bybit-owner preflight \
  --environment testnet --profile-ref testnet-read-profile --symbol BTCUSDT

uv run --project python --locked quant-engine-bybit-owner start \
  --environment testnet --profile-ref testnet-read-profile \
  --database "$TESTNET_DB" --session testnet-session --account-ref testnet-account \
  --status-capability-socket "$TESTNET_OBSERVATION_SOCKET"
```

Preflight returns the signed evidence status, reasons for denial and whether it observed positive funds. The native owner controls order admission. The `start` command replaces itself with the native owner so a service manager can supervise the same PID. Pass an operator-reviewed private order, cancellation or exit frame with `--approved-order-file`, `--approved-cancel-file` or `--approved-exit-file` and its `--native-symbol`. Use a regular file readable only by the launching user. The native owner verifies the frame, applies risk controls, and reconciles the original request. Use the protected observation command for automatic replacement so the successor reconciles the same ledger under its original request IDs.

### Direct file descriptor integration

Choose the session ID, opaque account reference, profile reference, and
expected Bybit Testnet UID from trusted operator configuration. Give the
process a private inherited pipe with a single UTF-8 JSON object containing
the two fields `api_key` and `api_secret`. Finish writing and close the pipe
within five seconds. Use the credential manager or trusted launcher to
write this message directly into the pipe.

```sh
uv run --project python --locked quant-engine-testnet \
  --database /secure/testnet.sqlite \
  --session testnet-session \
  --account-ref testnet-account \
  --profile-ref testnet-read-profile \
  --expected-uid "$TESTNET_UID" \
  --credentials-fd "$TESTNET_CREDENTIALS_FD"
```

Optional `--expected-parent-uid` binds a subaccount to its expected parent.
The inherited descriptor must be at least 3. The process acquires an
exclusive operating-system lock alongside the canonical database path.
Keep the database and lock in an operator-controlled directory and leave
the lock file in place between runs. Backups and upgrades use the ordinary
database maintenance workflow with the service stopped.

### PostgreSQL storage

Configure a direct or session-pooled libpq service named `bybit-quant-testnet`
for the operator ledger at Alembic revision `0025_testnet_account_scope` or
later. Select it with `--postgres-service bybit-quant-testnet` in place of
the SQLite database argument for both the owner and the control CLI. The
other launch arguments and private Bybit descriptor stay the same. Install
the optional driver using `uv sync --project python --locked --extra postgres`
and include `--extra postgres` in the two `uv run` commands. [libpq service file](https://www.postgresql.org/docs/17/libpq-pgservice.html)

Two service names pointing to the same database share the lifecycle and
entry-control locks. The Testnet UID stays bound to its existing session.
If the owner connection is lost, the worker exits protected. The replacement
worker reconciles the original order identities. An order claimed before
the interruption retains its original client ID and can require reconciliation.
Run the documented backup and recovery procedure before changing the service
target. [Logical backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

For strategy approvals, use the same `--postgres-service` on
`quant-engine-research record`, `evaluation`, `status`, `approve`, and
`rollback`. Approval and rollback share the Testnet owner's database lock,
so stop the owner during those changes. A new launcher grant remains
required for native strategy execution. [Strategy approval procedure](strategy-research-approval.md)

## Connect the native node

Append `--native-symbol BTCUSDT` to launch the NautilusTrader node inside
this worker. Repeat the option for additional Testnet USDT-linear symbols.
The same process verifies the credential's UID through signed Testnet REST
before passing the credential to Nautilus. Public market, private account
and trade WebSocket connections must all become active. The scoped strategy
subscribes to quotes, marks and funding rates. With only `--native-symbol`,
the process reports connectivity and keeps the account protected.

## Authorize one Testnet order

A trusted launcher can append `--approved-order-fd "$TESTNET_ORDER_FD"` to the
native-node command. Use a separate inherited pipe and a single UTF-8 JSON
object, at most 4 KiB. Close its writer within five seconds. The object must
contain exactly these fields.

| Field | Required value |
| --- | --- |
| `environment` | `testnet` |
| `session_id`, `account_ref`, `profile_ref` | Exact values selected on the command line |
| `request_id` | Stable opaque identifier for this immutable order |
| `symbol` | One of the configured `--native-symbol` values |
| `side` | `buy` or `sell` |
| `quantity`, `limit_price` | Positive decimal strings in base units and USDT per unit |
| `expires_at_ms` | UTC Unix milliseconds, at most five minutes ahead at launch |
| `entry_revision` | Current entry-control revision from `quant-engine-testnet-control status`. The default is zero before the first control change |
| `risk_policy` | Complete trusted operator policy with the fields below |

Policy fields `max_concurrent_positions`, `cooldown_ms` and `snapshot_ttl_ms`
are JSON integers. The following fields are positive decimal strings.

- `max_order_notional`, `max_position_notional`, `max_account_exposure`, `max_leverage`
- `max_daily_loss_fraction`, `max_drawdown_fraction`, `max_slippage_fraction`, `max_spread_fraction`
- `max_liquidity_participation`, `max_abs_funding_rate`, `min_liquidation_distance`
- `max_concentration_fraction`, `correlation_threshold`, `max_correlated_exposure_fraction`, `fee_buffer_fraction`

The worker checks signed account identity, key permissions, funds and instrument
rules. It requires a healthy private stream, current reconciled equity history
and native quote, mark and funding evidence. The supported account mode is
Unified Trading Account 2.0 with USDT linear perpetuals in cross margin and
one-way position mode. The order is immediate-or-cancel (IOC). Filled portions
create Testnet positions and require separate management. The worker protects
new admission as soon as the single order window closes and keeps reconciling.

`operator_order.outcome` reports the local result of the authorization.
`handed_off` confirms the local Nautilus handoff. The current durable
`command_state` and `cumulative_filled` are projected from reconciled evidence.
If the process stops during dispatch, use the same database and request ID to
recover and observe the original order. An existing request ID never submits
again. A changed payload with the same ID is refused.

The submit path has been exercised against the Nautilus sandbox and offline
signed read fixtures. Authenticated Testnet venue fills remain unverified.
[Bybit order types and time-in-force](https://bybit-exchange.github.io/docs/v5/order/create-order)

## Cancel an open order

For a separate worker launch, append
`--approved-cancel-fd "$TESTNET_CANCEL_FD"` alongside `--native-symbol`.
Give it the original database, session and account. The approval pipe uses
the same size and time bounds as the order pipe. The JSON object has exactly
`environment`, `session_id`, `account_ref`, `profile_ref`, `expires_at_ms`,
`request_id` and `command_id`. Use a fresh cancel request ID and the original
ledger command ID from worker status. The engine obtains the venue order ID
from signed reconciliation and matches it to the order in the native cache.

The engine journals the freeze and cancel claim before asking Nautilus to
cancel. New exposure stays frozen while the claimed order is unresolved.
`operator_cancel.outcome` describes the local handoff, and `command_state`
and `cumulative_filled` reflect signed order and fill reports. The same
request ID observes the original claim after restart. A separately authorized
new request can attempt cancellation again if current evidence confirms that
the exact order is still open. Filled quantities remain recorded even if the
remainder is canceled. Position reduction and closing require separate
authorization paths.

The cancellation path is verified with a Nautilus sandbox order and offline
signed reports. Authenticated Testnet cancellation remains pending.
[Bybit cancellation semantics](https://bybit-exchange.github.io/docs/v5/order/cancel-order)

## Reduce, close, or place a conditional exit

Add `--approved-exit-fd "$TESTNET_EXIT_FD"` alongside `--native-symbol` on a
separate worker launch. The approval pipe uses the same framing, scope and
expiry as a submission approval. Its fields are listed below.

| Field | Required value |
| --- | --- |
| `environment`, `session_id`, `account_ref`, `profile_ref`, `request_id`, `expires_at_ms` | The same explicit scope as an order approval |
| `action` | `reduce_only`, `close_position`, `stop_loss`, or `take_profit` |
| `symbol` | One configured Testnet USDT linear perpetual |
| `position_side`, `position_quantity` | `long` or `short`, and the exact expected positive base quantity as a decimal string |
| `quantity` | Positive decimal string. For `reduce_only`, it must be strictly less than `position_quantity`. For `stop_loss` or `take_profit`, it may equal the authorized position size. Omit for `close_position` |
| `limit_price` | Positive decimal string in USDT per base unit |
| `trigger_price` | Positive decimal string required for `stop_loss` and `take_profit`. The reference is the venue's last traded price |
| `max_notional`, `max_slippage_fraction`, `max_spread_fraction`, `max_liquidity_participation` | Required operator limits as positive decimal strings |

The worker derives the order direction from the position and compares
the exact size and side against both signed one-way position evidence and
the Nautilus cache. It requires fresh wallet, fee, instrument and market
evidence and refuses competing open or reserved orders on the instrument.
The account stays protected. New exposure remains fenced while a
journaled exit is unresolved. An approved exit interrupted before any
dispatch claim expires during generation recovery.

`operator_exit.command_state` and `cumulative_filled` describe the original
order. Immediate exits use reduce-only IOC limits. Conditional exits use a
reduce-only GTC stop limit or limit-if-touched order. After a partial fill,
reconcile the remaining position before authorizing another
order. A close request with an identical ID observes its previous result
after restart. A different position size requires a new authorization.
[Bybit order and reduce-only semantics](https://bybit-exchange.github.io/docs/v5/order/create-order)

A conditional approval authorizes one submission. After venue acceptance,
the order can remain active past the approval's expiry. A price gap may
trigger the order without a fill. Read the reconciled order and use a
separate cancellation frame for its original command ID. The owner verifies
the trigger against its fresh native last trade and the quote. The
slippage ceiling measures the adverse difference between the trigger and
limit price. The quote-depth and fee checks apply at placement.

The path has been verified with a Nautilus sandbox position and offline
signed reports. Authenticated Testnet venue acceptance remains open.

## Freeze or stop new exposure

`quant-engine-testnet-control` operates on an existing local Testnet account
session. Use the same canonical database path, session and opaque account
reference as the worker. The operator's OS access to that database controls
access to these commands. Keep the directory and both lock files under
operator control.

```sh
uv run --project python --locked quant-engine-testnet-control status \
  --database /secure/testnet.sqlite --session testnet-session --account-ref testnet-account
uv run --project python --locked quant-engine-testnet-control freeze \
  --database /secure/testnet.sqlite --session testnet-session --account-ref testnet-account \
  --request-id freeze-incident-1
uv run --project python --locked quant-engine-testnet-control stop \
  --database /secure/testnet.sqlite --session testnet-session --account-ref testnet-account \
  --request-id stop-incident-1
```

`freeze` prevents new opening handoffs for this account. `stop` also directs
the native worker to reconcile and cancel existing open managed orders in
its instrument scope. The worker stays running to settle outstanding
reports. When the worker is down, the instruction stays pending and is
recovered after it starts with native connectivity. Each verified order is
claimed once for a stop revision. The worker leaves fills and positions in
place. Independently authorized cancellations and reduce-only exits remain
available during the freeze.

The worker reports `entry_control.mode`, `revision`, `managed_pending`,
`outside_native_scope` and `other_open_orders`. A zero managed count only
describes the pre-stop orders tracked in the ledger. Orders handed to
Nautilus before the stop may still reach the venue. Watch their signed
reconciliation, and handle other open orders separately. The latest local
cancel result reports handoff or a fixed refusal reason. Venue settlement
is reflected in the pending count and the original order record.
Automatic cancellation waits for a complete signed revision and an exact
native-cache match. Entry protection stays active while either is missing.

Resume requires a separate `resume` command with a new request ID and
`--expected-revision` set to the current freeze or stop revision from
`status`. Outstanding pre-stop orders must first settle. Resume changes
eligibility for future entries and leaves ordinary reconciliation and risk
checks in force. Issue fresh entry authorizations with the new revision.
A frame issued for an earlier revision cannot open an order.

## Observe and shut down

### DSH observation

To publish the optional loopback listener, start the worker with
`--status-capability-socket /private/tmp/bqtn-UID/status.sock` and, if
needed, `--status-port 8767`. Use a canonical absolute Unix socket path in
a dedicated directory owned by the operator with permissions `0700`.
The listener binds only to `127.0.0.1`. The broker provides a
process-private observation capability for the exact Testnet session and
HTTP origin. Configure the supported DSH plugin settings
`testnetObservationSocket`, `testnetSessionId` and `testnetStatusBaseUrl`
with matching values. The settings carry no credential. [Socket recovery rules](engine-service.md#http-observation-and-lifecycle)

DSH exposes `quant_get_testnet_observation` for status. Supply the
original `request_id` to read its durable Testnet command receipt.
The dashboard's **Check engine** action shows Testnet entry control,
reconciliation freshness and the pending managed-order count. It shows
`native_acceptance_latency_ms` after this node observes an order accepted
through Nautilus. This measures local submission through the matching
acceptance callback using a monotonic clock. A new or recovered node
reports `null` until it measures an acceptance. This listener also serves
advisory strategy plans when configured.

With the bridge configured, the Testnet background research scheduler
checks the worker's scheduling state and entry revision before starting
a cycle and before writing a simulated decision. A frozen, unavailable,
stale or changed revision blocks that work. Normal timer cadence resumes
once the worker reports an eligible new revision. Internal paper keeps
its own service and authorization.

### DSH protective control

A trusted launcher can add `--entry-control-socket /private/tmp/bqtn-UID/entry.sock` and set `testnetControlSocket` in the matching Testnet Profile. Use a separate socket from both observation and strategy proposals. The tools remain unavailable for Testnet until this capability is configured, and DSH asks for a one-time approval on each call.

Call `quant_stop_trading` with `environment: testnet` to freeze new entries. Call `quant_emergency_stop` with the same environment to freeze entries and trigger cancellation of original tracked orders through the owner. The receipt records the applied revision. Verify the latest entry mode and pending count with `quant_get_testnet_observation`. Use the same observation after an uncertain delivery. Positions and unmanaged orders may remain. The local CLI retains resume authority.

### Testnet strategy plans

A trusted launcher can pass a reviewed roster in a separate inherited pipe
with `--strategy-policy-fd "$TESTNET_STRATEGY_FD"` alongside the observation
socket and `--native-symbol`. The JSON frame uses `environment: testnet`,
`session_id`, `profile_ref`, and `account_ref` matching the launcher, and
`format_version: 1`. Restart the owner to load a different roster.

| Frame field | Value |
| --- | --- |
| `max_gross_exposure`, `max_single_exposure` | Positive fractions of reconciled USDT equity, at most 1. The single-symbol cap is at most the gross cap. |
| `minimum_confidence`, `max_turnover` | Fractions between 0 and 1. |
| `strategies` | Up to 32 reviewed symbol/version entries. Each symbol must be connected by the same native owner. |
| Entry identity | `symbol`, built-in `strategy_id`, exact `version`, and the operator's opaque `approval_ref`. Review must cover the built-in default configuration, USDT-linear market, and one-hour interval. |
| Entry provenance | `evaluation_sha256` is the reviewed evaluation artifact's SHA-256. `defaults_sha256` pins the reviewed parameter JSON serialized with sorted keys and no whitespace. `evaluated_at_ms` is the UTC review time in epoch milliseconds. |
| Entry metrics | `oos_score`, `confidence`, `expected_cost_bps`, `out_of_sample_samples` (at least 30), and one or more `regimes` from `trend_up`, `trend_down`, `range`, `volatile`. |

For an advisory plan the launcher attests to the referenced evaluation. For
automatic execution use the `roster_entry` returned by the local research
approval command. The owner checks each roster entry in the granted symbols
against its current stored evaluation and review. The selector abstains when
evaluation is stale, required market features are unavailable, or the reviewed
strategy does not apply to the observed regime. [Strategy evidence and Testnet approval](strategy-research-approval.md)

Read `strategy_symbols` with `quant_get_testnet_observation`, then call
`quant_get_testnet_strategy_plan` with one to four selected symbols. The
engine checks the closed-hour window, live native funding, current signed
USDT portfolio and the entry-control revision before returning fractional
targets. Existing positions outside the request are held in the plan.
Frozen entries, unresolved orders and missing or stale evidence prevent
planning. The output is advisory. Strategy execution and manual authorizations
are provisioned through separate trusted launcher pipes. [Bybit Kline API](https://bybit-exchange.github.io/docs/v5/market/kline)

### Optional background Testnet entries

Stop the database owner, identify the intended Testnet SQLite path, and
run `pnpm db:upgrade <database>` before arming the native request path.
Keep the verified backup and check the reported Alembic revision
`0010_strategy_approvals` for automated strategy execution. It includes the
earlier strategy request and reversal migrations. Observation and independent
manual orders can still run against revision `0007`. Revisions with retained
strategy history refuse downgrades that would delete it. Use the documented
verified-copy recovery process.

Start the same roster and observation setup, with an additional distinct
inherited `--strategy-execution-fd` and `--strategy-proposal-socket` in a
private operator directory. The execution frame uses the same `environment`,
`session_id`, `profile_ref` and `account_ref` binding as the roster. It also
requires `grant_id`, allowed `symbols`, current `entry_revision`, `expires_at_ms`
within five minutes, `max_attempts` between one and four, and `risk_policy`
in the existing single-order format. Each new request consumes one attempt,
regardless of outcome. A fresh grant requires a new explicit launcher decision.

| `position_actions` | Allowed requests | 24 USDT grant ceiling |
| --- | --- | --- |
| `increase_only` (default) | One increase per request | `max_attempts * max_order_notional` |
| `rebalance` | One increase or one reduce-only order per request | `max_attempts * max_order_notional` |
| `reverse` | Rebalancing plus a full reduce-only close and a separate opposite entry when eligible | `2 * max_attempts * max_order_notional` |

Set the matching `testnetProposalSocket` alongside the existing observation
configuration and enable `aiBackgroundLoopEnabled` with `env` and
`aiBackgroundEnvironment` both set to `testnet`. An armed Agent selects
one to four approved symbols or abstains. It can enqueue one original
request in each cycle. The owner recomputes and records the plan and passes
each eligible IOC order through independent risk and Nautilus. A reversal
requires the complete closing quantity to fit within the order's limits.
The owner waits for the closing order to fill, for signed and native positions
to show flat, and for the configured policy cooldown. It then recomputes the
target. An adverse change in the signal or a new entry-control revision can
end the request before a new order is sent. The separate manual workflow
continues to support independently authorized exits.

`quant_get_testnet_strategy_receipt` uses the original request ID. A queued
or handed-off request may still be awaiting an exchange event. The receipt
reports the actual durable native state when available. `awaiting_close`
means the owner is waiting for the conditions for a reverse entry. For a
reversal, the top-level command fields describe the close and `reverse_entry`
describes the opposite entry. A restart can read both original identities
through the observation socket. Older-generation requests and
pre-freeze authorizations cannot resume dispatch. A frozen entry requires
a fresh grant for the new entry revision after the operator resumes it.

### Owner recovery and shutdown

The worker emits JSON state to stdout. It reports the protected flag, socket
health and fixed reason code, queued private events, reconnect count, account
generation and the latest reconciliation revision. A complete revision means
the signed read and private event join succeeded. Output contains redacted
status and, when the launcher supplied an order, its opaque ledger identifiers.

`equity_history_ready` reports whether the current reconciliation has a
recorded loss checkpoint. The supported Unified wallet has one USDT coin
balance and verified cash plus unrealized PnL. The series starts at the first
such wallet observation. The worker verifies the signed transaction log
against cash balances and rechecks the prior covered interval on each update.
A revision can complete for order reconciliation while loss coverage is
unavailable. The risk gate requires loss coverage for the order's own revision.

With native connectivity enabled, each status sample adds the node connection
state, restart count, fixed error reason when applicable, market and execution queue depths,
interval process CPU usage as a percentage of one core, peak RSS in bytes,
reconciliation duration and the latest native acceptance latency. The
acceptance latency starts at `null`, pending a qualifying order event. Native
library output is suppressed to keep raw diagnostics off the status streams.

On private connection loss the reader advances the generation and reconnects
with backoff. The worker resumes reconciliation once the new private
subscription is healthy.

For native transport loss, node exit, startup timeout or a native background
failure, the worker protects the account and retires the failed node before
trying a replacement. The database lock stays held. The default is two
restarts per worker launch, with one and two seconds of backoff. Set
`--native-restart-limit` to an integer from 0 through 3. At 0 the worker
exits on the first native fault. The worker also exits on budget exhaustion,
identity failures or incomplete teardown. Use a service supervisor with a
fresh credential pipe for replacement after process exit.

Each replacement verifies the Testnet identity and starts a new reconciliation
generation. It exposes a new observation capability, restores access to
durable receipts and drops one-launch operator actions and strategy grants.
Either path to new entry requires a fresh launch with explicit approval.
Durable emergency controls continue to govern existing orders. The status
stream emits `native_recovering` after protected teardown. The status API
and current DSH Bundle report `native_restart_count`. Update the Bundle to
read that field when updating the owner. Use SIGINT or SIGTERM for a graceful
stop during execution or backoff. The terminal status confirms account
protection after the listener, private stream and native node close.

The implementation uses the official
[Bybit private connection protocol](https://bybit-exchange.github.io/docs/v5/ws/connect)
and the [order history API](https://bybit-exchange.github.io/docs/v5/order/order-list).
