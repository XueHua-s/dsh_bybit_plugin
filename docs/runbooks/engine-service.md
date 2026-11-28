# Read-only Testnet engine service

The independent Python process subscribes to public Bybit linear Testnet tickers, 50-level order books, and public liquidation events for an explicit bounded symbol set. The upstream public feed is credential-free. Local HTTP clients authenticate through the service's private Unix socket.

```sh
uv sync --project python --locked
bq_tmp_root=/tmp
if [ "$(uname -s)" = Darwin ]; then bq_tmp_root=/private/tmp; fi
bq_market_dir="$(mktemp -d "$bq_tmp_root/bqm.XXXXXX")"
ENGINE_DB="$bq_market_dir/market.sqlite"
ENGINE_SOCKET="$bq_market_dir/ipc/engine.sock"
sqlite3 "$ENGINE_DB" 'PRAGMA user_version=0;'
pnpm db:upgrade "$ENGINE_DB"
uv run --project python --locked quant-engine --database "$ENGINE_DB" \
  --capability-socket "$ENGINE_SOCKET" --symbols BTCUSDT ETHUSDT
```

To run through Nx, pass the same database and symbols.

```sh
pnpm exec nx run quant-engine:serve --args="--database '$ENGINE_DB' --capability-socket '$ENGINE_SOCKET' --symbols BTCUSDT ETHUSDT"
```

## PostgreSQL market storage

