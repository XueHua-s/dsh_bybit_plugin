# Testnet reconciliation worker

Local credential storage and explicit legacy-record protection: [encrypted storage and recovery](credential-storage.md).

The worker reconciles a single trusted Bybit Testnet USDT-linear account in
an independent process. It has no HTTP listener. Its lifecycle is independent
of Harness and dashboard requests. The worker starts with account protection
and keeps the account protected during observation.

## Launch

Stop the owner, verify a recovery backup of the intended Testnet ledger and migrate it through `0031_native_protection_history` or later before starting engine 0.2.1.
The example below uses a dedicated SQLite file. [SQLite and PostgreSQL maintenance](../../sdd/reports/ADR_MIGRATION_BACKUP.md)

### Local operator launcher

#### Link a DSH-managed Bybit account

Connect an existing Bybit AI sub-account through OAuth in the plugin's Testnet
**Settings**. DSH can perform signed reads and check API permissions as soon as
OAuth completes. To reuse the grant in an engine that runs independently of DSH,
open **Link an independent Testnet engine (optional)**. Set `TESTNET_UID` to
the displayed Bybit sub-account UID and run the launcher on the same machine
as DSH. `--profile-ref` is a label you assign to the local binding.

```sh
uv run --project python --locked quant-engine-bybit-owner link-dsh \
  --profile-ref testnet-oauth --expected-uid "$TESTNET_UID"
```

Enter the terminal's one-time code into the Settings form and select
**Confirm link**. When the terminal confirms the link, the owner-only record
is ready for signed preflight. Use the same profile reference with `start`.
The separate trade approval still applies. To bind a replacement credential,
link it under a new profile reference and preflight it before switching.

```sh
uv run --project python --locked quant-engine-bybit-owner preflight \
  --environment testnet --profile-ref testnet-oauth --symbol BTCUSDT
```

#### Use OAuth from the command line

