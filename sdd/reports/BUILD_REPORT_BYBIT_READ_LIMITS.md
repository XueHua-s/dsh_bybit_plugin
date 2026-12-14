# Bybit read cooldowns and reconciliation recovery

The Python Bybit GET transport observes the venue's cooldown before
sending another read. System-frequency limits defer new connections to
the same origin in the process. V5 code 10006 defers the affected client
route. The usual signed reconciliation path observes the failure, and its
next scheduled read after the deadline can restore the account view.
[Design](../features/DESIGN_OPERATOR_TELEMETRY.md#bybit-rest-rate-limits-and-retry-observations)
[Bybit rate-limit rules](https://bybit-exchange.github.io/docs/v5/rate-limit)

In the isolated Demo CLI fixture, a signed wallet read returned 10006
with a reset timestamp. The authenticated account and book returned 503
while reconciliation was unavailable. The worker restored observation
after the fixture recovered and persisted zero execution commands.
The Collector received the original OTLP batches. Prometheus showed
three outbound limits and 41 local suppressions as separate series.
The venue latency series contained the 186 completed and three limited
requests. Readiness went from 0 to 1 in the forwarded batches.
[Metrics receipt](evidence/bybit-read-limits-2026-11-29.json)

| Command | Exit | Observed result |
| --- | ---: | --- |
| Ruff format and targeted test collection on the first implementation | 2 / 4 | A bare exception reraising expression with a cause was invalid Python. It was replaced with a named, sanitized exception before validation. |
| `uv run --project python --locked --no-sync ruff check`, Ruff format check, and targeted Pyright | 0 / 0 / 0 | Changed transport, exporter and test sources passed. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked --no-sync pytest -q --tb=short` on the read limits, HTTP provider, Demo owner and operator telemetry suites | 1 | 34 passed, one skipped. A separate native-owner telemetry fixture timed out awaiting its mock Mainnet observation. The new read-limit and Demo cases passed. |
| `uv run --project python --locked --no-sync pytest -q --tb=short python/apps/quant-engine/tests/test_operator_telemetry.py::test_native_owners_export_real_reconciliation_without_identity` | 0 | The isolated repeat passed. The test uses in-process venue substitutes for both owners. |
| Disposable Collector and Prometheus `docker compose up -d --no-deps --wait`, followed by forwarding the fixture owner's original OTLP batches and querying Prometheus | 1 / 0 | Compose first required the unused PostgreSQL secret path even without starting PostgreSQL. The retry supplied a private empty placeholder for the excluded service. Both counters and request latency reached Prometheus. The containers and temporary metrics volume were removed. |
| `promtool check config` and `promtool test rules` in the pinned Prometheus container | 0 / 0 | The real configuration loaded its ten rules and the alert fixtures passed. |
| `pnpm exec nx show projects --json` and `pnpm exec nx graph --file=<scratch>` | 0 / 0 | Nx found nine workspace projects and nine workspace dependency edges. The DSH-to-SDK and engine-to-execution edges were present. |
| `uv build --project python --all-packages --wheel --offline`, code inspection and redacted `gitleaks dir` over the extracted wheels | 0 / 0 / 0 | Six wheels built. The four changed runtime modules matched the packaged bytes. There were no credential findings. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`, `pack`, archive validation and credential scan | 0 / 0 / 0 / 0 | Official DSH 0.2.2-rc.5 verified installation, upgrade, failed-update rollback, downgrade and removal in a disposable Profile. The archived Bundle preserved the OAuth and user state fixtures. Its SHA-256 was `d3f2e63fe7154a8e2e4d32052d826df1b911ac4a42ccb8acbd9c45c2f0113d89`. |
| `pnpm run sbom` and `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | Regenerated the npm and Python inventories with 234 and 252 components. |
| Packaged `python -m quant_engine.bybit_operator_launcher preflight` using the existing protected Testnet OAuth selection | 1 | Read-only signed checks took 11.62 seconds and preserved the credential record. Result was `denied` with `ip_binding_missing`, `permissions_unknown_or_excessive` and no positive available funds. The preflight disallowed submission. |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | Build, source, API contracts, SDK, dependency and credential gates passed. Default Python reported 1,043 passed and 57 skipped, including the native-owner telemetry case that passed on the isolated repeat. |

The frozen research window closes on 2026-12-04 at 17:00 UTC. Real
Testnet execution and the post-fill reconciliation remain pending.
[Frozen research plan](BUILD_REPORT_RESEARCH_FROZEN_COHORT.md)
