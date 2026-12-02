# Bybit Demo reconciliation owner

`quant-engine-demo` verifies one Bybit Demo Unified Linear account and keeps a protected, durable account view. It matches the signed account UID before opening the session. The worker signs REST reads to `api-demo.bybit.com` and authenticates the private stream at `stream-demo.bybit.com`. Bybit provisions Demo identities and keys separately. [Bybit Demo API documentation](https://bybit-exchange.github.io/docs/v5/demo) · [Key information fields](https://bybit-exchange.github.io/docs/v5/user/apikey-info)

## Start and verify

Choose the intended private SQLite database, stop its owner and verify its recovery backup. Apply Alembic revision `0031_native_protection_history` or newer before starting engine 0.2.1. The worker takes a database ownership lock and a Demo UID lock under `~/.bybit-quant-demo`. Keep a stable session name, account alias, Profile reference and expected UID across restarts. [SQLite backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md#recovery-procedure)

### Local operator launcher

Run `configure` in a private terminal with the independently checked Demo UID. The credential prompts hide both values and create an owner-only record under `~/.local/state/bybit-quant/bybit-owners/demo/`. Each command also accepts the same explicit `--credentials-file` path outside the checkout.

```sh
uv run --project python --locked quant-engine-bybit-owner configure \
  --environment demo --profile-ref demo-profile --expected-uid "$DEMO_UID"

uv run --project python --locked quant-engine-bybit-owner preflight \
  --environment demo --profile-ref demo-profile --symbol BTCUSDT

uv run --project python --locked quant-engine-bybit-owner start \
  --environment demo --profile-ref demo-profile \
  --database "$DEMO_DB" --session demo-session --account-ref demo-account \
  --status-capability-socket "$DEMO_OBSERVATION_SOCKET"
```

The signed preflight reports evidence status and whether it observed positive funds. `start` hands off to the Demo reconciliation owner and uses its protected observation mode by default. One separately approved action uses `--approved-order-file`, `--approved-cancel-file` or `--approved-exit-file`, plus the matching `--native-symbol`. Keep that frame in an operator-controlled regular file with owner-only permissions. The native owner verifies scope, risk and reconciliation before dispatch. Use the protected observation command for automatic replacement and recover the prior request from the original ledger.

### Direct file descriptor integration

Provision FD 3 as an inherited pipe from a trusted launcher. Its JSON frame contains `environment` with the value `demo`, the matching `profile_ref`, `api_key` and `api_secret`. The launcher keeps the pipe private and closes its writer after one frame. Provide `--expected-parent-uid` when the launcher has both independently verified identities.

```sh
uv run --project python --locked quant-engine-demo \
  --database "$DEMO_DB" --session "$DEMO_SESSION" \
  --account-ref "$DEMO_ACCOUNT_ALIAS" --profile-ref "$DEMO_PROFILE" \
  --expected-uid "$DEMO_UID" --credentials-fd 3 \
  --status-capability-socket "$DEMO_CAPABILITY_SOCKET" --status-port 8769
```

The socket path must be absolute, short enough for Unix sockets, and inside an owner-only directory. An authenticated same-user client requests the capability using the broker's version 1 envelope with `environment: demo`, the configured `session_id`, and `origin: http://127.0.0.1:8769`. Use the returned value as a Bearer token for `GET /api/v1/demo/status` and `GET /api/v1/demo/book`. The account book includes reconciled wallet values, current positions and open orders. A `503` means the current generation lacks full fresh evidence. The status may continue to report the preceding revision for diagnosis. Treat `ready` as readiness to serve the account book. The capability grants observation only. [OpenAPI contract](../../contracts/openapi/quant-demo.v1.json)

The owner reauthenticates and requires fresh evidence on a new generation after private-stream interruption. `SIGTERM` retires the socket and protects the durable session. Add `--telemetry-port 4318` for loopback OTLP/HTTP metrics covering process health, private-stream state, reconnects, reconciliation duration and API latency. Telemetry uses fixed dimensions and excludes credentials, account IDs and report data. [Collector setup](engine-service.md#opentelemetry-metrics)

### PostgreSQL storage

Prepare a migrated PostgreSQL database and configure a trusted libpq service with a direct or session-pooled connection. Use `--postgres-service bybit-quant-demo` in place of `--database "$DEMO_DB"` and include `--extra postgres` in the `uv run` command. Both observation and native entry in engine 0.2.1 require revision `0031_native_protection_history` or newer. Apply the current Alembic head for new installations. [PostgreSQL backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

The Demo UID stays bound to its durable session. Service aliases to the same PostgreSQL database share the exclusive Demo lock. Keep one database as the only owner target for the account, and use a process supervisor to replace a failed worker against that same database. On lease loss the worker closes its broker and native runtime and exits protected. A successor recovers its broker socket and reconciles the original order and cancellation IDs. Look up an interrupted request by its original ID before approving further action. [Socket recovery rules](engine-service.md#http-observation-and-lifecycle)

## DSH observation

Configure `demoObservationSocket`, `demoSessionId` and optionally `demoStatusBaseUrl` in the Bybit Quant plugin settings for a Demo Profile. The default origin is `http://127.0.0.1:8769`. Use the same socket path and session as the owner. The account panel reads the signed Demo book through the Host when the view is refreshed. `quant_get_portfolio`, `quant_get_positions` and `quant_get_orders` accept `environment: demo` in that Profile.

## Authorize one native Demo order

Verify the offline database has reached `0031_native_protection_history` using the backup and migration procedure. Start the owner with `--native-symbol` set to the authorized USDT perpetual and `--approved-order-fd 4`. The trusted launcher supplies the authorization over FD 4 as a separate inherited pipe. The frame binds `environment: demo`, `session_id`, `account_ref`, `profile_ref`, `request_id`, `entry_revision`, `expires_at_ms`, `symbol`, `side`, `quantity`, `limit_price`, `risk_policy` and `taker_fee_ceiling`. Values must match the launch scope. The launcher sets a positive Demo taker fee ceiling within the approved risk buffer because signed Demo fee-rate evidence is unavailable through the standard adapter. [Nautilus Demo fee limitation](https://github.com/nautechsystems/nautilus_trader/issues/3742)

The owner validates the key's signed trading permissions and financial evidence before dispatching the IOC limit order through Nautilus. Risk or authorization failure keeps the entry protected. A native handoff indicates submission to the adapter. Query the original request ID through `GET /api/v1/demo/commands/{request_id}` or `quant_get_demo_order` in a Demo Profile to read the ledger outcome. The owner reconciles uncertain submissions before retiring them. A native transport failure retires the runtime and resumes observation with a fresh account generation. An existing request keeps its original command and client order IDs.

## Authorize one native Demo position exit

Start with `--approved-exit-file` on the local launcher, or `--approved-exit-fd` for a trusted service that passes an inherited private pipe. Follow the [Testnet exit frame format](testnet-reconciliation-owner.md#reduce-close-or-place-a-conditional-exit) with `environment` set to `demo`, the Demo owner identity, and a positive `taker_fee_ceiling` below one. The ceiling is the operator-approved fractional fee used by the risk check. `reduce_only` and `close_position` submit an IOC limit. `stop_loss` and `take_profit` require a fixed `quantity` and `trigger_price` and submit a reduce-only GTC limit with `LastPrice` as its trigger source.

The owner verifies the signed exact-size one-way position and requires fresh market, wallet and exchange rules. It keeps opening activity protected while the exit is pending. A conditional order can remain working after its approval expires. Price gaps can leave the triggered order unfilled. Observe `GET /api/v1/demo/commands/{request_id}` to recover the original command and client order IDs. Use a separate cancellation approval to remove a working exit. Ambiguous REST results are reconciled through signed account history using the original order ID.

## Authorize one Demo cancellation

Start the owner for the target USDT perpetual with `--native-symbol` and `--approved-cancel-fd 4`. Give the trusted launcher a separate inherited pipe for a frame with `environment` set to `demo` and the matching `session_id`, `account_ref` and `profile_ref`. Include the cancellation's own `request_id`, the original ledger `command_id` and `expires_at_ms`. The order and cancellation options are mutually exclusive.

The account stays protected throughout a cancellation launch. The owner requires a managed order that is still open, fresh signed reconciliation and a matching Nautilus cached order. It journals the claim before handing off a single cancellation. An order that has already reached a terminal state stays as recorded. During a recovery or replay the owner keeps observing the original order. A handoff or journaled claim describes the attempt. Wait for the reconciled order state to confirm the venue outcome. Use `GET /api/v1/demo/cancellations/{request_id}` or `quant_get_demo_cancellation` with the cancellation request ID. An unclaimed request returns `404`.

## Current coverage

Offline fixtures cover signed transport, local capability, generation fences, migration, the built DSH Host, Demo IOC entry, conditional exit recovery and independent cancellation. Both SQLite and PostgreSQL run through the Nautilus Sandbox. The PostgreSQL suite verifies exclusive ownership across aliases and loss of that ownership during native order preparation. The Bundle installed through the official CLI into a disposable Web Profile and rendered a reconciled fixture balance, position and open order after a browser refresh. Venue-authenticated Demo acceptance remains open. [Web Profile smoke](../../sdd/reports/BUILD_REPORT_WORKSPACE_FORMAT_GATE.md#installed-web-profile-smoke)
