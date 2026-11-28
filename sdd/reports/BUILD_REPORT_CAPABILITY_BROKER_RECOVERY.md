# Local capability broker crash recovery

The broker now holds an exclusive filesystem lease throughout its lifetime. It publishes an already-listening socket with a retained inode witness. A successor recovers the names only after establishing ownership of the previous publication and receiving a definite connection refusal. Operator files, unrecognized sockets and live brokers are preserved. The protocol and native owner admission paths continue to issue process-private capabilities within their own scope.

## Process evidence

A wheel-installed Python market engine ran as a temporary macOS user service and delivered BTCUSDT and ETHUSDT data from public Bybit Testnet. A temporary Web Profile installed with the official DSH CLI read live readiness through its private broker. The rehearsal sent SIGKILL to the supervised Python process. `launchd` started a new process from the same service definition. The successor used the same lease inode, issued a fresh capability, kept both stored market projections and refused the previous capability. The existing authenticated DSH Web session reached ready again. Normal teardown removed both socket names and the rehearsal removed the Bundle through the official CLI. [Process receipt](evidence/capability-broker-crash-recovery-2026-11-26.json) · [Apple LaunchAgent lifecycle](https://developer.apple.com/library/archive/documentation/MacOSX/Conceptual/BPSystemStartup/Chapters/CreatingLaunchdJobs.html)

A real synthetic internal-paper process accepted a command and was killed in broker mode. The successor reclaimed the same socket path, returned the original command receipt and started protected with its native worker stopped. A fresh start request received 503. The previous token received 401.

A network-disabled Linux container ran the new publication module as an unprivileged user. It recovered both the staged-only and published states and connected through the newly published name. The test used a 100-byte public path and a 103-byte staged path.

On Python 3.13 the broker opts out of the event loop's automatic pathname cleanup so the inode witness survives until the broker removes both names in order. An installed Python 3.13 wheel recovered a forced exit in the shutdown window with both asyncio and uvloop. [CPython cleanup behavior](https://raw.githubusercontent.com/python/cpython/3.13/Lib/asyncio/unix_events.py) · [uvloop cleanup behavior](https://raw.githubusercontent.com/MagicStack/uvloop/v0.22.1/uvloop/loop.pyx)

## Verification

| Command | Exit | Result |
| --- | ---: | --- |
| `pytest -q --tb=short python/apps/quant-engine/tests/test_paper_capability.py python/apps/quant-engine/tests/test_paper_capability_process.py` | 0 | 44 passed. Coverage includes a competing broker, startup and shutdown crash windows, a mismatched witness and the original synthetic order receipt. |
| `pnpm run python:typecheck` | 0 | No Pyright errors or warnings. |
| `UV_PROJECT_ENVIRONMENT=<scratch> uv sync --project python --locked --no-editable --no-dev --all-packages --reinstall-package bybit-quant-engine` | 0 | Rebuilt the engine wheel and matched the installed publication module byte for byte. The initial sync reused an earlier cached wheel. |
| `docker run --network none --read-only --cap-drop ALL` with the cached Python 3.12 Linux image | 0 | Recovered both states from the exact publication source. |
| Installed Python `3.13.18` using `uv python install 3.13 --no-bin`, then ran `python shutdown313.py` in its locked wheel environment | 0 | Each event loop preserved the witness through interrupted shutdown. The replacement broker authenticated and removed its socket names at shutdown. |
| `launchctl bootstrap`, `launchctl kill SIGKILL`, `quant-engine-health`, and `launchctl bootout` | 0 | Verified automatic process replacement, renewed authentication, persisted data and cleanup. |
| Official `dsh plugin --profile web add`, launcher `--patch`, and `dsh plugin --profile web remove` | 0 | A single authenticated Web session observed both live engine processes. |
| `pytest -q` with the CI PostgreSQL selectors | 0 | 35 passed on local PostgreSQL 17.12. Includes the configured native owner and research acceptance cases. |
| `pnpm run sbom` and `python python/packages/quant-data/scripts/sbom.py` in the audit environment | 0 | Regenerated both dependency inventories. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 827 Python passes and 35 skips, with the TS, Bundle, OpenAPI, SDK, dependency and secret gates passed. Earlier runs intermittently exceeded the successful fake-container test's startup budget. The test now gives successful startup more time and retains the short deadlines used by timeout scenarios. |

## Deployment notes

Use the existing socket path with a canonical same-user directory on a local filesystem. Reserve the `.bq` and `.bq-lock` suffixes and retain the lease between starts. For a legacy socket without a witness, verify that its previous owner is gone before moving that file aside. The intended Profile upgrade, signed Bybit venue acceptance and CI for the delivery commit remain open. [Engine runbook](../../docs/runbooks/engine-service.md#http-observation-and-lifecycle)