For a Bybit AI sub-account linked through the command-line OAuth flow, use the
protected credentials file written by `oauth -- select` and use the selected sub-account
ID as `--expected-uid`. Set `TESTNET_OAUTH_CREDENTIALS` to that file's path
and `TESTNET_UID` to the selected account ID. The launcher checks the file's
ownership, permissions and Testnet marker, then checks the UID through signed
Bybit REST. It reads the file in place and passes the credential pair to the
native process through its private pipe. [Bybit OAuth account selection](https://www.bybit.com/en/learn/ai-subaccount/agent-connect)

```sh
uv run --project python --locked quant-engine-bybit-owner preflight \
  --environment testnet --profile-ref testnet-oauth --symbol BTCUSDT \
  --oauth-credentials-file "$TESTNET_OAUTH_CREDENTIALS" --expected-uid "$TESTNET_UID"
```

Use the same OAuth options and profile reference with `start` when launching
the native process. The signed permissions, funds and instrument checks and
the separate approval for an order still apply.

#### Check the OAuth key and funds

Opening **Settings** in the Testnet Profile or completing OAuth checks the
currently connected account. The connection area shows available test funds and
any permission issue. Expand **API permission details** to see contract order
permission, other reported scopes and optional IP binding. An unavailable balance
means Bybit did not supply a usable account-wide amount for this check. This can
occur in isolated margin mode. [API key information](https://bybit-exchange.github.io/docs/v5/user/apikey-info) · [Wallet fields](https://bybit-exchange.github.io/docs/v5/account/wallet-balance)

Bybit OAuth grants can include account transfer permissions. This connection
serves account reads when signed preflight returns `permissions_unknown_or_excessive`.
The default order scope is reads and linear orders. Opening an order requires
positive eligible margin. If the available margin check fails, check the test
funds in the sub-account's Unified Trading Account. Use **Check again** in
Settings after renewing the grant or adding funds.
[Bybit AI sub-account permissions](https://www.bybit.com/en/help-center/article/Introduction-to-the-AI-Subaccount) · [Request Testnet coins](https://www.bybit.com/en/help-center/article/How-to-Request-Test-Coins-on-Testnet)

#### Accept fixed Testnet OAuth permissions for a validation run

After approving the reviewed scopes for the selected AI sub-account, add
`--accept-testnet-oauth-scopes` to that preflight and to its operator `start`
invocation. Use an existing OAuth selection file with `--expected-uid` or a
trusted record created by the current `link-dsh` command. The launcher binds
the approval to the Testnet profile and account in the private pipe. It checks
the signed permission groups on every admission, including a separate exit.
The grant at Bybit carries the reported transfer scopes. The native execution
process exposes only account reads and authorized USDT perpetual order operations.
Orders need their own approval files and the normal risk checks. Automated strategy
grants and other environments keep the default key-scope check.

#### Use an independently issued key

For an independently issued API key, run `configure` in a private terminal with the checked Testnet UID. Both credential prompts hide the entered values. The launcher stores the scoped record under `~/.local/state/bybit-quant/bybit-owners/testnet/` with mode `0600`. Use a new `--credentials-file` with the same profile reference for a replacement key pair. You can set `--credentials-file` to the same explicit path outside the checkout on all three commands.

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
for the operator ledger at Alembic revision `0031_native_protection_history` or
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

The submit path has been exercised against the Nautilus sandbox and the
authenticated Testnet order stream. The tested account received a venue
rejection, and the signed order preview returned `10024`. Signed queries by the
original client identifiers confirmed zero orders and fills. The account
remained flat, and the original ledger entries preserve the unresolved handoff.
[Acceptance record](../../sdd/reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#已批准的-testnet-oauth-验收) · [Bybit error codes](https://bybit-exchange.github.io/docs/v5/error#uta)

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
| Entry metrics | `oos_score`, `confidence`, `expected_cost_bps`, `out_of_sample_samples` (at least 30), and one or more `regimes` from `trend_up`, `trend_down`, `range`, `volatile`, `low_volatility`, `breakout`. |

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

The current plan includes `regime_evidence` for each symbol. Its candle digest
and closing time refer to the current classification window, and a reviewed
strategy may use a separate delayed signal window. The evidence includes the
quote and mark times, normalized spread, visible size relative to the venue's
minimum order, mark deviation, and the closed-bar measurements. Market stress
and abnormal liquidity skip strategy changes for that symbol. The decision
history retains the reason. An existing position stays in the allocation
and can be handled through the separately authorized protective controls.
Use the matching engine and SDK when upgrading the Testnet planning interface.
[Classification rules](../../sdd/features/DESIGN_TESTNET_MARKET_REGIMES.md)

### Testnet strategy execution evidence

Open **Reconciled fills and costs** inside a Strategy Center transition. The
`GET /api/v1/testnet/strategy-executions?request_id=…` observation endpoint uses
the existing local observation capability. It serves only the request in the
current account session. A request with no verified terminal fills returns an
empty `legs` list. Each reported leg binds the exact order to the retained plan,
review digest and immutable reconciliation revision. A reversal uses a separate
review plan for the entry leg.

The signed fills are weighted by quantity. A partially filled cancelled order
uses the executed quantity. The fee total uses only explicitly USDT-denominated
fees and is unavailable when any fill lacks that evidence. A signed negative fee
is a rebate. Slippage uses the contemporaneous decision midpoint as the
benchmark and includes movement from decision to execution. Positive bps
means worse execution for either side. Historical plans can have a missing
midpoint. The signal funding rate is the original strategy input. [Bybit trade history](https://bybit-exchange.github.io/docs/v5/order/execution)

### Testnet strategy position performance

Under **Testnet closed-position P&L** in Strategy Center, choose a USDT
perpetual and UTC date. The native read client also exposes
`GET /api/v1/testnet/strategy-performance` with `symbol`, `start_ms` and
`end_ms`. The existing Testnet observation capability scopes the read to
its account session. The UTC interval `(start_ms, end_ms]` can span up to 24
hours and selects by close time. Optional `opened_since_ms` extends the
opening search up to 24 hours before `start_ms`. Strategy Center includes
that preceding day. The report reads retained reconciliation evidence locally
after the strategy grant expires or the Testnet owner restarts.

Each result follows an entire position from flat to flat. All increases must
match signed fills directed by the same strategy version and evaluation.
Closing by another strategy or by an operator can still settle that position.
The report adds signed funding to realized cash P&L and subtracts fees.
Negative fees represent rebates. Drawdown is the largest sampled peak-to-trough
decline in position P&L, starting from zero, using signed open-position marks
and the realized closing value. It is unavailable without a trustworthy open
mark. The report retains the opening market regime, total executed entry
notional and entry slippage against the decision midpoints when the opening
fills have that evidence. [Bybit transaction log](https://bybit-exchange.github.io/docs/v5/account/transaction-log)

A cash window counts toward coverage after the following signed reconciliation
rechecks its details. Earlier ledgers can lack detail, and the newest window can
still be waiting for confirmation. Positions whose opening predates the lookback, mixed
strategy ownership and ambiguous inventory changes can leave some closes
unattributed. Read limits and omitted result counts are visible in the report.

### Testnet strategy activation

Before enabling strategy activation, check that the stopped Testnet ledger
has reached the owner minimum of `0031_native_protection_history`. Keep the verified backup. Activate with an
operator control capability while the original strategy-execution grant is
current. `POST /api/v1/strategies/activate` expects `environment: testnet`,
`session_id`, a new `request_id`, the observed `generation` and
`entry_revision`, and a granted `symbol`. Set `strategy` to the approved
`strategy_id`, `version`, and `evaluation_sha256`. Send `strategy: null`
to restore automatic selection for that symbol. OpenAPI and the TypeScript
client specify the wire format. [Testnet OpenAPI](../../contracts/openapi/quant-testnet.v1.json)

The owner checks the current review, grant, and queue before appending the
change. Repeat an identical request with the same ID to recover its receipt.
Read `GET /api/v1/strategies/activations` with the observation capability
to confirm the effective selection. The preference expires with its grant
and becomes inactive after the owner generation or entry-control revision
changes. Order proposals continue through independent admission and risk checks.
In DSH, Strategy Center displays current pins with their expiry alongside the
committed transition plans and weights.

### Optional background Testnet entries

Stop the database owner, identify the intended Testnet SQLite path, and
run `pnpm db:upgrade <database>` before arming the native request path.
Keep the verified backup and check for Alembic revision `0031_native_protection_history`
or later before supplying a strategy execution grant. The preceding migration,
`0030_strategy_selection`, rebuilds
the latest per-symbol selection from committed plans. Review the current plan
and receipt in Strategy Center. The native selector requires the configured
minimum confidence and a positive score. It uses the last switch time for a
15-minute cooldown and requires a score improvement greater than 0.05 over the
eligible incumbent. When the incumbent loses eligibility during cooldown, the
selector abstains. The normal exit and risk checks still apply. The current owner checks the same
minimum revision for observation and independently authorized manual orders on SQLite.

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

### Bounded Testnet strategy adjustments

A trusted launcher can include an optional `adjustments` array in the native
strategy execution frame. Each rule applies to one symbol and strategy in
the existing grant. It binds the current approval by revision and evaluation
digest, plus a scheduled review that has signed Testnet feedback for the
same session and symbol. Read the approval revision through the research
CLI's `status` command and the schedule digest through `model-schedule --status`.
When enabling a rule, use a Strategy Center build that supports adjustment
records in plans and history.

```json
{
  "symbol": "BTCUSDT",
  "strategy_id": "sma_cross",
  "baseline": {"revision": 3, "evaluation_sha256": "BASE_EVALUATION_SHA256"},
  "schedule_sha256": "SCHEDULE_SHA256",
  "max_feedback_age_hours": 48,
  "increase_scale_bps": 5000
}
```

Replace the digest placeholders with the exact approved and retained digests.
The owner reads the most recent two committed reviews from its database by
default. For a separate research database, pass `--strategy-feedback-database`
or `--strategy-feedback-postgres-service` to `quant-engine-testnet`. The owner
opens them read-only. [Schedule signed reviews](strategy-research-approval.md#include-signed-testnet-strategy-feedback)

You can also set `parameter_variant` to an explicit earlier approval revision
and evaluation digest for the same strategy implementation and signal timing.
Both configurations must pass the existing candidate review path. The active
grant permits that particular revision to be used when feedback qualifies.
The owner recomputes the decline from the two reviews' retained observations.
It checks the selected strategy, evaluation, market state, feedback age and
sample coverage. A manual strategy selection has priority.

`increase_scale_bps` applies to the new exposure after baseline allocation,
so 5000 allows half of that increase. A variant can further reduce or withhold
the increase. It cannot change its direction or expand another symbol's
target, leverage or limits. Reductions continue through their ordinary paths.
A reversal applies any adjustment during the separately rechecked entry.
The strategy plan retains the reason and both feedback digests when available.
Unavailable or stale feedback leaves the previously approved baseline in effect.

Freeze new entries to revoke the current grant. Resume with a fresh grant and
omit the rule to restore the approved baseline behavior. A new approval or a
rollback creates a new approval revision. Any subsequent rule needs that exact
revision in its baseline pin. [Approval and rollback workflow](strategy-research-approval.md)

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
subscription is healthy. An HTTP 429 upgrade response or a 403 reporting an
IP frequency ban appears as `private_stream_rate_limited` in owner status.
The reconnect wait honors the exchange cooldown. Subscriptions that end
within a heartbeat interval retain the growing backoff. SIGINT and SIGTERM
interrupt the cooldown wait.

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
