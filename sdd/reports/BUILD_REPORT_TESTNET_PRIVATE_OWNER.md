# Independent Testnet reconciliation worker

Date 2026-11-23. The packaged `quant-engine-testnet` command runs a
private Testnet reconciliation owner independently of Harness. A trusted
launcher sends one credential pair through an inherited FIFO descriptor
under a deadline and size cap. The service binds one profile to a migrated
SQLite database and holds an exclusive operating-system lock for its entire
lifetime. It publishes redacted health, reconnect and reconciliation state.
SIGINT and SIGTERM close the reader and protect the account before releasing
database ownership.

| Verification | Exit | Result |
|---|---:|---|
| `uv lock --project python --offline` | 0 | Package metadata resolved locally. No dependency version changes. |
| `uv run --project python --locked quant-engine-testnet --help` | 0 | Installed console entry point advertises explicit account, database and inherited descriptor options. |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_owner_process.py python/apps/quant-engine/tests/test_bybit_private_stream.py` | 0 | Seven passed. An isolated real subprocess used the actual argument, credential and ownership lifecycle with injected Bybit sockets. It reconciled after reconnect, excluded a competing process, and persisted a protected generation on SIGTERM. A regular descriptor was refused. A replacement process also advanced the generation and resumed reconciliation after its predecessor was killed. |
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff accepted 137 files. Pyright reported no errors. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript, SDK, Bundle and tooling verification passed. |
| `pnpm security:deps` | 0 | No known vulnerabilities reported. pip-audit skipped six editable workspace distributions. |

[Operator instructions](../../docs/runbooks/testnet-reconciliation-owner.md).
The process evidence used temporary SQLite and simulated exchange sockets.
A credential-manager-backed deployment launcher and live Testnet receipt
are still required for production acceptance. The worker is read-only and
does not activate trading or measure a signed venue order response.

A local `uv run --project python --locked python -c <pipe-read-check>`
probe with a synthetic inherited descriptor also exited 0. Both CycloneDX
SBOM generation commands exited 0.

Final-source `pnpm python:test` exited 0 with 586 passed and 11 warnings
in 85.61 seconds. The scoped redacted Gitleaks scan and `git diff --check`
exited 0.
