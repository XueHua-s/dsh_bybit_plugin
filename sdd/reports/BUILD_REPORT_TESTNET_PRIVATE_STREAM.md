# Authenticated Testnet private stream evidence

Date 2026-11-23. The engine-owned reader verifies the account using the
signed read boundary before WebSocket authentication. It signs the fixed
Testnet private handshake and requires an acknowledgement for the two linear
topics. The connector denies redirects and disables ambient proxies and wire
logging. The reader projects bounded order and execution fields into the
existing private-event evidence type. The project now requires the existing
WebSocket lock at major version 15 for explicit proxy control.

The stream owner monitors application-level heartbeat, owns one bounded buffer
per generation, and reconnects with backoff. Disconnect, heartbeat failure
and overflow after readiness invalidate preflight and advance the durable
generation. Events pending reconciliation protect the account. The signed
REST join takes place outside the socket loop. A change to the observed
buffer before commit rejects the proposed revision, and the owner protects
before returning from an observation race during commit. The order ledger
remains responsible for identity and reservation settlement.

| Verification | Exit | Result |
|---|---:|---|
| `uv lock --project python --offline` | 0 | Updated the WebSocket dependency floor. Locked version remained 15.0.1. |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_private_stream.py python/apps/quant-engine/tests/test_bybit_admission.py python/packages/quant-execution/tests/test_bybit_http_provider.py python/packages/quant-data/tests/test_reconciliation_store.py` | 0 | 50 passed. Fixtures proved HMAC, topic acknowledgement, joined event persistence and original-ID settlement, duplicate replay, a REST/event race, reconnect, auth rejection, heartbeat loss and overflow. |
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff and Pyright passed. An initial Pyright run found a protocol signature mismatch (exit 1). The send method in the shared interface is now positional-only and compatible with both connectors. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript, SDK, Bundle and tooling checks passed. |
| `pnpm security:deps` | 0 | No known dependency vulnerabilities reported. pip-audit skipped the six editable workspace distributions. |

The Bybit protocol details were verified against the official
[connection guide](https://bybit-exchange.github.io/docs/v5/ws/connect),
[order topic](https://bybit-exchange.github.io/docs/v5/websocket/private/order)
and [execution topic](https://bybit-exchange.github.io/docs/v5/websocket/private/execution).
The test used injected sockets and a signed-read fixture. Live credential
provisioning, wiring the owner into the deployed execution service and signed
venue order response latency remain open.

Final-source `pnpm python:test` exited 0 with 583 passed and 11 warnings
in 66.71 seconds. Both SBOM generation commands, `git diff --check`, and
the scoped redacted Gitleaks scan exited 0.

## 2026-11-29 Live disconnect, in-process recovery and readiness

The Testnet observer opened the actual private WebSocket with the existing OAuth
selection and performed signed REST reconciliation. The probe ended its own first TCP
connection and held the second connection briefly while observing the offline state.
The same worker authenticated and subscribed again. The compiled DSH Host client
read both states through the private local observation capability. Anonymous reads
returned 401. [Bybit private stream guide](https://bybit-exchange.github.io/docs/v5/ws/connect)

| Verification | Exit | Result |
| --- | ---: | --- |
| `quant-engine-bybit-owner preflight --environment testnet --profile-ref testnet-oauth --symbol BTCUSDT --oauth-credentials-file <existing> --expected-uid <selected>` | 1 | Signed preflight returned `ip_binding_missing`, `permissions_unknown_or_excessive` and `funds_observed_positive: false`. The credential record matched its original bytes. |
| `python/.venv/bin/python <scratch>/reconnect-proof.py baseline` using the owner bootstrap, the production connector, a temporary migrated SQLite database and an OTLP receiver | 0 | Live socket health and book availability changed from true to false to true. The baseline OTLP payload omitted `runtime.ready` in all three phases. |
| `python/.venv/bin/python <scratch>/reconnect-proof.py fixed` under the same conditions | 0 | Testnet advanced from generation 1 to 2 with one reconnect and from reconciliation revision 1 to 2 after recovery. The Host withheld the book while disconnected. `runtime.ready` reported 1, 0, 1 and then 0 on SIGTERM. RSS, CPU and venue read latency were present. The observer stayed protected, removed its capability socket on exit, and left the OAuth record intact. |
| `python/.venv/bin/python -m pytest -q --tb=short python/apps/quant-engine/tests/test_operator_telemetry.py python/apps/quant-engine/tests/test_bybit_private_stream.py` | 0 | Eight passed, one skipped. Existing subprocess fixtures cover the recovered Testnet and Mainnet readiness metrics and the final Testnet shutdown sample. |
| Isolated `docker compose up -d --no-deps --wait prometheus collector`, `promtool check rules` and `python/.venv/bin/python <scratch>/compose-reconnect-proof.py fixed` | 0 / 0 / 0 | Forwarded the real observer's four OTLP samples from the test receiver to the repo's pinned Collector. Prometheus returned `1 → 0 → 1 → 0` for the Testnet owner series. The two-container project and its temporary metrics volume were removed with Compose. |
| Pinned container `promtool test rules /etc/prometheus/alerts.test.yml` | 0 | The repository's monitoring-rule fixtures passed in a network-disabled container. |
| `UV_OFFLINE=1 uv build --project python --package bybit-quant-engine --wheel --offline` | 0 | The wheel contains the byte-matching owner runtime, bootstrap and telemetry modules. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official isolated lifecycle passed install, upgrade, rollback after invalid update, downgrade and uninstall. The fixture's OAuth, strategy and trade-history records were preserved. |
| Isolated PostgreSQL 17.12 with the CI migration, paper metrics and two Testnet ownership test selectors | 1 / 0 | The first run could not import a libpq wrapper. A temporary environment with matching Psycopg binary 3.3.8 passed all 13 checks, including preservation of the original native fill and fencing on database ownership loss. The database container was removed. |
| `pnpm run sbom`, isolated `pnpm exec nx run quant-data:sbom --skip-nx-cache` and `gitleaks dir` over the extracted engine wheel | 0 / 0 / 0 | Regenerated 234 npm and 107 Python components without local filesystem references. The wheel scan found no secrets. |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | Workspace build, strict type checks, formats, lint, API contracts, process tests, dependency audit and secret scan passed. Default Python suite reported 1,036 passed and 53 skipped in 704.54 seconds, with existing dependency warnings. |

The real Testnet account still needs to pass order admission before order submission,
post-fill reconciliation, and release. [Readiness design](../features/DESIGN_OPERATOR_TELEMETRY.md#testnet-私有流恢复时的就绪指标)
