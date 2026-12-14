# Prospective paper evidence for a frozen strategy candidate

`quant-engine-research candidate-paper-trial` resolves the retained candidate
through its validation digest and checks the original validation archive. It
uses the frozen strategy settings, historical signal delay, and settled
funding as of that signal cutoff. Fresh quotes and current funding feed the
existing native owner and independent risk rules. The operator can retrieve
the candidate, validation and publication identities from the paper status,
and replay the immutable evidence export by session.

[Design](../features/DESIGN_STRATEGY_CANDIDATE_PAPER_TRIAL.md) · [Operator workflow](../../docs/runbooks/strategy-research-approval.md#run-the-frozen-candidate-in-prospective-paper)

## Native acceptance

SQLite and PostgreSQL exercised the saved candidate through the real native
matching worker. The configured fast SMA lookback of 12 signals short on
the fixture, while the installed default of 10 signals long. Recorded
decisions and a filled sell command confirm that the worker used the frozen
parameters. The test also verifies original archive identity, delayed candle
and settled-funding scope, stable publication hashes and zero strategy
approvals. A mismatched archive is refused before observation. A window with
the wrong delay stops under protection before order submission.

## Public Testnet acceptance

The original BTCUSDT candidate from the DSH research rehearsal ran in a
temporary copy of its result database. Five advancing public quotes
produced five requests linked to the same frozen `sma_cross` candidate.
The live funding rate was `-0.00333`. All five durable admission decisions
recorded `funding_risk` and the complete report measured zero fills.
The trial's signal used the archived one-hour delay and the settled funding
rate at its cutoff. Original status and evidence readbacks matched after
restoring the verified SQLite copy. The report is available for review
with that observed zero-fill outcome.
[Historical candidate verification](BUILD_REPORT_STRATEGY_CANDIDATE_VALIDATION.md) · [Machine-readable receipt](evidence/candidate-public-paper-2026-11-26.json)

A second isolated session used the same candidate and validation. Its first
recorded quote arrived after the 00:00 UTC funding settlement. The candidate's
delayed signal was long. The native ledger recorded one approved and filled
0.001 BTC simulated buy at a current funding rate of `0.0001`. Four later
requests were rejected when the rate returned to `-0.00333`, and two
observations generated no request. The seven-sample report and its backup
readbacks link to the same original candidate. This session contained zero
funding settlement events.
[Post-settlement fill receipt](evidence/candidate-public-paper-after-funding-2026-11-26.json)

The isolated SQLite copy and raw readbacks are retained locally under
`python/apps/quant-engine/dist/research/strategy-candidate-paper-20261126`.

## Verification

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_candidate_paper.py -k sqlite` | 0 | Native fill, wrong archive, wrong delay and durable evidence checks passed |
| `PSYCOPG_IMPL=python DYLD_FALLBACK_LIBRARY_PATH=/tmp/bq-postgres17.TVsBS3/server/lib /tmp/bq-venue-venv.7w4VoX/bin/python "$run_dir/postgres-ci.py"` | 0 | All 33 PostgreSQL CI cases passed in 115.95 seconds, including the frozen-candidate native process on PostgreSQL 17.12 |
| `python/.venv/bin/quant-engine-research candidate-paper-trial --database "$run_dir/public-forward.sqlite" --session public-forward-evaluation --validation "$VALIDATION_SHA256" --archive "$VALIDATION_ARCHIVE" --observations 5 --interval-seconds 4` | 0 | Completed five public observations and sealed five funding vetoes with zero fills |
| `python/.venv/bin/quant-engine-research candidate-paper-trial --database "$run_dir/public-rollover.sqlite" --session public-forward-funding --validation "$VALIDATION_SHA256" --archive "$VALIDATION_ARCHIVE" --observations 7 --interval-seconds 20` | 0 | Completed seven public observations after settlement, with one native simulated fill and four funding vetoes |
| `python/.venv/bin/quant-engine-research paper-status` and `paper-evidence` on the original and restored databases | 0 | Identical readbacks with the original candidate, validation, result and evidence digests |
| Scoped Ruff lint and formatting, and `uv run --project python --locked pyright` on the touched research and market modules | 0 | Checks passed |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 816 passed and 33 opt-in skips, verified separately in the PostgreSQL run. Source and generated SDK checks, compiled process gates, dependency audits and the secret scan passed |
| `pnpm run sbom` and the locked Python CycloneDX generator | 0 | Refreshed 234 npm components and 99 Python components |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` with DSH `0.2.2-rc.5` and `0.2.3-alpha.2` | 0 | Official lifecycle checks preserved temporary state and made zero exchange requests |

The initial native test reached its final fill check and failed on an
invalid SQL column name. The verified test reads the side from the stored
command payload. An initial public startup attempt exited 1 before
publication. The subsequent invocation completed through the installed CLI
with bounded public instrument discovery.

## Remaining acceptance

Authorized review and promotion of the exact candidate, target deployment,
authenticated Bybit acceptance, and hosted CI remain open. Funding cash-flow
settlement is covered by the controlled owner tests and still awaits a
public in-session observation for this candidate.
