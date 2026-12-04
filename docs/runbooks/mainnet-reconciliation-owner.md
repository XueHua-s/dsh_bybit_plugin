# Mainnet reconciliation and operator control

Local credential storage and explicit legacy-record protection: [encrypted storage and recovery](credential-storage.md).

`quant-engine-mainnet-owner` reconciles one operator-bound USDT linear perpetual account against the global Bybit Mainnet REST and private WebSocket endpoints. The owner starts protected, reconnects with a new generation, and keeps the last committed account evidence in PostgreSQL or SQLite.

## Prepare the owner

Stop the owner, verify a recovery backup of its dedicated SQLite database and apply Alembic revision `0031_native_protection_history` or newer before launching engine 0.2.1. The database retains reconciliation evidence, approvals, emergency revocations and the link between each native order and its original grant. Downgrade refuses to erase existing authority, dispatch, emergency, or position-exit records. Keep the database in an operator-controlled directory. The owner keeps a second lock for the Bybit UID under the current user's private `~/.bybit-quant-mainnet` directory, which prevents the same user from running a second owner for the same UID through another database. [Migration and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md)

Select the Mainnet subaccount UID in Bybit and use a credential scoped to account reads and derivatives orders. The owner checks the signed permission list before reading the account. If the OAuth grant includes wallet transfers, use the existing main account on the Bybit website to issue a separate key for the chosen subaccount. Keep wallet transfers and withdrawals disabled on that key. Bybit requires a main-account credential to issue a new subaccount key through its API. Configure the new key in the local protected source and bind the UID shown in Bybit with `--expected-uid`. [Bybit API management](https://www.bybit.com/en/help-center/article/How-to-create-your-API-key) · [AI subaccount permissions](https://www.bybit.com/en/help-center/article/Introduction-to-the-AI-Subaccount) · [Subaccount key issuance](https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey)

The workspace launcher accepts an existing owner-only credential source outside the checkout with the fields `apiKey`, `apiSecret` and `env`. Set `env` to `live`. The launcher passes credentials through an inherited FIFO. Start with the signed preflight, which performs only GET requests and works without an owner database.

```sh
pnpm mainnet:owner preflight \
  --credentials-file "$MAINNET_CREDENTIAL_SOURCE" \
  --profile-ref mainnet-account-profile \
  --expected-uid "$MAINNET_UID" \
  --symbol BTCUSDT
```

After preflight, start the protected owner against the prepared database. Repeat `--symbol` for each reviewed USDT perpetual. To verify the selected account's parent UID, add `--expected-parent-uid`.

```sh
pnpm mainnet:owner start \
  --database /secure/mainnet.sqlite \
  --session mainnet-session \
  --account-ref mainnet-account \
  --profile-ref mainnet-account-profile \
  --expected-uid "$MAINNET_UID" \
  --credentials-file "$MAINNET_CREDENTIAL_SOURCE" \
  --symbol BTCUSDT
```

A service manager that already manages credential descriptors can invoke `quant-engine-mainnet-owner` directly with `--credentials-fd`. Pass one JSON object with `environment` set to `mainnet`, the configured `profile_ref`, and the isolated `api_key` and `api_secret` fields. Close the FIFO writer after sending the frame.

The owner runs signed preflight before opening the persisted account. Its JSON status stream reports generation, reconciliation revision, evidence quality, pending private events, reconnects, CPU, peak RSS and measured reconciliation latency. Use SIGTERM for graceful shutdown. A restart discards the old private-stream view and requires new evidence for the next generation.

### PostgreSQL storage

Back up the dedicated PostgreSQL database and migrate it through Alembic revision `0031_native_protection_history` or later while the owner is stopped. Apply the current Alembic head for new installations. Configure a trusted libpq service with a direct or session-pooled connection. Use `--postgres-service bybit-quant-mainnet` in place of `--database /secure/mainnet.sqlite` and add `--extra postgres` to `uv run`. Keep the same session name and verified UID across service replacements. [PostgreSQL backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

Service aliases to the same database share one exclusive Mainnet owner lease. The worker checks the lease before a native entry, reduce-only exit, or emergency cancellation. If it loses ownership, the worker closes its capability sockets and native runtime. Restart against the same database to reconcile the original records and begin in protected mode. Approvals from an earlier private generation cannot start native activity on the new generation.

## Observe from DSH

To enable the optional loopback listener, add `--status-capability-socket /private/tmp/bqmn-UID/status.sock` and optionally `--status-port 8768`. Use a dedicated same-user directory with mode `0700` and a canonical absolute socket path. [Socket recovery rules](engine-service.md#http-observation-and-lifecycle)

In a DSH Profile with `env: live`, set `mainnetObservationSocket`, `mainnetSessionId`, and `mainnetStatusBaseUrl` to match the owner. Use the supported DSH configuration controls. `quant_get_mainnet_observation` reports current authorization, native connectivity, market and execution queue depth, and order acceptance latency when available. `quant_get_portfolio`, `quant_get_positions`, and `quant_get_orders` accept `environment: mainnet`. Each book requires a fresh snapshot from the current authenticated private generation and reports reconciliation completeness and whether entry is protected.

In the Bybit sidebar panel, open **System and runtime status** and select **Check Mainnet**. The read-only card displays entry authority, private reconciliation, queue depth, reconnects, cancellation progress, and the latest reduction receipt. The display expires after at most 15 seconds or when the displayed entry approval ends. Refresh for an updated read.

## Configure optional entry authority

For an explicitly authorized operator launch, add `--control-policy-file` and `--control-capability-socket` to the workspace launcher flags, along with the observation socket. Pass `--control-policy-fd` instead of the file when invoking the native owner directly. The control policy arrives as one JSON object in a separate inherited FIFO.

| Policy field | Value |
| --- | --- |
| `environment`, `session_id`, `account_ref`, `profile_ref` | `mainnet` and the exact corresponding owner scope |
| `symbols` | The exact sorted list of reviewed `--symbol` values |
| `expires_at_ms` | Absolute UTC Unix timestamp in milliseconds for the launcher authorization cutoff |
| `max_duration_seconds` | Maximum duration of a DSH grant, as a positive integer |
| `minimum_available_margin_usdt`, `max_order_notional_usdt`, `max_total_notional_usdt` | Operator thresholds as decimal strings |
| `risk_policy` | All fields of the [engine's RiskPolicy](../../python/packages/quant-risk/src/quant_risk/models.py) except `environment` and `account_id`, which the owner binds. Send Decimal fields as decimal strings and integer fields as JSON integers. |

Configure `mainnetControlSocket` in the same DSH live Profile. Use a dedicated private directory and a socket distinct from observation. Run `quant_enable_live_trading` with `environment: mainnet` and the desired `duration_seconds`. Review the account reference, symbols, duration, minimum margin, and exposure limits in the official [DSH approval prompt](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/subsystems/approval.md). Use a human-operated DSH approval surface. The owner waits for a funded, freshly reconciled private generation before accepting the approval. The grant starts native connection. Query `quant_get_mainnet_observation` for `order_submission_allowed` before submitting an order.

The operator can add `--order-capability-socket` at launch for a separate native order principal. Keep its path in the operator workflow. Its Unix broker delivers a local capability to the same OS user for the exact configured origin and session. The [Mainnet OpenAPI contract](../../contracts/openapi/quant-mainnet.v1.json) describes the `POST /api/v1/mainnet/orders` request. Use a stable `request_id` per intended IOC limit order. The order receipt may report handoff before venue settlement. After timeouts or uncertainty, use `GET /api/v1/mainnet/orders/by-request?request_id=…` and inspect the observed book. A missing receipt means the owner has no committed command for that identity at the time of the query.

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