Set up a PostgreSQL libpq service named `bybit-quant-market` for the already
migrated market database. Configure the database, role and connection
credentials through the service account's PostgreSQL client configuration.
Use a role that can read the Alembic revision and read, insert and update
the market projection, with sequence access for inserts. [libpq service configuration](https://www.postgresql.org/docs/17/libpq-pgservice.html)

```sh
uv sync --project python --locked --extra postgres
uv run --project python --locked --extra postgres quant-engine \
  --postgres-service bybit-quant-market --capability-socket "$ENGINE_SOCKET" --symbols BTCUSDT ETHUSDT
```

The optional driver uses the host's libpq. The service checks the market
schema during startup. Concurrent writes target one record per environment
and symbol. A snapshot with an older exchange timestamp leaves the newer
stored snapshot in place. A PostgreSQL outage makes provenance unavailable
and restarts a worker whose persistence fails. The worker publishes a fresh
live observation after its durable write succeeds. [PostgreSQL INSERT behavior](https://www.postgresql.org/docs/17/sql-insert.html)

### Instrument metadata storage

Upgrade the market database to `0028_market_instrument_metadata` using the
usual backup and migration procedure. A restricted PostgreSQL market role
also needs read and insert permissions on `market_instrument_versions` and
update permission on its `observed_at_ms` column. [Backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md)

For a symbol configured with `--symbols`, call `quant_get_instrument_metadata`
with `category` set to `spot` or `linear`. The authenticated engine reads the
same observation at `GET /api/v1/market/{symbol}/instrument?category=spot` or
`?category=linear`. Metadata refreshes on demand after five minutes. A failed
refresh returns the last valid observation as stale when one exists. Missing
observations or unavailable storage return HTTP 503. A public observation
supplies research metadata. Order admission uses separately verified account
and exchange evidence. [Bybit instruments](https://bybit-exchange.github.io/docs/v5/market/instrument)

The engine stores normalized decimal strings with the observation timestamps
and a specification checksum. Spot includes quote precision and minimum quote
amount. Linear includes the minimum base quantity and funding cadence. The
table retains each observed change. Stop the engine, retain a verified backup,
and restore to a separate destination to recover past metadata.

### Research result storage

For PostgreSQL research reports and candidate receipts, configure a service
for a separate database at Alembic revision `0015_research_artifacts` or
newer. Include `--extra postgres` in `uv run` and set
`--research-artifacts-postgres-service bybit-quant-research-output`. The
launcher checks service aliases so that result writes stay separate from the
market database and the model source. The SQLite flag is `--research-artifacts`.
[PostgreSQL migration procedure](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

Independent strategy candidate comparisons require the result database at
`0026_candidate_validation` or newer. Stop the result writer for the upgrade
and retain its backup receipt. Existing candidate and factor records keep
their original digests. [Candidate validation workflow](strategy-research-approval.md#validate-a-strategy-candidate)

Strategy Center backtests require revision `0027_strategy_backtest_results`
when a research result database is configured. The engine retains complete
candle and market-event backtest results, including assumptions and continuous
execution evidence. After restart, the same archive and replay configuration
recover the same report. A different archive, strategy version, cost model or
replay implementation creates a new result and preserves earlier rows.

Stop result writers and verify the target before upgrading. For SQLite use
`pnpm run db:upgrade "$RESULTS_DB" --revision 0027_strategy_backtest_results`
and retain its verified backup. For PostgreSQL take a verified logical backup
and use the existing database and schema confirmation procedure. A populated
backtest result table blocks downgrade. Restore into a separate destination
and validate the saved reports before switching the engine to that database.
[Backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md)

## HTTP observation and lifecycle

The listener defaults to `127.0.0.1:8765` and `--host` accepts loopback
IPs including `::1`. `--port` sets the listener port. `--stale-after` sets
the freshness threshold in seconds and defaults to 30. The upstream
public WebSocket connects directly to Bybit Testnet.

```sh
uv run --project python --locked quant-engine-health --capability-socket "$ENGINE_SOCKET"
```

Health returns HTTP 200 only when the supervised consumer/adapter is running, the socket is connected and every configured symbol has fresh receive time and exchange time. Future exchange timestamps beyond 5 seconds also fail readiness. Until then HTTP 503 carries `degraded` or `unavailable`, actual process RSS/CPU time, ingress queue/counters/reconnect state, per-symbol receive freshness and exchange lag. These facts do not prove execution or account readiness. Order latency, rejection and reconciliation remain unknown/null. Supervisor restart count and terminal error survive a failed generation; no exception text from external inputs is reflected.

Market requests return HTTP 503 until a fresh connected event exists, and HTTP 404 for a symbol outside the configured set. A ticker delta can inherit omitted prices from the current connection's snapshot and subsequent deltas. `partial` identifies prices that have yet to be observed in the current snapshot series.

The authenticated `GET /api/v1/market/{symbol}/orderbook` route and the DSH `quant_get_market_orderbook` tool return a current Testnet linear book with up to 50 price levels per side. The price and size fields preserve decimal precision as strings. A missing, stale, or disconnected book returns HTTP 503. The engine sends Bybit application pings every 20 seconds and reconnects for a new snapshot after an invalid or discontinuous depth update. It also reconnects if a configured ticker has no usable update for 45 seconds or a depth snapshot does not arrive within 45 seconds of subscribing. Depth state is rebuilt from the exchange on each connection. [Bybit depth stream](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook)

The authenticated `GET /api/v1/market/{symbol}/liquidations` route and the DSH `quant_get_market_liquidations` tool return the latest 60 liquidation events received for a configured linear contract. The position side identifies the liquidated position. `Buy` means a long position and `Sell` means a short position. The reported price is the bankruptcy price. A fresh subscription with no received events returns an empty list and its local acknowledgement time. `truncated` indicates buffer eviction. A disconnect discards the current window, and queries return HTTP 503 until the replacement subscription is acknowledged. Bybit's feed has no event ID or sequence, so the window represents the events received on this connection. [Bybit liquidation stream](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation)

The authenticated `GET /api/v1/market/{symbol}/trades` route and DSH `quant_get_market_trades` tool expose up to 60 public trades matched in the preceding minute. Each trade includes its venue ID, cross sequence, matched and received times, taker side, exact decimal price and size, and block and RPI flags. The engine deduplicates by trade ID because distinct trades can share a cross sequence. `observing_since_ms` is the current acknowledgement time, and `truncated` signals capacity eviction within the one-minute window. A quiet acknowledged subscription can return an empty list. A reconnect starts a new tape, and HTTP queries return 503 until its subscription is acknowledged. [Bybit trade stream](https://bybit-exchange.github.io/docs/v5/websocket/public/trade)

The authenticated `GET /api/v1/market/{symbol}/venue-evidence` route and DSH `quant_get_venue_strategy_evidence` tool evaluate five read-only strategy hypotheses on current public Linear Testnet observations. The response includes exact sampled decimals, capture and ticker timestamps, coverage and digests. Allow at least one minute per connection for the open-interest comparison, sampled liquidations and trade profile. The latter two measure retained received events. A truncated tape yields an unavailable profile, and missing or stale inputs cause the corresponding rule to abstain. [Strategy inputs and rules](../../sdd/features/DESIGN_VENUE_STRATEGY_EVIDENCE.md)

The provenance route returns the latest persisted update and identifies
whether it is current in the live process. It returns HTTP 404 until a
symbol has a stored update. The research route evaluates configured
strategy families on a supplied candle snapshot for advisory use.

The health command uses the broker directly and keeps the capability in memory.
The exit status is 0 for ready, 1 for degraded or unavailable, and 2 for a failed check.
Pass `--origin` with the exact loopback HTTP origin when using a different listener.

Set `engineCapabilitySocket` in the DSH plugin configuration to the service's exact
socket path. Set `engineBaseUrl` when using a nondefault origin. Existing Profiles
that configured only a URL also need the socket path. **Check engine** and the
research tools use the Host bridge and the generated SDK. Unloading DSH cancels
pending requests while the market service keeps running independently.

To supply the configuration at launch, save an overlay outside the managed Profile
with your actual loopback origin and private socket path. Use the DSH launcher's
`--patch` option, for example `dsh --profile web --patch ./market-engine.yml`.

```yaml
- id: bybit-quant
  config:
    engineBaseUrl: http://127.0.0.1:8765
    engineCapabilitySocket: /private/tmp/bqm-example/ipc/engine.sock
```

Use a canonical absolute path no longer than 100 encoded bytes. The socket's
dedicated directory is same-user and mode 0700. The broker creates the socket at
mode 0600. Allow the broker to manage its `.bq` socket sibling and retain the
`.bq-lock` file between starts. Reserve both suffixes for the broker. After an
abrupt exit, the next process can recover the documented socket inode once it has
the lock and the old listener refuses connections. For a socket from a legacy
version or a mismatched file, confirm that the original owner is gone before
moving the old path aside.
When supervising an installed service, use an absolute executable from the locked
environment. `UV_PROJECT_ENVIRONMENT` and `uv sync --project python --locked
--all-packages --no-editable --no-dev` install the workspace as wheels into a
separate environment. Add `--extra postgres` for a PostgreSQL deployment.
Re-run the locked sync when upgrading from a changed checkout. The workspace package
cache keys include Python sources and the data package's Alembic files, so changes
to those files invalidate the relevant wheel builds. [uv cache configuration](https://docs.astral.sh/uv/concepts/cache/#dynamic-metadata)

SIGINT/SIGTERM invokes uvicorn's lifespan shutdown, which closes the consumer and adapter, closes the socket and waits for tasks before stopping runtime. The supervisor restarts the whole composed worker at most three times if consumption or ingestion unexpectedly terminates. Network interruptions use adapter reconnect backoff; degraded readiness remains explicit. Use an external service manager for process replacement. The separate Testnet native owner handles private reconciliation. [Testnet owner runbook](testnet-reconciliation-owner.md)

## OpenTelemetry metrics

Start a local OpenTelemetry Collector with its OTLP HTTP receiver on `127.0.0.1`, then append `--telemetry-port 4318` to the existing launch command. The option is available on `quant-engine`, `quant-engine-paper`, `quant-engine-demo`, `quant-engine-testnet`, and `quant-engine-mainnet-owner`. Each enabled process sends a Protobuf batch to `/v1/metrics` every five seconds and makes a final collection after graceful shutdown. Omitting the option keeps the exporter disabled. Collector connection failures produce a fixed diagnostic event, and the process continues serving its normal role. The local Compose configuration forwards these metrics to Prometheus for queries and alerts. [Monitoring runbook](local-compose.md#monitor-the-local-runtime)

Set `telemetryPort: 4318` in the Bybit Quant plugin settings to collect DSH Agent metrics. The Host sends OTLP/HTTP JSON to the same receiver, including a final sample after shutting down the background loop and the research team. Apply the setting through the Harness plugin configuration flow.

A local diagnostic Collector configuration uses the `debug` exporter.

```yaml
receivers:
  otlp:
    protocols:
      http:
        endpoint: 127.0.0.1:4318
exporters:
  debug:
    verbosity: detailed
service:
  telemetry:
    metrics:
      level: none
  pipelines:
    metrics:
      receivers: [otlp]
      exporters: [debug]
```

Metric names start with `bybit_quant.` and carry the service role, environment and a process-instance identifier. Use `runtime.sample.age` when alerting on persisted samples. Its increasing value indicates an older observation. Runtime and private-stream reconnect gauges reflect the current owner generation and may reset during recovery.

| Process | Measures |
| --- | --- |
| Public Testnet market | Readiness, ingress queue, parsed and discarded events, socket health and reconnects, maximum exchange lag and observation age, and server HTTP duration. |
| Internal paper | Native process state, admission queue, server HTTP duration and latest order observation time. |
| Testnet and Mainnet owners | Protection, native execution and market queues, private-stream backlog and reconnects, reconciliation, latest native acceptance time and venue transport duration. |
| Testnet strategy controller | Sampled scheduling readiness and the active request phase from the current owner generation. |
| Demo owner | Readiness, protection, private-stream backlog and reconnects, reconciliation, native order acceptance time, HTTP listener and venue transport duration. |
| All Python processes | Current RSS and cumulative user and system CPU seconds when a runtime sample exists. |
| DSH Host | Background Agent state, consecutive failures and last outcome. Research team state, number of running roles and last outcome. |

HTTP outcome labels distinguish successful responses, client errors and server errors. Venue duration measures transport completion or failure. Order latency gauges appear after the native process supplies a measurement. Exported fields omit request paths, symbols, request and response data, prompts, account identifiers and credentials.

Migration `0022_runtime_order_metrics` adds session totals for Testnet, Mainnet and internal paper. Migration `0024_demo_order_metrics` adds the same totals for Demo. `orders.responses` counts each order once when its first verified execution response is committed, with outcomes `rejected` and `not_rejected`. `orders.rejection.rate` divides rejected orders by orders with a first response and is absent until that denominator is positive. Unconfirmed orders and admission denials are excluded from the rate. The `risk.events` counter uses `admission_rejected`, `paper_protection`, `emergency_transition` and `authorization_protection` labels. Compare each label on its own, since an incident can generate records in more than one category. The totals survive restarts. Select the current process instance when charting the totals to avoid counting the same session twice across successive exporter instances. Follow the project backup procedure before migrating an existing owner database. [Database backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md#recovery-procedure)

`agent.background.state` and `agent.research.state` emit `1` for the current state and `0` for other supported states. The latest outcome gauges begin after the first observed run. A research outcome of `unsealed` indicates a failure to persist a terminal record. `agent.research.running_roles` counts currently executing role calls. Agent metrics describe the current Host instance. [OpenTelemetry OTLP specification](https://opentelemetry.io/docs/specs/otlp/)

`strategy.runtime.readiness` and `strategy.runtime.phase` also emit a single active label with value `1`. A `ready` sample means the local strategy planning gates currently pass. Entry, risk, and execution checks still run for each request. An owner that restarts without a fresh launcher grant reports `observe_only` when its roster remains loaded. The readiness states also distinguish a frozen entry gate, a stale grant, execution dependencies, managed orders, and owner recovery or shutdown. `strategy.runtime.phase` tracks the current generation's committed `queued`, `evaluating`, `awaiting_close`, or `evaluating_reverse` request. `idle` means the active queue is empty, and `unavailable` covers an unverified generation or an unavailable database. Orders handed to the native executor can remain open while the strategy phase is idle. Use the order and reconciliation metrics to monitor those orders.

## DSH background scheduler recovery

Keep the opt-in scheduler's `stateFile` on the Host's local filesystem. The
sidecar `<stateFile>.ai-loop.lease` coordinates Hosts using that path, and
`<stateFile>.ai-loop.<environment>.json` records the wake-up time, failure
budget and original request identities. Include the JSON sidecars in the
Profile state backup. Restore them alongside the corresponding state and
account/session configuration with the Hosts stopped. Leave any live lease
file in place. The lease has no data to restore.

Read the authenticated panel health view (`/api/bybit-quant?view=health`)
for `backgroundLoopReason` and `backgroundLoopPendingRecovery`. When the
reason is `scheduler_owned_by_another_host`, a second Host is waiting for
the current owner. When it is `scheduler_dispatch_reconciliation_required`,
the scheduler polls the original request and pauses fresh decisions.
For internal paper it waits for a terminal receipt. For Testnet the native
owner retains execution and reconciliation after strategy admission. Keep the
same authenticated session available until the original request is resolved.

If three interruption or Agent failures latch the scheduler, first fix the
cause and confirm the checkpoint has `cycle: null`. Stop all Hosts sharing
the state path, make a checksum backup of that environment's JSON sidecar
with the Bundle's `backup` command, and move the sidecar to an archive path
before restarting the opt-in scheduler. If a checkpoint is unreadable or an
original request remains unresolved, preserve the checkpoint and reconcile
the engine or simulated journal before resetting scheduling.

## Offline contracts and tests

OpenAPI comes only from FastAPI/Pydantic. Both export commands construct an app without entering lifespan; neither opens exchange connections.

```sh
uv run --project python --locked quant-engine-openapi --output contracts/openapi/quant-engine.v1.json
uv run --project python --locked quant-engine-openapi --output contracts/openapi/quant-engine.v1.json --check
uv run --project python --locked pytest python/apps/quant-engine/tests/test_service.py
```

Tests inject an in-memory socket into the actual adapter, queue consumer,
supervisor and FastAPI lifespan. A public Testnet smoke test can exercise
the same loopback routes and SQLite projection without credentials.
