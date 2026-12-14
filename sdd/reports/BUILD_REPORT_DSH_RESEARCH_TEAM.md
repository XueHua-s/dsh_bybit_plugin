# DSH research team build report

Date: 2026-11-23
Scope: §9 and AT-023, plus the new Host tool registrations under AT-027.
[Implementation design](../features/DESIGN_DSH_RESEARCH_TEAM.md)

## Implementation

The existing background cycle used one DSH Agent. The new `quant_start_research_team`
tool starts an explicit Testnet research job for an eligible symbol. Seven
specialists run in distinct DSH sessions, in batches of at most three. The
Portfolio Manager gets the same public evidence and all accepted specialist
reports in a separate session. Every session receives only the report tool
and its own one-use ticket. The job records the DSH selection passed to the
runtime at creation. Each start reads the current selection.

The Host checks timestamps, supported strategies, core analyst evidence,
entry and exit conditions, stop and target direction, and normalized limits.
The evidence route is loopback only and the market client is pinned to
unsigned Testnet reads. All results are advisory. Host shutdown and timeouts
invalidate pending tickets. Uncertain agent cleanup blocks new jobs in that
Host instance. Checksummed start and terminal records beside the configured
Host state support readback across reloads.

## Receipts

| Command | Exit | Result |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm run typecheck:tests` with the same Nx settings | 0 | Built Host and Client, source and test typechecks, DSH unit suites, Bundle validation, SDK schema and tests, and repository tooling. |
| `node apps/dsh-plugin/test/research-team.ts` | 0 | Eight restricted sessions, bounded parallelism, exact receipt and proposal checks, rejected replay and ticket echo, an untrusted execution instruction inside an analyst report, flat on missing core evidence, terminal readback, stale data, timeout and shutdown. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 node --input-type=module` with the built Host, deterministic Agent handles, and `uv run --project python --locked python -u -c` serving `create_app` through Uvicorn on an ephemeral loopback port | 0 | Public BTCUSDT Testnet inputs and the real local `/api/v1/research/strategy-evidence` implementation produced three indicator frames, 11 ready strategies and eight receipts. The deterministic smoke produced a flat proposal. Ten HTTP calls, zero exchange writes, archive digest `307bc4da9172dbe47451332bf6172262e103b75170c37435b9ca071d7b99d729`. This run preceded the final checks that a specialist cites its matching key and the strategy explicitly supports the requested market. The full deterministic regression exercised those stricter checks. |
| `node apps/dsh-plugin/test/smoke.ts` | 0 | Eight baseline checks and real unsigned Testnet ticker, candle, instrument, depth and funding reads. |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_strategy_evidence_api.py` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check` | 0 | 14 strategy API tests passed and the exported OpenAPI was current. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH CLI `0.2.2-rc.5` installed 1.4.5, upgraded to 1.4.6, downgraded and uninstalled in a temporary home. The official Host tool installed, activated, upgraded, restored after a rejected 1.4.7 candidate, and unloaded the research tools. Synthetic audit, state, and credential hashes matched. |
| `pnpm run python:lint` and `pnpm run python:typecheck` | 0 | Ruff and Pyright passed. |
| `pnpm run python:test` | 1 | 706 passed and 13 failed. The full suite includes native process, timed fixture, and research CLI cases beyond the new Host feature. The isolated repeat of the first two owner process failures also exceeded their five-second subprocess deadlines. A separate timed import used 2.25 seconds of CPU time over 5.22 seconds wall time during the run. |
| `uv run --project python --locked pytest -q --lf --lfnf=none --tb=short python/packages python/apps` | 1 | Of the 13 repeated cases, four passed, eight failed and one failed during setup. Remaining failures included process and state-transition deadlines. The 10-core host reported a one-minute load average of 136.84 during the retry. The full Python gate remains open pending a lower-load run. |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs generated. Dependency scans found no known vulnerabilities. The Python scanner excluded six editable workspace packages. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow`, tracked and untracked changes through redacted `gitleaks stdin`, and `git diff --check` | 0 | No reported secret matches or whitespace faults. |

Initial TypeScript and lint passes flagged a misplaced shared identifier,
missing literal typing, a shadowed binding, and cleanup control flow. These
were corrected before the successful build and verification.

## Open acceptance

Headlines, social sentiment and external repository research remain missing
from the runtime evidence. Agent turns used deterministic fixtures for the
business assertions. A production DSH model completion and an evaluation
of analyst quality with live inputs remain open. The temporary lifecycle
exercise did not update the active desktop profile. The forward native
paper trial, authenticated trading and publication remain separate work.

The follow-up lower-load Python reruns passed the nine remaining cases
and all 719 tests in a fresh full run. [Follow-up verify gate](BUILD_REPORT_DSH_SENTIMENT_EVIDENCE.md)
