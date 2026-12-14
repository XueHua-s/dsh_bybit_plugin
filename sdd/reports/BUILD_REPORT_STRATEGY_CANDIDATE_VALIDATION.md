# Independent validation of a frozen strategy candidate

The DSH Lab now accepts a retained candidate digest and a trusted later
archive ID. Python checks the same symbol, zero archive overlap, installed
implementation and original bounded parameters. It compares the candidate
and installed defaults on the same closed candles, funding, costs and
Nautilus replay partitions. Alembic revision `0026_candidate_validation`
retains the comparison under its own digest, including full metrics and
per-window execution trace hashes.

[Design](../features/DESIGN_STRATEGY_CANDIDATE_VALIDATION.md) · [Operator workflow](../../docs/runbooks/strategy-research-approval.md#validate-a-strategy-candidate)

## Public Testnet historical rehearsal

Qwen3-4B Q4_K_M used the four scoped Lab tools in DSH `0.2.2-rc.5`
after official CLI installation of the packed `1.4.5` Bundle into a temporary
SDK Profile. The model measured ROC5 on the discovery archive, froze an
`sma_cross` candidate with fast lookback 12 and slow lookback 30, and
submitted the candidate digest against the independent archive. It used the
report digest to retrieve the comparison through the Host. The Python
result database contained exactly three linked artifacts and zero approvals.

The first model run completed the tool chain but described the first measured
correlation as positive. The evaluator then required the model to read the
literal coefficient from the first observed window and checked the stored
hypothesis against that value. The rerun recorded the correct negative
relationship for an information coefficient of -0.06325564. The model chose
the same strategy parameters in both attempts.

The two BTCUSDT archives each contained 386 consecutive closed hourly
candles and 48 settled funding records. The independent archive began at
the discovery archive's closing boundary. Both arms replayed the later
archive with identical cost assumptions. The continuous 256-sample replay
recorded 134 filled orders for the candidate and 143 for the defaults. Net
returns were 0.4041% and -0.1190% respectively on this archive. The report
also preserves the individual window outcomes and trace digests.
[Public Kline](https://bybit-exchange.github.io/docs/v5/market/kline) · [Public funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [Machine-readable receipt](evidence/dsh-candidate-validation-2026-11-26.json)

The two input snapshots and the verified SQLite evidence copy are retained
locally under `python/apps/quant-engine/dist/research/strategy-candidate-validation-20261126`.

## Verification

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_lab_api.py -k candidate_is_idempotent` | 0 | Old-schema operation, migration, overlap rejection, identical replay, append-only guards, downgrade refusal, and backup restore passed |
| `uv run --project python --locked pytest -q --tb=short python/packages/quant-data/tests/{test_migrations,test_command_ledger,test_reconciliation_store}.py` | 0 | 66 passed |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_lab_api.py -k through_built_host` | 0 | Compiled Host exercised candidate creation, overlap rejection, validation and report readback through the generated SDK |
| `PSYCOPG_IMPL=python DYLD_FALLBACK_LIBRARY_PATH=/tmp/bq-postgres17.TVsBS3/server/lib /tmp/bq-venue-venv.7w4VoX/bin/python "$run_dir/postgres-ci.py"` | 0 | All 32 cases selected by the CI PostgreSQL job passed on isolated PostgreSQL 17.12, including validation and report readback through a separate service alias |
| `python/.venv/bin/python "$run_dir/public-archives.py" "$run_dir"` | 0 | Fetched closed Bybit Testnet BTCUSDT candles, settled funding and instrument rules and validated both input archives |
| `python/.venv/bin/python "$run_dir/public-model.py" "$run_dir"` | 0 | Installed Bundle, ran the actual scoped model, verified the factor sign, artifact hashes and original report readback, and shut down all temporary services |
| `uv build --wheel python/packages/quant-data --out-dir "$run_dir/wheels"` and `PYTHONPATH="$run_dir/wheel-stage" python/.venv/bin/python "$run_dir/wheel-migration.py" "$run_dir"` | 0 | Packaged migration advanced a disposable SQLite database from 0025 to 0026, preserved the prior digest, verified the backup hash and retained the append-only guards |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 815 passed and 32 PostgreSQL opt-in skips, exercised separately as above. TypeScript, Python, generated SDK, compiled processes and dependency and secret checks passed |
| `pnpm run sbom` and the locked Python SBOM generator, plus `gitleaks dir --redact --no-banner` on the unpacked Bundle | 0 | Regenerated 234 npm and 99 Python components. Bundle scan found zero leaks |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` on DSH `0.2.2-rc.5` and `0.2.3-alpha.2` | 0 | Official installation, upgrades, rejected-update restoration and removal passed. The new Lab tool was registered and test state hashes stayed intact |

The first full repository run exited 1 because the offline route assertion
omitted the new POST route. Updating the assertion passed individually and
in the full rerun.

## Remaining acceptance

The follow-up ran the exact frozen candidate on a native paper worker and
preserved both its controlled fills and public risk decisions. Review and
authorized deployment, the intended deployment Profile, authenticated
Bybit acceptance and hosted CI remain open.
[Prospective paper acceptance](BUILD_REPORT_STRATEGY_CANDIDATE_PAPER_TRIAL.md)
