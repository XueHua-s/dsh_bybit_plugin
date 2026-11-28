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
