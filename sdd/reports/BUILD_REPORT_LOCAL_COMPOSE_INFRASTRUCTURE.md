# Local Compose infrastructure verification

On 2026-11-26, the root Compose manifest started PostgreSQL 17.12 and OpenTelemetry Collector 0.166.0 in a dedicated Linux arm64 Colima environment. The image references use verified multi-platform registry digests. PostgreSQL uses a project volume and a file-mounted bootstrap credential. Both ports publish on loopback. The market engine and DSH Host run as ordinary host processes and use their existing capability socket. [Design](../features/DESIGN_LOCAL_COMPOSE_INFRASTRUCTURE.md) · [Runbook](../../docs/runbooks/local-compose.md) · [Machine-readable receipt](evidence/local-compose-infrastructure-2026-11-26.json)

The Docker guest's direct registry pull exited 1 during anonymous authentication because of a TLS timeout. The rehearsal fetched the official indexes and arm64 image content from the host, verified the content against the pinned digests and loaded both archives into the isolated daemon. The guest intentionally had no host directory mount. The rehearsal supplied the manifest's bind-mounted Collector configuration and scratch password file at their resolved guest paths, then ran the same Compose manifest. [PostgreSQL release](https://www.postgresql.org/docs/17/release-17-12.html) · [Collector release](https://github.com/open-telemetry/opentelemetry-collector-releases/releases/tag/v0.166.0) · [Compose file secrets](https://docs.docker.com/compose/how-tos/use-secrets/)

## Runtime verification

| Command or probe | Exit | Observed result |
|---|---:|---|
| `docker compose config --quiet` and validation of the JSON render | 0 | Both services published on `127.0.0.1` and honored explicit port overrides. The render used a password file reference. Omitting the required path exited 1. |
| `docker image load --platform linux/arm64` and `docker compose up -d --wait --pull never` | 0 | Both digest-pinned services started and the PostgreSQL TCP health check passed. |
| `python -m quant_data.migrations --postgres-service compose-admin --confirm-database bybit_quant --confirm-schema public --from-revision base` | 0 | The empty database migrated to `0026_candidate_validation`. A wrong password was refused. The market role could write projections and was denied row deletion and revision changes. |
| Wheel-installed `quant-engine` with the market libpq service and OTLP enabled | 0 | Public Testnet BTCUSDT and ETHUSDT observations reached the database. The Collector received queue depth, readiness, RSS and HTTP latency metrics. |
| `docker compose stop -t 2 postgres` and `docker compose start postgres` | 0 | The engine entered degraded state during the outage. The same engine process recovered readiness and resumed projection writes after PostgreSQL returned. |
| Official DSH `0.2.2-rc.5` CLI Bundle installation, Playwright Web probe and official removal | 0 | The authenticated engine API in the disposable Web Profile returned HTTP 200 with `ready=true` and `executionReady=false`. The Collector received background Agent and research state metrics from the installed Host. |
| `pg_dump --format=custom` and `pg_restore --single-transaction --exit-on-error` | 0 | A separate database restored with equal projection rows and schema revision. The receipt includes the dump checksum. |
| `docker compose down` and a second `docker compose up -d --wait --pull never` | 0 | The existing volume retained matching projections and revisions in both the source and restored databases. |
| `colima --profile bq-sandbox-check stop` | 0 | The isolated test VM stopped after the rehearsal removed its test services and volume. |

## Workspace verification

| Command | Exit | Observed result |
|---|---:|---|
| `pnpm run check` | 1 | The initial run stopped when PyPI did not respond within pip-audit's 15-second read timeout. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | The retry completed the workspace gate. npm and pip audits reported no known vulnerabilities. Python finished with 833 passed, 35 skipped and 459 warnings. The opt-in PostgreSQL matrix has a separate receipt. [PostgreSQL matrix](BUILD_REPORT_POSTGRESQL_RESEARCH_RUNTIME.md) |
| `pnpm run sbom` and `pnpm exec nx run quant-data:sbom` | 0 | CycloneDX inventories contain 234 npm and 100 Python components. |
| `docker compose config --quiet`, `git diff --check` and `pnpm run security:secrets` | 0 | The Compose manifest rendered, the tracked diff passed whitespace checks and the worktree secret scan passed with redacted diagnostics. |

## Remaining acceptance

The verified scope is local public market ingestion, local runtime telemetry, and recovery in a disposable installation. The intended DSH Profile, signed venue execution, hosted CI and release publication remain open. [Current architecture acceptance](ARCHITECTURE_IMPLEMENTATION_AUDIT_2026-11-19.md#current-acceptance-summary)
