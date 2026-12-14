# Authenticated market and research engine

The independent Python listener now authenticates market and research requests before reading their bodies. The market principal is issued by the existing same-user Unix socket broker after the launcher binds its loopback port. The generated OpenAPI and SDK describe the protected endpoints. DSH profiles supply the nonsecret `engineCapabilitySocket` using the plugin configuration or a DSH overlay. Headless operators can use `quant-engine-health` without handling the bearer.

## Installed service rehearsal

Installed the locked Python workspace as non-editable wheels and launched its console scripts from a temporary `launchd` user service. The service read BTCUSDT and ETHUSDT from public Bybit Testnet WebSocket and persisted both projections. Anonymous health and research requests received 401. A request with the correct capability and the wrong HTTP authority received 403. Authenticated market data and health received 200. An attempted second listener exited 2 before publishing a socket.

Unloading and reloading the user service left both projections readable. The replacement worker became ready and refused the old capability. Both shutdowns removed the private socket. Process logs contained neither capability. The rehearsal job and its files were removed. [Apple LaunchAgent lifecycle](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html)

In the same rehearsal, the official DSH CLI installed the packed Bundle into a disposable Web Profile. A launcher overlay pointed the Host at the service's private socket. The installed Web route returned 401 without a browser session. An authenticated browser request returned ready public Testnet market health from `quant-engine`. The official CLI removed the Bundle after the probe. [Public rehearsal receipt](evidence/market-engine-authentication-2026-11-26.json)

An official OpenTelemetry Collector `0.164.0` received actual market queue depth, exchange lag, RSS, CPU, WebSocket reconnect, HTTP latency and readiness metrics from the supervised market process. The Collector received only loopback traffic and its output contained neither capability. [Collector release](https://github.com/open-telemetry/opentelemetry-collector-releases/releases/tag/v0.164.0)

## Verification

| Command | Exit | Result |
| --- | ---: | --- |
| `UV_PROJECT_ENVIRONMENT=<temporary runtime> uv sync --project python --locked --no-editable --no-dev --all-packages --python 3.12` | 0 | Installed workspace wheels, including Alembic resources and the health probe. |
| `launchctl bootstrap` and `bootout` for the temporary market job with `quant-engine-health` | 0 | Two ready startups, authorization and token rotation checks, durable market projection and clean shutdown. Earlier probes corrected a table name and waited for asynchronous job removal. |
| `dsh plugin --profile web add`, `dsh --profile web --patch ...` with an authenticated Web probe, and `dsh plugin --profile web remove` | 0 | Installed DSH returned readiness from the live public Testnet engine. Earlier integrated attempts retried public feed startup and corrected the Web assertion. |
| `otelcol validate --config=...` and `otelcol --config=...` | 0 | Verified the release SHA-256 and received the expected live metric set. |
| `pnpm run sdk:generate` and the OpenAPI, generated SDK and full workspace gates | 0 | The market contract declares the bearer scheme and 401/403 for every API operation. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pytest` for the built Host strategy and research Lab process tests | 0 | Both started the actual Python broker and verified authenticated requests through the Host. |
| `pytest -q` with the exact PostgreSQL selectors from `.github/workflows/ci.yml` | 0 | 35 passed on isolated PostgreSQL 17.12. The first run revealed fixture path and import changes that were corrected. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 819 Python passes and 35 skips, plus the TS, OpenAPI, SDK, security, Bundle and build gates. The earlier runs found a missing Host fixture broker and an intermittent sandbox fixture deadline. |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` | 0 | Official lifecycle passed on DSH `0.2.2-rc.5` and `0.2.3-alpha.2` using disposable profiles. |
| `pnpm run sbom` and `python python/packages/quant-data/scripts/sbom.py` with the locked audit environment | 0 | Regenerated both SBOMs. |

## Remaining acceptance

The new loopback API requires explicit socket configuration for existing DSH Profiles. This rehearsal verified recovery after a graceful stop. A later rehearsal verified automatic recovery after a broker-managed socket was left behind by SIGKILL. The intended deployment Profile, signed venue acceptance, and current hosted CI remain open. [Deployment runbook](../../docs/runbooks/engine-service.md#http-observation-and-lifecycle) · [Crash recovery](BUILD_REPORT_CAPABILITY_BROKER_RECOVERY.md)
