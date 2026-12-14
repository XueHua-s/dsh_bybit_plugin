# Mainnet reconciliation and operator control

Local credential storage and explicit legacy-record protection: [encrypted storage and recovery](credential-storage.md).

`quant-engine-mainnet-owner` reconciles one operator-bound USDT linear perpetual account against the global Bybit Mainnet REST and private WebSocket endpoints. The owner starts protected, reconnects with a new generation, and keeps the last committed account evidence in PostgreSQL or SQLite.

## Prepare the owner

Stop the owner, verify a recovery backup of its dedicated SQLite database and apply Alembic revision `0035_mainnet_proposal_timing` or newer before launching engine 0.5.5. The database retains reconciliation evidence, approvals, emergency revocations, position-exit records, strategy requests, request admission times and the IDs abandoned during Host recovery. Existing requests without a recorded time retain an unknown age. Downgrade refuses to erase existing authority, dispatch, emergency, position-exit, strategy-audit or proposal-timing records. Keep the database in an operator-controlled directory. The owner keeps a second lock for the Bybit UID under the current user's private `~/.bybit-quant-mainnet` directory, which prevents the same user from running a second owner for the same UID through another database. [Migration and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md)

For a new SQLite owner, initialize a database in a private directory and migrate it from the workspace. For an existing owner, set `MAINNET_DB` to its migrated ledger.

```sh
umask 077
MAINNET_DB="$(mktemp -d "$HOME/.bybit-quant-ledger.XXXXXX")/mainnet-owner.sqlite"
sqlite3 "$MAINNET_DB" 'PRAGMA user_version=0;'
pnpm db:upgrade "$MAINNET_DB"
sqlite3 "$MAINNET_DB" 'SELECT version_num FROM alembic_version;'
```

### Run from the verified download

