# Scoped approval and rollback for a frozen candidate

`quant-engine-research approve-candidate` checks the retained out-of-sample
comparison, isolated replay and confirmed prospective fills. It stores the
exact candidate review and new revision atomically in the existing append-only
ledger. The Testnet owner resolves the approved settings and their delayed
signal inputs from that ledger. An independent execution grant still controls
order authorization. Rollback restores the previous approved decision and
supersedes the candidate roster.

[Design](../features/DESIGN_FROZEN_CANDIDATE_APPROVAL.md) · [Operator workflow](../../docs/runbooks/strategy-research-approval.md#approve-a-frozen-strategy-candidate)

## Retained public-data candidate

The original BTCUSDT candidate was replayed with the six locked workspace
wheels in a pinned Python image, as a non-root user with networking disabled
and a read-only root filesystem. The completed replay matched the complete
stored Lab comparison, including both sets of Nautilus trace digests. The
operator rehearsal issued one approval revision in a disposable ledger and
retained the original prospective simulated fill and isolation attestation.
An attempt using the earlier zero-fill journal was rejected. The approved
revision remained the same. On a matching regime, the selector abstained
with `score_below_minimum`. Its measured out-of-sample Sharpe was about
`-6.4881`, and the rehearsal ledger held zero execution commands.

[Original paper acceptance](BUILD_REPORT_STRATEGY_CANDIDATE_PAPER_TRIAL.md) · [Machine-readable review receipt](evidence/frozen-candidate-approval-2026-11-26.json)

The replay, image metadata, attestation and disposable approval database
are retained locally under
`python/apps/quant-engine/dist/research/strategy-candidate-approval-20261126`.

## Testnet owner and rollback

The SQLite owner fixture rejected altered isolation evidence, preserved the
prior review and then accepted the exact candidate. It used the candidate's
delayed closed-candle window, settled funding and exposure cap alongside a
default strategy. A separate fixture grant produced an actual Nautilus
Sandbox simulated fill of `0.001 BTC`. The owner then stopped. After scoped
rollback the owner restored the default settings and refused the superseded
candidate roster. The actual-archive rehearsal above used an advisory
scope and its negative score prevented strategy selection.

## Verification

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_candidate_strategy_approval.py -k sqlite` | 0 | SQLite review, delayed signal, grant, simulated fill and rollback passed |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/{test_research_approval_process,test_bybit_strategy_plan_process}.py` | 0 | Nine existing approval, native planning and entry fence cases passed |
| `uv export --locked --no-default-groups --all-packages --no-emit-workspace`, `uv build --all-packages --wheel` and `docker --context colima-bq-sandbox-check build` | 0 | Built the pinned Linux reproduction image with all six workspace packages |
| `docker --context colima-bq-sandbox-check run --name bq-candidate-approval-isolation --init --network=none --read-only --cap-drop=ALL --security-opt=no-new-privileges --pids-limit=96 --memory=1500m --cpus=2 --tmpfs /tmp:rw,nosuid,noexec,size=64m bq-frozen-candidate-replay:20261126` | 0 | Produced byte-identical replay output and exited normally. The retained Linux document matched the stored host comparison |
| `quant-engine-research approve-candidate` and `status` on the disposable rehearsal ledger | 0 | Checked the public-data candidate evidence and returned its scoped revision. A separate zero-fill attempt exited 1 and preserved the revision |
| `PSYCOPG_IMPL=python DYLD_FALLBACK_LIBRARY_PATH=/tmp/bq-postgres17.TVsBS3/server/lib /tmp/bq-venue-venv.7w4VoX/bin/python "$run_dir/postgres-ci.py"` | 0 | All 34 CI PostgreSQL cases passed on the isolated 17.12 server, including approval, granted simulated fill and rollback |
| `BybitReadOnlyProvider.settled_linear_funding` against the exact settlement recorded in the public paper evidence | 0 | Returned the original settled value without consulting a credential resolver |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 817 Python passes and 34 PostgreSQL opt-in skips, verified separately above. TypeScript, generated SDK, process, dependency and secret checks passed |
| `pnpm run sbom`, the locked Python SBOM generator and `gitleaks dir --redact --no-banner` on the packed Bundle | 0 | Regenerated 234 npm and 99 Python components. The Bundle scan found zero leaks |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` on DSH `0.2.2-rc.5` and `0.2.3-alpha.2` | 0 | Official installation, upgrade, failed-update restoration and removal preserved temporary state on both channels |

The initial import check found a circular dependency in the funding-path
constant. Moving the constant to the settled-funding reader resolved it.
The native fixture was corrected to use a canonical Unix socket path,
avoid test-only imports on worker startup, and assert the configured
exposure fraction. The isolated replay reran with an init process after
the first container remained marked running after producing its output.

## Remaining acceptance

Target deployment, authenticated venue acceptance and hosted CI remain
separate from the disposable review and native Sandbox coverage.
