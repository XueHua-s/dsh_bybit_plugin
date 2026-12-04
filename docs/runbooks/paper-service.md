# Synthetic internal-paper service

This optional service runs a real Nautilus TradingNode/Sandbox in a spawned
process, with server-owned synthetic BTCUSDT finite depth and a linear-perpetual
margin account. It connects to no exchange and uses no exchange credentials.
Only LIMIT proposals are supported. The separate DSH native-paper Tools and
card use this service; legacy `quant_paper`, AI books and `bybit_trade` retain
their existing paths. The normal `quant-engine` application remains two read-only routes.

For a research trial using fresh public Testnet quotes, use the separate
[strategy research CLI](strategy-research-approval.md#run-a-prospective-internal-paper-trial).

Native/service/SDK scoped ACCEPTs and the actual built-SDK→CLI process receipt
are in `sdd/reviews/REVIEW_PAPER_{NATIVE,ADMISSION,SDK}_2026-11-17.md` and
`sdd/reports/PAPER_SDK_PROCESS_E2E_2026-11-17.md`. The E2E proves native fills,
later orders in the same process, durable identities, SDK-close independence,
cleanup and protected restart. It does not establish full product acceptance.
The current built-Host→private broker→SDK→CLI→native-process receipt is
[`DSH_PAPER_PROCESS_E2E_2026-11-17.md`](../../sdd/reports/DSH_PAPER_PROCESS_E2E_2026-11-17.md).
Its post-dispatch503 check deliberately substitutes a failed response after a
real service202, then queries the original request to recover durable/native
identity. It is fault injection, not an observed natural production failure.
Installed DSH owner/authentication, browser interaction and official Plugin
Manager upgrade preservation remain pending; mock carrier and SSR tests do not
replace those receipts.

## Prerequisites and database boundary

Run from the repository root with the locked uv environment:

```sh
uv sync --project python --locked
uv run --project python --locked quant-engine-paper --help
```

The CLI requires either `--database` or `--postgres-service`, `--session` and exactly one of
`--capability-socket` or `--capability-fd`; optional
`--host` defaults to numeric loopback `127.0.0.1`, `--port` to 8766. Non-loopback
hosts are rejected. The database must already be migrated; startup never applies
migrations. Use a new explicitly temporary database for this fixture. For an
existing durable database, identify its environment, stop all consumers, and use
the protected backup/candidate upgrade flow; never substitute a production path
into this example. Packaged Alembic resources include revision 0004.

## PostgreSQL storage and protected restart

Configure a libpq service named `bybit-quant-paper` for an explicitly migrated
database. Use a direct connection or a session-pooled connection so PostgreSQL
can retain the ownership lock for the process lifetime. Two libpq service
names that resolve to the same database share the lock. The migration and
backup procedures also apply to the PostgreSQL database. [Connection service files](https://www.postgresql.org/docs/17/libpq-pgservice.html) · [PostgreSQL recovery procedure](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

```sh
uv sync --project python --locked --extra postgres
uv run --project python --locked --extra postgres quant-engine-paper \
  --postgres-service bybit-quant-paper --session native-paper-demo \
  --capability-socket "$PAPER_PRIVATE_SOCKET"
```

Set `PAPER_PRIVATE_SOCKET` to an unused path in a private directory as described
below. If PostgreSQL drops the owner connection, the service protects the native
worker and refuses new orders. Restarting with the same session preserves the
original receipts and leaves the session protected. Create a new session ID
when starting a new synthetic run. Order and risk metrics use the committed
PostgreSQL projection when `--telemetry-port` is configured.

## Private broker mode for DSH

Broker mode is POSIX-only. The service reserves its numeric loopback HTTP
listener before making a process-memory capability available through the private
Unix socket. The dedicated final directory must be canonical, same-user and 0700;
the socket is 0600. Use an absolute socket path no longer than 100 encoded bytes,
with no symlink components. On macOS use `/private/tmp` for the canonical path.
The broker can recover a verified socket after a crash. It preserves legacy or
unrecognized paths for operator inspection. Same-user processes share this local
trust boundary. [Socket recovery rules](engine-service.md#http-observation-and-lifecycle)

This recipe creates only a new temporary database and migration backup, then
runs the broker service in the foreground. Run from the repository root after
the locked sync above; 8766 must be available. Keep the resulting directory and
database separate from user data.

```sh
paper_tmp_root="/tmp"
if [ "$(uname -s)" = "Darwin" ]; then paper_tmp_root="/private/tmp"; fi
paper_demo_directory="$(mktemp -d "${paper_tmp_root%/}/bqp-demo.XXXXXX")"
paper_demo_directory="$(cd "$paper_demo_directory" && pwd -P)"
uv run --project python --locked python - "$paper_demo_directory/synthetic-paper.sqlite" <<'PY'
import sqlite3
import sys
from pathlib import Path

from quant_data.migrations import upgrade_sqlite

database = Path(sys.argv[1])
with sqlite3.connect(database) as connection:
    connection.execute("PRAGMA user_version=0")
upgrade_sqlite(database)  # Explicit protected migration of this new temporary target only.
print("temporary_paper_database_migrated")
PY
printf 'Private paper socket: %s/session.sock\n' "$paper_demo_directory"
uv run --project python --locked quant-engine-paper \
  --database "$paper_demo_directory/synthetic-paper.sqlite" \
  --session native-paper-demo --host 127.0.0.1 --port 8766 \
  --capability-socket "$paper_demo_directory/session.sock"
```

The foreground service initially reports idle; launching it does not start the
native fixture or submit an order. It provisions an in-memory
`builtin-synthetic` market (BTCUSDT bars and fixture-owned selector evidence)
from the canonical internal-paper config. The bootstrap takes its inputs from
that config. Configure the following
**nonsecret** fields
through supported DSH plugin controls, using the exact socket path printed above:

| Setting                 | Value                                                                   |
| ----------------------- | ----------------------------------------------------------------------- |
| `paperBaseUrl`          | `http://127.0.0.1:8766`                                                 |
| `paperSessionId`        | `native-paper-demo`                                                     |
| `paperCapabilitySocket` | Printed absolute path ending in `/session.sock`                         |
| `paperControlEnabled`   | `false` by default; explicit `true` enables synthetic start/stop/submit |
| `paperFixtureId`        | Defaults to the `builtin-synthetic` bundle provisioned by this service  |

Absent socket/session configuration disables integration; partial or malformed
configuration fails closed. Do not edit managed Harness profiles or copy the
commented Bundle example into managed files. The Host obtains a fresh capability
in memory for each operation, binds it to the exact session/origin and validates
every successful response. It never discovers a token from configuration,
environment, argv, files, browser storage, model arguments or exchange credentials.
The service token is not a Bybit API key. Do not print, export or persist it.

The five Tools are `quant_get_paper_status`, `quant_start_paper`,
`quant_stop_paper`, `quant_submit_paper_order` and `quant_get_paper_command`.
Tools cannot select the session, origin, socket, account, risk policy or balance.
The authenticated `GET /api/v1/trading/fixtures/builtin-synthetic` and
`POST /api/v1/trading/ai-cycles` routes are available to the internal-paper
Host facade; the latter accepts an abstain or a fixture-bound decision and
persists the receipt under its original request ID for recovery. A service
started without the trusted bootstrap registry keeps these routes unavailable.
Set `aiBackgroundEnvironment` to `internal_paper` and explicitly enable
`aiBackgroundLoopEnabled` to use the scheduled paper decision workflow. The
scheduled Agent receives only the fixture brief and correlated decision tools.
Start the synthetic service before enabling that workflow. While the session
is running, the paper owner refreshes the built-in fixture on its 60-second
evidence cadence. It publishes each immutable snapshot after the same native
worker confirms the quote. Starting the worker after a long idle period seeds
it with current evidence. A new proposal using a retired snapshot is rejected.
The original request ID and payload still recover its durable receipt after
refresh. The evaluator starts a fresh service for each model acceptance case.
[Run the internal-paper evaluation](strategy-research-approval.md#evaluate-the-dsh-internal-paper-cycle)

The `Native internal paper / 原生内部模拟` card is an observation-only dashboard:
the owner-authenticated `/api/bybit-quant/paper` bridge exposes status reads only,
with no browser Start, Stop or order-submission route. Initial state is Not
checked. There is no background polling or automatic mutation retry. Start/Stop
remain model-facing Tool operations behind explicit paper configuration and
default-off control opt-in; chart filters never select a paper or exchange
instrument. Unmounting or unloading DSH cancels its requests without stopping
the service.

Use Ctrl-C or SIGTERM to close the foreground service. Successful cleanup requires
the broker socket and HTTP listener to close and the native child to be reaped;
an exit code alone is insufficient. The broker removes only the socket inode it
created and leaves the dedicated directory, temporary DB and backup intact.
Unexpected/unclean/nonflat restart remains protected without balance reset or
automatic resubmission. Retained capability state cannot be reused by the Host:
it resolves the broker anew for every operation, with no credential fallback.

## Independent capability descriptor mode

A trusted launcher creates one ephemeral synthetic capability in memory, writes
its **raw bytes without a newline** to a private pipe, closes the write end, and
passes the read FD using `subprocess.Popen(pass_fds=...)`. The FD must be≥3 and
must be a FIFO. The loader consumes/closes it;32–128 printable non-space ASCII
bytes are accepted. The capability is scoped to that configured session and
supports observation/control. No capability fallback exists in argv, environment
or configuration files. `--capability-fd` contains only the numeric FD.

The client supplies `Authorization: Bearer <capability>` from its trusted memory
provider, never from a model argument. Never print/copy the actual value. The
SDK process E2E passed it to the Node client through private stdin and checked
captured outputs against the in-memory value before printing allowlisted results.

This bounded launcher recipe uses the verified CLI/FD protocol, a disposable DB,
no exchange credentials, and no order submission. It starts and stops the native
fixture once. An independent reviewer extracted this exact Python block, parsed it and ran
the no-submit start/stop recipe with the locked environment: exit0 and only
`synthetic_native_start_stop_ok` output. The E2E report retains that receipt;
external PID/listener cleanup observations come from its separate process probe.

```sh
uv run --project python --locked python - <<'PY'
import os
import secrets
import signal
import socket
import sqlite3
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
from quant_data.migrations import upgrade_sqlite

with tempfile.TemporaryDirectory(prefix="quant-paper-runbook-") as directory:
    database = Path(directory) / "synthetic-paper.sqlite"
    with sqlite3.connect(database) as connection:
        connection.execute("PRAGMA user_version=0")
    upgrade_sqlite(database)  # protected backup and candidate upgrade, temporary target only
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    capability = secrets.token_urlsafe(48).encode("ascii")
    read_fd, write_fd = os.pipe()
    os.write(write_fd, capability)
    os.close(write_fd)
    process = subprocess.Popen(
        [sys.executable, "-m", "quant_engine.paper_bootstrap",
         "--database", str(database), "--session", "runbook-paper",
         "--capability-fd", str(read_fd), "--host", "127.0.0.1", "--port", str(port)],
        pass_fds=(read_fd,), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
    )
    os.close(read_fd)
    try:
        with httpx.Client(base_url=f"http://127.0.0.1:{port}", timeout=8,
                          follow_redirects=False,
                          headers={"Authorization": "Bearer " + capability.decode("ascii")}) as client:
            deadline = time.monotonic() + 12
            while True:
                try:
                    response = client.get("/api/v1/trading/status")
                    if response.status_code == 200:
                        break
                except httpx.TransportError:
                    pass
                if process.poll() is not None or time.monotonic() >= deadline:
                    raise RuntimeError("paper_startup_unavailable") from None
                time.sleep(0.05)
            session = {"environment": "internal_paper", "session_id": "runbook-paper"}
            started = client.post("/api/v1/trading/start", json=session)
            if started.status_code != 200 or not started.json().get("ready"):
                raise RuntimeError("paper_native_not_ready") from None
            stopped = client.post("/api/v1/trading/stop", json=session)
            if stopped.status_code != 200 or stopped.json().get("native_process_alive"):
                raise RuntimeError("paper_stop_not_confirmed") from None
            print("synthetic_native_start_stop_ok")
    finally:
        if process.poll() is None:
            process.send_signal(signal.SIGTERM)
        try:
            process.wait(timeout=12)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=3)
            raise RuntimeError("paper_shutdown_failed") from None
PY
```

Forced kill is a failure outcome. An exit code of-15 alone does not prove clean
shutdown; require native PID disappearance and listener closure as in the E2E.
A client close does not stop the service/native process. Native parent-death
watchdog containment was separately probed, including a blocked native loop;
SIGKILL is not graceful shutdown or durable recovery.

## Authenticated routes and uncertain results

| Method/path                                            | Purpose                                                            |
| ------------------------------------------------------ | ------------------------------------------------------------------ |
| `GET /api/v1/trading/status`                           | Session readiness/protection and native process state              |
| `POST /api/v1/trading/start`                           | Start the explicitly configured synthetic session                  |
| `POST /api/v1/trading/stop`                            | Freeze admission and stop native owner; does not flatten positions |
| `POST /api/v1/trading/commands`                        | One synthetic LIMIT proposal with stable request identity          |
| `GET /api/v1/trading/commands/{command_id}`            | Durable scoped command state                                       |
| `GET /api/v1/trading/commands/by-request/{request_id}` | Resolve a lost submit response using its original identity         |

The generated SDK uses the separate `contracts/openapi/quant-paper.v1.json`.
No mutation is automatically retried. After ambiguous timeout/cancellation or
mutation503, the SDK returns `outcome_uncertain` with the original recovery identity;
query the original request/status before further action; do not generate a new
request ID and resubmit. Same request/payload retains identity; changed payload
conflicts. Caller cannot provide balances, risk policy, truth snapshots or
leverage. Origin-bearing control requests are rejected.

Finite fixture depth and its timestamp expire; startup does not promise an
indefinitely fresh market. Wallet tracks collateral plus realized PnL minus
fees, not opening notional. Risk uses native marked equity and conservative
available equity; inconsistencies protect admission. Public status deliberately
does not expose wallet/equity as wire fields.

Existing/unclean/nonflat sessions restart protected, preserving durable facts
without replay/resubmission or a silently reset balance. A new isolated session
is a separate simulation, not recovery. Reconciliation, reliable event replay,
installed DSH control/authentication acceptance, native Testnet execution and removal of TS exchange
write bypasses remain mandatory future work. Mainnet is not tested or enabled.

## Scoped reproducible checks

```sh
uv run --project python --locked pytest python/apps/quant-engine/tests/test_paper_process.py -q
uv run --project python --locked pytest python/apps/quant-engine/tests/test_paper_capability.py python/apps/quant-engine/tests/test_paper_capability_process.py -q
uv run --project python --locked quant-engine-openapi --paper --output contracts/openapi/quant-paper.v1.json --check
pnpm sdk:check
pnpm exec nx run @bybit-quant/dsh-plugin:test:paper-process --skip-nx-cache
```

The uncached process target builds the actual Host/SDK prerequisites, syncs the
locked Python workspace and runs the temporary migrated-DB fixture. It is a
blocking CI check, separate from the public Testnet network smoke. It sends no
exchange requests or real orders. The normal plugin unit target also runs the
private provider, built-Host and Client card regressions.

Loopback tests need permitted local socket binding. Record denied/missing or
failed checks as such; full root/Python/security/SBOM/release gates are tracked
in `sdd/reports/VERIFY_GATE_2026-11-17.md`.

The authenticated paper status includes `order_observation_latency_ms`.
It is null before the worker's first observed order result. The value is the
last measured interval from local dispatch to consumption of the first
accepted, filled or rejected native event. It includes interprocess transport
and polling delay and is scoped to the current synthetic worker. The
dashboard shows it only after a measurement. Venue latency remains separate.