With [all six wheels installed](../../README.md#offline-native-execution-and-verification-limits), use `.venv/bybit-native/bin/python -I -m quant_engine.bybit_mainnet_launcher` in place of `pnpm mainnet:owner` throughout this guide. Run these help checks from the extracted directory before linking. They require no account or network access.

```sh
for command in link-dsh preflight start; do
  .venv/bybit-native/bin/python -I -m quant_engine.bybit_mainnet_launcher "$command" --help
done
```

### Connect with Bybit OAuth

Bybit OAuth retrieves the selected AI subaccount's V5 signing credential. Use a local DSH Mainnet Profile on the same machine as the owner. Bundle 1.8.5 supports the one-time handoff from engine 0.5.3 onward. Use engine 0.5.5 with quant-execution 0.1.1 for the local proxy and retired-key checks. [Bybit OAuth guide](https://www.bybit.com/en/learn/ai-subaccount/agent-connect) · [Bybit V5 authentication](https://bybit-exchange.github.io/docs/v5/guide#authentication)

1. In Bybit, verify the UID of the existing AI subaccount. The Mainnet owner accepts the exact signed Unified-account contract grant `ContractTrade: ["Order", "Position"]` plus `Derivatives: ["DerivativesTrade"]`. Every other active permission, including wallet transfers, rejects admission with `permissions_unknown_or_excessive`. The owner verifies the actual signed `/v5/user/query-api` response before private-stream login and every reconciliation. [Modify Sub API Key](https://bybit-exchange.github.io/docs/v5/user/modify-sub-apikey) · [Signed permission fields](https://bybit-exchange.github.io/docs/v5/user/apikey-info)
2. Open **Bybit → Settings → Connect with Bybit OAuth**. Sign in to the Bybit main account that owns the AI subaccount, review the grant, and authorize. If the browser does not return automatically, use **Exchange code** with the code from this attempt. A code from a different attempt cannot use this PKCE verifier. Use **I already have an access token** only for a previously exchanged token. Restart a failed attempt with a fresh code. Keep both out of chat. Return to DSH and select the verified UID. Confirm that Settings displays **Bybit OAuth is connected** and offers **Link the independent Mainnet engine**. The browser success page confirms consent. DSH saves the selected account after the callback or masked entry and the UID selection. An OAuth link expires after five minutes. Start a new attempt when it expires.
3. Set `MAINNET_UID` to the verified AI subaccount UID. In an interactive terminal on that machine, choose a new file in a private directory and run the link command. After it displays a one-time code, enter the code under **Link the independent Mainnet engine** in DSH Settings. Keep the terminal open until it confirms that the encrypted record was created. The launcher binds the environment and UID and refuses to replace an existing file. The link code expires after three minutes.

```sh
umask 077
MAINNET_CREDENTIAL_DIR="$(mktemp -d "$HOME/.bybit-mainnet-oauth.XXXXXX")"
MAINNET_CREDENTIAL_SOURCE="$MAINNET_CREDENTIAL_DIR/credentials.json"
pnpm mainnet:owner link-dsh \
  --credentials-file "$MAINNET_CREDENTIAL_SOURCE" \
  --profile-ref mainnet-account-profile \
  --expected-uid "${MAINNET_UID:?Set MAINNET_UID to the verified Bybit subaccount UID}"
```

For terminal-only installations with a reachable browser callback, use the bundled OAuth CLI. Keep `connect` running until the browser returns to the local listener. Use the same private directory for all three commands. Select only the UID independently verified in Bybit.

```sh
MAINNET_OAUTH_HOME="$(mktemp -d "$HOME/.bybit-mainnet-oauth.XXXXXX")"
DSH_HOME="$MAINNET_OAUTH_HOME" pnpm --filter @bybit-quant/dsh-plugin oauth -- --env=live connect
DSH_HOME="$MAINNET_OAUTH_HOME" pnpm --filter @bybit-quant/dsh-plugin oauth -- --env=live accounts
DSH_HOME="$MAINNET_OAUTH_HOME" pnpm --filter @bybit-quant/dsh-plugin oauth -- --env=live select "${MAINNET_UID:?Set MAINNET_UID to the verified Bybit subaccount UID}"
MAINNET_CREDENTIAL_SOURCE="$MAINNET_OAUTH_HOME/bybit-quant/live/credentials.json"
```

### Resume OAuth after a signing credential is disclosed

Another OAuth consent can return the same V5 signing key for the selected UID. Bybit's Agent Connect guide describes access-token renewal and subaccount credential retrieval as separate operations. If a token or signing credential was disclosed, revoke the affected authorization or signing key in Bybit. Keep the owner protected while Bybit confirms reissuance for the existing AI subaccount. [Bybit OAuth guide](https://www.bybit.com/en/learn/ai-subaccount/agent-connect) · [Bybit Support](https://www.bybit.com/en/help-center/s/webform)

Once Bybit confirms reissuance, select the same UID through the local OAuth flow. Reuse an active grant if its token is still private and it retrieves the replacement. When you have the previous owner-only record, set `MAINNET_RETIRED_CREDENTIAL_SOURCE` to its path and append `--replaces-credentials-file "$MAINNET_RETIRED_CREDENTIAL_SOURCE"` to both the preflight and the protected start commands below. The launcher compares the signing keys locally and stops before sending requests if the candidate still uses the retired key.

### Run the signed preflight

The launcher passes credentials through an inherited FIFO. It checks the locally stored UID when the source includes one. The signed preflight compares the UID returned by Bybit with `--expected-uid` for every source, verifies permissions, and performs only GET requests. It works without an owner database. Set `MAINNET_SYMBOL` to the reviewed USDT perpetual and reuse it when starting the owner.

If the machine requires a proxy, set `MAINNET_PROXY_URL` to the existing local HTTP CONNECT URL and append `--proxy-url "$MAINNET_PROXY_URL"` to the preflight and start commands. The signed reads, private WebSocket and Nautilus clients then use that route with TLS verification. The option takes a loopback host and port without credentials, for example `http://127.0.0.1:7890`. For DSH Desktop's OAuth and market requests, configure `HTTPS_PROXY` in the DSH launch environment as documented by DSH and restart the Host. The two processes have separate launch configurations. [DSH network configuration](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/user/guide/network-proxy.md)

```sh
pnpm mainnet:owner preflight \
  --credentials-file "$MAINNET_CREDENTIAL_SOURCE" \
  --profile-ref mainnet-account-profile \
  --expected-uid "$MAINNET_UID" \
  --symbol "${MAINNET_SYMBOL:?Set MAINNET_SYMBOL to the reviewed Bybit USDT perpetual}"
```

After preflight, start the protected owner against the prepared database. Repeat `--symbol` for each reviewed USDT perpetual. To verify the selected account's parent UID, add `--expected-parent-uid`.

```sh
pnpm mainnet:owner start \
  --database "$MAINNET_DB" \
  --session mainnet-session \
  --account-ref mainnet-account \
  --profile-ref mainnet-account-profile \
  --expected-uid "$MAINNET_UID" \
  --credentials-file "$MAINNET_CREDENTIAL_SOURCE" \
  --symbol "$MAINNET_SYMBOL"
```

A service manager that already manages credential descriptors can invoke `quant-engine-mainnet-owner` directly with `--credentials-fd`. Pass one JSON object with `environment` set to `mainnet`, the configured `profile_ref`, and the isolated `api_key` and `api_secret` fields. Close the FIFO writer after sending the frame.

The owner runs signed preflight before opening the persisted account. Its JSON status stream reports generation, reconciliation revision, evidence quality, pending private events, reconnects, CPU, peak RSS and measured reconciliation latency. If a log consumer stalls, the writer keeps the latest waiting status sample and reconciliation continues. Use the capability endpoint for current status and the ledger for audit. Use SIGTERM for graceful shutdown. A restart discards the old private-stream view and requires new evidence for the next generation.

### PostgreSQL storage

Back up the dedicated PostgreSQL database and migrate it through Alembic revision `0035_mainnet_proposal_timing` or later while the owner is stopped. Apply the current Alembic head for new installations. Configure a trusted libpq service with a direct or session-pooled connection. Use `--postgres-service bybit-quant-mainnet` in place of `--database "$MAINNET_DB"` and add `--extra postgres` to `uv run`. Keep the same session name and verified UID across service replacements. [PostgreSQL backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

Service aliases to the same database share one exclusive Mainnet owner lease. The worker checks the lease before a native entry, reduce-only exit, or emergency cancellation. If it loses ownership, the worker closes its capability sockets and native runtime. Restart against the same database to reconcile the original records and begin in protected mode. Approvals from an earlier private generation cannot start native activity on the new generation.

## Observe from DSH

To enable the optional loopback listener, add `--status-capability-socket /private/tmp/bqmn-UID/status.sock` and optionally `--status-port 8768`. Use a dedicated same-user directory with mode `0700` and a canonical absolute socket path. [Socket recovery rules](engine-service.md#http-observation-and-lifecycle)

In a DSH Profile with `env: live`, set `mainnetObservationSocket`, `mainnetSessionId`, and `mainnetStatusBaseUrl` to match the owner. Use the supported DSH configuration controls. `quant_get_mainnet_observation` reports current authorization, native connectivity, market and execution queue depth, and order acceptance latency when available. `quant_get_portfolio`, `quant_get_positions`, and `quant_get_orders` accept `environment: mainnet`. Each book requires a fresh snapshot from the current authenticated private generation and reports reconciliation completeness and whether entry is protected.

In the Bybit sidebar panel, open **System and runtime status** and select **Check Mainnet**. The read-only card displays entry authority, private reconciliation and its age at refresh, private/market/execution and proposal queue depth, proposal age and strategy version, session risk vetoes, reconnects, cancellation progress, and the latest reduction receipt. The display expires after at most 15 seconds or when the displayed entry approval ends. Refresh for an updated read.

## Configure optional entry authority

For an explicitly authorized operator launch, add `--control-policy-file` and `--control-capability-socket` to the workspace launcher flags, along with the observation socket. Pass `--control-policy-fd` instead of the file when invoking the native owner directly. The control policy arrives as one JSON object in a separate inherited FIFO.

| Policy field | Value |
| --- | --- |
| `environment`, `session_id`, `account_ref`, `profile_ref` | `mainnet` and the exact corresponding owner scope |
| `symbols` | The exact sorted list of reviewed `--symbol` values, or the single explicit manual approval symbol described below |
| `expires_at_ms` | Absolute UTC Unix timestamp in milliseconds for the launcher authorization cutoff |
| `max_duration_seconds` | Maximum duration of a DSH grant, as a positive integer |
| `minimum_available_margin_usdt`, `max_order_notional_usdt`, `max_total_notional_usdt` | Operator thresholds as decimal strings |
| `risk_policy` | All fields of the [engine's RiskPolicy](../../python/packages/quant-risk/src/quant_risk/models.py) except `environment` and `account_id`, which the owner binds. Send Decimal fields as decimal strings and integer fields as JSON integers. |

Configure `mainnetControlSocket` in the same DSH live Profile. Use a dedicated private directory and a socket distinct from observation. Run `quant_enable_live_trading` with `environment: mainnet` and the desired `duration_seconds`. Review the account reference, symbols, duration, minimum margin, and exposure limits in the official [DSH approval prompt](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/subsystems/approval.md). Use a human-operated DSH approval surface. The owner waits for a funded, freshly reconciled private generation before accepting the approval. The grant starts native connection. Query `quant_get_mainnet_observation` for `order_submission_allowed` before submitting an order.

### Limit manual approvals to one observed contract

To keep a broader observation session, retain all original `--symbol` arguments and add `--manual-approval-symbol` exactly once with one observed contract. The reviewed policy must list only that contract. Keep the separate control socket and omit the order socket, proposal socket and strategy roster. The owner rejects incompatible combinations before opening the ledger. Without this option the policy must match the full observed set.

The account fingerprint and private reconciliation still cover the full observation session. Positions or working orders outside the approved contract block activation. Starting this mode leaves the account protected until a human approves a time-limited request. To revert after revoking any live authority and checking for pending activity, stop the owner and restore the original observer arguments against the same ledger.

### Verify the first Mainnet order locally

After the signed preflight, compare the venue's minimum executable quantity and notional for the reviewed symbol with current prices, signed available margin and the policy's notional limits. Mainnet entry risk charges the full order notional plus a fee buffer using a 1× intent. The minimum quantity can require more margin than the venue's nominal minimum order value suggests.

1. Keep `aiBackgroundLoopEnabled: false`. Complete the signed GET-only preflight, start the owner with its observation socket, and verify `protected: true`, `order_submission_allowed: false`, and complete reconciliation. Check that the signed balance, positions, recent fills and open orders belong to the independently verified subaccount.
2. With the scheduler still off, launch with the operator policy, control socket and a distinct `--order-capability-socket`. The user reviews and approves the scoped activation from a local DSH approval surface. Check `order_submission_allowed` before the user takes over the order workflow.
3. In a local terminal, set `MAINNET_ORDER_SOCKET`, `MAINNET_SESSION`, and `MAINNET_ORIGIN` to the owner's configured order socket, session, and loopback origin. Choose a stable `MAINNET_REQUEST_ID` for this intent. Set `MAINNET_SYMBOL`, `MAINNET_SIDE`, `MAINNET_QUANTITY`, and `MAINNET_LIMIT_PRICE` to the order terms you reviewed. Run the submit command. It displays the terms and sends the order only after you type `SUBMIT` followed by the displayed request ID.

```sh
uv run --project python --locked quant-engine-mainnet-order submit \
  --order-socket "$MAINNET_ORDER_SOCKET" --origin "$MAINNET_ORIGIN" \
  --session "$MAINNET_SESSION" --request-id "$MAINNET_REQUEST_ID" \
  --symbol "$MAINNET_SYMBOL" --side "$MAINNET_SIDE" \
  --quantity "$MAINNET_QUANTITY" --limit-price "$MAINNET_LIMIT_PRICE"
```

4. Query the original request after submission or any timeout. Use the receipt's `client_order_id` and the signed book to match the venue order, its final status and any fill. `handed_off` is the local handoff. Venue acceptance and fill require signed evidence. Use the original request ID for any ambiguity and never retry an uncertain order under a new ID.

```sh
uv run --project python --locked quant-engine-mainnet-order receipt \
  --order-socket "$MAINNET_ORDER_SOCKET" --origin "$MAINNET_ORIGIN" \
  --session "$MAINNET_SESSION" --request-id "$MAINNET_REQUEST_ID"
```

5. If the order fills, review and approve the reduce-only exit through the [DSH exit workflow](#reduce-close-or-place-a-conditional-exit). Query the exit's returned `request_id` and verify the resulting signed position. Gracefully stop and restart the owner with the same database and session, leaving the scheduler disabled. Query both original receipts again. Verify the signed book is complete in the new generation, the position reflects the exit, and the owner is protected before enabling the unattended loop.

The operator socket's Unix broker delivers a local capability to the same OS user for the configured origin and session. The [Mainnet OpenAPI contract](../../contracts/openapi/quant-mainnet.v1.json) describes `POST /api/v1/mainnet/orders` and `GET /api/v1/mainnet/orders/by-request?request_id=…`. Use a stable `request_id` per intended IOC limit order. A missing receipt means the owner has no committed command for that identity at the time of the query. Keep this socket in the operator workflow.

### Enable the unattended proposal loop

The owner must also be launched with `--proposal-capability-socket` on a private socket distinct from observation and control. Add the optional `strategy_roster` array to the control policy before launch. Each row has exactly `symbol`, `strategy_id`, `version`, and `evidence_digest`, and the symbol must be in the launch scope. The owner validates the values and exposes this immutable roster as the only strategy action space. Keep the prior reviewed policy file for rollback.

After the first-order check, configure `mainnetProposalSocket` in the live Profile to the matching proposal socket. Use supported DSH configuration controls to set `env: live`, `aiEnabled: true`, `aiBackgroundEnvironment: live`, and `aiBackgroundLoopEnabled: true`. The scheduler requires the live owner, proposal capability and an active `quant_enable_live_trading` grant for that owner generation. Once active, it runs at the configured interval until that grant expires or is revoked. Every proposal is checked again by the owner and independent risk controls before Nautilus dispatch.

After an interrupted dispatch, the Host queries the original request ID. For a missing request, the owner durably closes that ID before the Host schedules another cycle. A delayed submission for the closed ID is refused. An admitted request stays pending at the Host until its receipt settles. Keep the same owner ledger and session through recovery. [Scheduler status](engine-service.md#dsh-background-scheduler-recovery)

To stop new autonomous proposals, set `aiBackgroundLoopEnabled: false` through supported DSH configuration and call `quant_stop_trading` to revoke the current grant. To roll back the reviewed strategy roster, keep the loop disabled, stop the owner, restore the last known-good policy file, restart the owner into a new protected generation, and re-enable only after reviewing its status and obtaining a fresh grant. Do not edit the managed Profile files directly.

`quant_stop_trading` with `environment: mainnet` asks for one-time approval and durably revokes new orders. The owner retires the native worker and keeps reconciling prior commands. Expiry and protection events close admission. Restarts require fresh approval on the new generation.

## Emergency stop

Run `quant_emergency_stop` with `environment: mainnet`. One-time DSH approval durably revokes entry and opens a cancellation window for the current private-stream generation. The window ends after at most two minutes and stays within the launcher's absolute cutoff. If the cutoff has already passed, approval stops entry and leaves cancellation disabled. A verified account with zero available margin can still be observed and can use the cancellation authority.

Use `quant_get_mainnet_observation` to follow `emergency.pending_orders`, `claimed_pending`, `claimed_settled` and `outside_orders`. A claim means the owner reserved one cancellation by original order identity. Confirm venue settlement with the signed report or the owner receipt. An expired window or a generation change requires fresh approval for further cancellation. A new entry approval requires unresolved and external working orders to be cleared. Verified execution used a Nautilus sandbox and signed venue fixtures.

## Reduce, close or place a conditional exit

Use `quant_reduce_mainnet_position` with `environment: mainnet`, the exact `symbol`, and decimal strings for `quantity` and `limit_price`. The owner derives the direction from a fresh signed one-way position. A smaller quantity requests a partial reduction. A quantity equal to the position requests a full close, subject to the order and risk limits. The DSH prompt shows the account, position, order terms and approval deadline.

To request a stop-loss or take-profit limit, add `condition` with `action` set to `stop_loss` or `take_profit` and an exact decimal string `trigger_price`. DSH shows the `LastPrice` trigger, rising or falling direction, GTC time in force, quantity and limit before requesting one-time approval. An immediate exit uses a reduce-only IOC limit. A conditional exit uses a reduce-only GTC limit. A gap at the trigger can leave the limit working without a fill.

Confirmation revokes entry in the same transaction that approves one exit for submission within two minutes and the launcher cutoff. The owner verifies the signed position, continuing private evidence, live Nautilus position, instrument rules, fee coverage and market liquidity before enqueue. It also checks a recent actual trade and sizes conditional risk against the trigger and limit. Observation and protection can use a zero available margin balance. Submission requires enough signed fee capacity. A generation change, new stop or expired approval ends authority for a local order still awaiting dispatch. A conditional order already at the venue can outlast approval. The separately approved emergency action can cancel the original managed order.

Follow `position_exit` in `quant_get_mainnet_observation` for the last approved request, its command state and filled quantity. The approval receipt provides the original `request_id`, which can also be looked up through the operator order socket. If the final disposition is uncertain, check that receipt and the signed ledger before requesting another order. Mainnet exchange acceptance is pending.


## Existing venue conditional orders

The protected account book reports a waiting stop or take-profit order as
`conditional` and includes its signed trigger price, basis, direction and
kind when supplied by Bybit. A triggering order still counts as an active
obligation. An existing order outside the owner ledger invalidates entry
authority and is surfaced by the emergency drain for operator review. The
owner may cancel its own reconciled working orders through the existing
emergency approval. [Bybit order statuses](https://bybit-exchange.github.io/docs/v5/enum#orderstatus)
