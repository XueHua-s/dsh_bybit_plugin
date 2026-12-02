# Local PostgreSQL and telemetry with Compose

Use the root Compose file from the repository checkout. It starts PostgreSQL 17.12, an OpenTelemetry Collector and Prometheus on loopback. The DSH Host and Python workers use their normal host processes and same-user Unix sockets. The Compose project keeps PostgreSQL and telemetry history in separate volumes. [Compose configuration](../../compose.yaml) · [Compose secret files](https://docs.docker.com/compose/how-tos/use-secrets/)

## Start the infrastructure

Create a local password file once. Keep the state directory outside the checkout and retain it with the corresponding volume. Compose reads the password file through its secret mount.

```sh
bq_infra_dir="$HOME/.local/state/bybit-quant/compose"
(umask 077; mkdir -p "$bq_infra_dir")
export BYBIT_QUANT_POSTGRES_PASSWORD_FILE="$bq_infra_dir/postgres.password"
if [ ! -e "$BYBIT_QUANT_POSTGRES_PASSWORD_FILE" ]; then
  (umask 077; set -C; openssl rand -hex 32 > "$BYBIT_QUANT_POSTGRES_PASSWORD_FILE")
fi
docker compose up -d --wait
```

PostgreSQL publishes to `127.0.0.1:55432`, the OTLP HTTP receiver to `127.0.0.1:4318`, and Prometheus to `127.0.0.1:9090`. Set `BYBIT_QUANT_PG_PORT`, `BYBIT_QUANT_OTLP_PORT` or `BYBIT_QUANT_PROMETHEUS_PORT` before starting Compose to change the host ports. Configure the host clients with the same values. A Docker daemon running in a separate VM needs access to the config and secret paths used by Compose.

## Configure and migrate the local database

Create the admin libpq service once, using the actual PostgreSQL port. The passfile contains the bootstrap password, and the service file contains its path.

```sh
bq_pg_port="${BYBIT_QUANT_PG_PORT:-55432}"
export PGSERVICEFILE="$bq_infra_dir/pg_service.conf"
(
  umask 077
  set -C
  {
    printf '127.0.0.1:%s:bybit_quant:bq_local_admin:' "$bq_pg_port"
    cat "$BYBIT_QUANT_POSTGRES_PASSWORD_FILE"
  } > "$bq_infra_dir/admin.pgpass"
  cat > "$PGSERVICEFILE" <<EOF
[bybit-quant-compose-admin]
host=127.0.0.1
port=$bq_pg_port
dbname=bybit_quant
user=bq_local_admin
passfile=$bq_infra_dir/admin.pgpass
EOF
)

uv sync --project python --locked --extra postgres
uv run --project python --locked --extra postgres python -m quant_data.migrations \
  --postgres-service bybit-quant-compose-admin --confirm-database bybit_quant \
  --confirm-schema public --from-revision base
```

Use `base` for a fresh database. For an existing database, stop its writers, verify the current revision and keep a logical backup before running an upgrade. The migration command validates the database, schema and starting revision. Running `docker compose up` starts the services while schema changes run through the migration command above. [PostgreSQL backup and upgrade](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

## Use the public Testnet engine

Give the market worker a separate role. Run `docker compose exec postgres psql -X -U bq_local_admin -d bybit_quant` and apply these grants to the migrated local database. `\password` prompts for the new login password without placing it in the SQL text.

```sql
CREATE ROLE bq_market LOGIN;
GRANT USAGE ON SCHEMA public TO bq_market;
GRANT SELECT ON public.alembic_version TO bq_market;
GRANT SELECT, INSERT, UPDATE ON public.market_snapshot_projections TO bq_market;
GRANT SELECT, INSERT, UPDATE ON public.market_instrument_versions TO bq_market;
GRANT USAGE ON SEQUENCE public.market_snapshot_projections_id_seq TO bq_market;
\password bq_market
```

Add a `bybit-quant-compose-market` service to the libpq file with the same host, port and database. Set `user=bq_market` and point `passfile` to a separate owner-only file with that login's password. Create the private socket path once per deployment and launch the host engine.

```sh
bq_ipc_root=/tmp
if [ "$(uname -s)" = Darwin ]; then bq_ipc_root=/private/tmp; fi
ENGINE_SOCKET="$(mktemp -d "$bq_ipc_root/bqm.XXXXXX")/engine.sock"
uv run --project python --locked --extra postgres quant-engine \
  --postgres-service bybit-quant-compose-market \
  --capability-socket "$ENGINE_SOCKET" --symbols BTCUSDT ETHUSDT \
  --telemetry-port "${BYBIT_QUANT_OTLP_PORT:-4318}"
```

Use `uv run --project python --locked --extra postgres quant-engine-health --capability-socket "$ENGINE_SOCKET"` to check readiness and `docker compose logs collector` to inspect the latest telemetry batches. For DSH, set `engineCapabilitySocket` to the same path and `telemetryPort` to the Collector port in the plugin configuration. [Private socket setup](engine-service.md#http-observation-and-lifecycle) · [Runtime metrics](engine-service.md#opentelemetry-metrics)

## Monitor the local runtime

Open Prometheus at `http://127.0.0.1:9090/alerts` or use the configured host port. Alerts are evaluated locally. The rules expect the public market engine to publish telemetry and evaluate optional execution owners only while their samples are fresh. The history volume uses seven-day and 256 MiB block-retention policies. [Alert rules](../../infra/prometheus/alerts.yml) · [Prometheus retention](https://prometheus.io/docs/prometheus/3.13/configuration/configuration/#tsdb)

Use these queries in the Prometheus expression browser. Filter by `job` for the service role and by `instance` for a specific engine process. A missing order or reconciliation series is expected before the corresponding owner reports that evidence.

| View | PromQL |
|---|---|
| Public market readiness | `bybit_quant_runtime_ready_ratio{job="bybit-quant-market"}` |
| Account observer readiness | `bybit_quant_runtime_ready_ratio{job=~"bybit-quant-(demo\|testnet\|mainnet)_owner"}` |
| Ingress backlog and market lag | `bybit_quant_market_queue_depth` and `bybit_quant_market_exchange_lag_max_seconds` |
| RSS and CPU | `bybit_quant_process_memory_rss_bytes` and `deriv(bybit_quant_process_cpu_user_seconds[1m]) + deriv(bybit_quant_process_cpu_system_seconds[1m])` |
| WebSocket status and reconnects | `bybit_quant_websocket_healthy_ratio` and `bybit_quant_websocket_reconnects` |
| Local HTTP p95 latency in seconds | `histogram_quantile(0.95, sum by (job, le) (rate(bybit_quant_http_server_duration_seconds_bucket[5m])))` |
| Bybit read limits | `bybit_quant_bybit_read_throttles_total` grouped by `outcome` |
| Native order latency and rejection rate | `bybit_quant_orders_native_acceptance_last_milliseconds` and `bybit_quant_orders_rejection_rate_ratio` |
| Reconciliation and risk events | `bybit_quant_reconciliation_failed_ratio` and `bybit_quant_risk_events_total` |
| Strategy and Agent state | `bybit_quant_strategy_runtime_readiness_ratio`, `bybit_quant_agent_background_state_ratio` and `bybit_quant_agent_research_state_ratio` |

When telemetry is missing, check the Collector logs and run `quant-engine-health` against the engine's broker before interpreting historical values. A runtime readiness alert depends on a fresh observation. Last order latency is a recorded event measurement and can stay visible between orders. Use the owner readiness and risk procedures for operational decisions. [Runtime metric semantics](engine-service.md#opentelemetry-metrics)

## Stop or recover

Stop the host workers before a planned database shutdown. `docker compose down` removes the containers and retains both volumes. Restore an identified logical backup into a separately provisioned empty database and verify its revision and records before switching a service profile. Keep the original database volume and established bootstrap credentials available for rollback. [Logical backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)
