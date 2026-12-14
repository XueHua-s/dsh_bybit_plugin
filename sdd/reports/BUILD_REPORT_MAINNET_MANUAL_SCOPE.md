# Manual approval scope · 2026-12-14

## Build

The owner validates the independent manual selection before taking a lease. The single-symbol policy parser and full observation session each retain exact binding. The launcher preserves repeated observation flags and forwards the manual selection separately. Order or proposal sockets and unattended strategies are incompatible with this mode.

## Verification

| Command | Exit | Evidence |
| --- | --- | --- |
| `python/.venv/bin/python -m pytest -q python/apps/quant-engine/tests/test_bybit_mainnet_{launcher,control_process,owner,preflight}.py --tb=short -rs` | 1 | The default fixture was flat. Switched to an existing position fixture and asserted the actual position before testing a conflicting policy. |
| Same command with `BYBIT_QUANT_TESTNET_HOST_PROBE=1` | 1 then 0 | The first assertion counted restart invalidations as approvals. Require invalidation evidence and exactly one prepare event, zero grants and zero commands. Final run passed 52 tests. Three PostgreSQL variants skipped because no isolated database was configured. |
| `python/.venv/bin/ruff check python/packages python/apps` and `python/.venv/bin/ruff format --check python/packages python/apps` | 0 | Fixed a nested scope check and import order before the final run. |
| `python/.venv/bin/pyright --pythonpath python/.venv/bin/python -p python python/packages python/apps` | 0 | No errors or warnings. Repeated on edited files after extending launcher coverage. |
| `uv build --offline --wheel --out-dir "$CHECKS/wheels" python/apps/quant-engine` | 0 | Installed separately using the same dependency versions as the observer. |
| `pnpm run security:secrets`, `pnpm audit --audit-level high`, `pip-audit --skip-editable --timeout 60` | 0 | No findings. The Python scan used the locked workspace extras. |
| `pnpm run sbom --output "$CHECKS/sbom.cdx.json"` and `python python/packages/quant-data/scripts/sbom.py` in an isolated output directory | 0 | Python SBOM identical. The raw npm comparison exited 1 due to the generation timestamp. Component comparison exited 0 for all 237 components. |
| `git diff --check` and `git fetch --quiet origin codex/bybit-ai-quant-sdd` | 0 | Release review against the existing feature branch. No remote divergence at review. |

The workspace deliberately overrides the Nautilus fsspec pin. `uv pip check` exits 1 for the documented conflict in both runtime dependency sets. Keep the security override as recorded in the workspace policy.

## Handoff

The isolated process check exercises observation, scope rejection, protected preview and return to observation on the same database. It authenticates the observation and control connections separately. The operator runbook covers activation and restoration. The local operational record, reviewed policy and database backup remain outside source control.

The desktop check used protected status, independent connection handshakes and read-only ledger comparison. The first service start exited before serving and a second start succeeded. Human approval, external order entry and unattended trading remain outside this verification. No schema migration or DSH bundle publication is required.
