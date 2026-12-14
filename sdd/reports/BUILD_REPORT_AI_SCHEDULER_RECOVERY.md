# DSH background scheduler recovery

Date: 2026-11-25 · Local implementation and verification. [Design and acceptance](../features/DESIGN_AI_SCHEDULER_RECOVERY.md) · [Operator recovery procedure](../../docs/runbooks/engine-service.md#dsh-background-scheduler-recovery)

The scheduler takes a lease on the configured local Profile state path. It retains its wake-up time, failure budget, latest completed run and original request identities. It writes each original identity before dispatch. A successor only reads the original result while that write is unresolved. A resumed Testnet strategy request remains subject to the current owner status, entry revision and independent approval. The panel health payload and bilingual readiness display show lease contention and request recovery.

The design separates per-cycle receipt bookkeeping, bounded Agent disposal, and Profile persistence from timer and entry policy. Those modules own the identity, file format and lifetime details behind the scheduler's existing API. The local lease has no application schema. The existing Python ownership, Alembic and audit mechanisms continue to own engine state and orders.

## Verification

| Command | Exit | Result |
|---|---:|---|
| `node apps/dsh-plugin/test/ai-scheduler-recovery.ts` | 0 | Actual Node processes competed for one SQLite lease. Killed the owner with a recorded intent, verified no new cycle without the original receipt, and recovered with a fresh cycle identity after backoff. Verified committed cadence, pre-dispatch interruption, the durable three-failure latch and rejection of a malformed checkpoint. |
| `node apps/dsh-plugin/scripts/test-dsh-paper-process.ts` | 0 | Captured the real Host's flushed checkpoint before the Python mutation. The Nautilus paper fixture produced a fill. Reopened the built Host on the captured checkpoint and observed one authenticated GET for the original request, zero writes during recovery and zero new Agent creations before backoff. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py python/apps/quant-engine/tests/test_bybit_strategy_transitions_process.py` | 0 | Six signed-fixture and Nautilus process cases passed. The opt-in PostgreSQL case skipped during this local run. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 BQ_SCHEMA_TEST_PYTHON=/tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-scheduler-postgres-check.py` | 0 | The separately isolated PostgreSQL 17 worker ran the opt-in native Testnet strategy execution case against the built Host. One passed. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | Build, formatting, lint, source and test types, Bundle, SDK and workspace units passed. The scheduler unit covered a deadline expiring while persisting a dispatch marker. |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` with separate temporary Profiles and `DSH_BIN` for `0.2.2-rc.5` and `0.2.3-alpha.2` | 0 on both | Official CLI install, upgrade, downgrade and removal. The Host rejected an invalid upgrade, kept the last valid version, loaded bundled Skills and preserved fixture state. The fixture recorded zero exchange requests. |
| `pnpm run security:secrets`, `pnpm run sbom` and `python python/packages/quant-data/scripts/sbom.py` in the isolated Python environment | 0 | Secret scan passed. The CycloneDX SBOMs contain 234 npm and 99 Python components. |
| `pnpm run security:deps` and `git diff --check` | 0 | The audits reported zero known vulnerabilities. pip-audit skipped six local editable distributions. The Git whitespace check passed. |

The previous repository gate listed unit commands separately in Nx and the app manifest. Nx now calls the package's shared test command so the scheduler and sandbox regressions run through both entry points. Early verification found a missing timer overload in the cleanup helper and a nested pnpm auto-switch failure (`ENOEXEC`). The timer accepts the scheduler's timer callback signature and nested pnpm uses the repository's existing auto-switch settings. One earlier `paper-capability.ts` socket saturation run did not reach four fixture connections. The controlled Docker regression also timed out during ordinary Node fixture startup. The fixture now uses a small shell command and the final gate passed. The first paper recovery fixture attached its observer after the SDK captured Fetch. Moving the observer to the service startup boundary produced the above read-only evidence.

## Open acceptance

The lease coordinates processes sharing a local state path. Hosted CI, the intended DSH Profile and deployment collector, independent model quality, and authenticated venue acceptance remain open. Verification used temporary Profiles, internal simulation and signed venue fixtures. All reports and source changes are in the local worktree.
