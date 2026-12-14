# DSH AI research tools

2026-11-23. Implements the four named AI Research tools in §17. [Design](../features/DESIGN_DSH_AI_RESEARCH_TOOLS.md)

Factor reports preserve causal, distinctly partitioned inputs and realized labels. Candidate reports pin an installed strategy version, parameters, factor evidence, implementation digest and outstanding independent validation. Frozen model evaluations compare forecasts to the training mean and compare native results to the factor strategy using the same archive. The artifact database retains source observations and full replay evidence. DSH receives a closed summary keyed by digest. New research records cannot grant submission or deployment authority.

Alembic `0015_research_artifacts` installs the append-only research table. The test database migration preserved and restored the previous SQLite image. Identical documents return the existing receipt. Tests verified that SQL update, delete and replacement were rejected. The default market service can still open its prior schema. The operator-configured research writer requires the new revision and a separate database from the market and training sources.

## Real archived Testnet verification

The built Host made seven loopback requests on the retained BTCUSDT Testnet archive `bybit-testnet-btcusdt-1794276000000-1795406400000`. It measured ROC5, registered an SMA candidate with the requested `fast=12` parameter, evaluated the registered frozen model, and retrieved all report types. The model review reproduced **47** predictions and both native trace digests in the earlier scheduled-review archive. An independent native recalculation matched the newly stored full report. The review retained the `degraded` classification. The original source ledger retained its complete file hash and was opened with SQLite `mode=ro`. The tool calls used closed historical data and loopback HTTP. They did not use exchange credentials.

| Artifact | SHA-256 |
| --- | --- |
| Factor | `7c982bc5e19e68cb312ed7898a34976b0d0220a4f38cd5f6af17ebda6f54c4d8` |
| Candidate | `31dccb3b1542b95509ce90f6ba04e8bdb2ffeac930a45f93f90e6d4488ea6dc1` |
| Model evaluation | `e7e7f26faf0ce9663a38d47d7327888a67c1bdf49cbad6352851163957a3cfa5` |

## Verify Gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Workspace build, lint, source and test checks, plugin units, Bundle check, generated SDK and tooling passed. The initial Host declaration build needed a portable exported SDK interface. |
| `pnpm run python:lint && pnpm run python:typecheck` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Ruff and Pyright passed. All three checked-in OpenAPI documents matched. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_lab_api.py python/packages/quant-data/tests/test_migrations.py python/apps/quant-engine/tests/test_service.py` | 0 | 22 passed. Covers time partitions, idempotent candidates, source ledger integrity, overlap rejection, restore, schema and the built Host. Earlier fixture runs exposed an omitted restore checksum, a stale expected table list and a missing imported fixture binding. All were corrected. |
| `pnpm run python:test` | 0 | 724 passed. The two explicitly enabled built-Host tests were skipped in the ordinary suite and passed in the process run. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_lab_api.py python/apps/quant-engine/tests/test_research_history.py python/apps/quant-engine/tests/test_bybit_strategy_plan_process.py python/apps/quant-engine/tests/test_service.py` | 0 | 23 passed, including the new lab, backtest and protected Testnet process probes. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python -u -` launching a local ASGI server and `node apps/dsh-plugin/test/research-lab-process.ts` | 0 | Real archive verification above. Preliminary runs identified that the migration helper echoes the requested revision and requires an initialized SQLite source. The final fixture used an explicit revision and initialized database. |
| `uv build --quiet --project python --all-packages --wheel --offline`, `uv pip install --offline --no-index --no-deps --target`, and installed-module migration/restore | 0 | All six wheels built offline. Installed modules applied 0015 to a disposable 0014 database, restored the exact earlier image and reproduced artifact readback. The first installed probe compared non-canonical macOS temporary paths, corrected with resolved paths. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official DSH 0.2.2-rc.5 verified install, hot upgrade, restore after failure, downgrade and removal. Verified each new tool registration and invalid input rejection. The updated Skill bodies loaded and synthetic user-state hashes were preserved. |
| `pnpm run security:deps && pnpm run sbom && uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. No known vulnerabilities reported, with six editable Python packages skipped. |
| `git diff --check`, `gitleaks git --no-banner --redact --log-opts='--all'`, and redacted `gitleaks stdin` on tracked and non-ignored working text | 0 | No whitespace errors or credential findings. |

## Open acceptance

Candidate generation covers structured configurations of installed strategies. Its records are explicitly pending independent validation, sandbox evidence, paper observation and review. The model review remains research-only. The Trading tools, production-profile rollout and repository publication require separate verification. Migration changes were exercised on disposable or restored copies. The running BTCUSDT paper database was not migrated.

The independent BTCUSDT prospective paper process was live with 4 of 45 observations at the final checkpoint.
