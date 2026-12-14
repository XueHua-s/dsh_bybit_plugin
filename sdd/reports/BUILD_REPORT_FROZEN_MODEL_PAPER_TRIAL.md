# Frozen-model prospective paper trial

2026-11-23. Progress on AT-024 through AT-026 and AT-029.
[Design](../features/DESIGN_FROZEN_MODEL_PAPER_TRIAL.md) ·
[Runbook](../../docs/runbooks/strategy-research-approval.md#run-a-frozen-model-on-the-prospective-paper-book)

`model-paper-trial` binds a registered model, its original training report
and exact training input to one new internal paper session. It feeds delayed,
hourly frozen predictions through the existing risk policy and native
Sandbox. Fresh public books drive execution and every observation retains
the signal and any native order receipt. Hourly open-to-open labels resolve
only after the terminal candle closes. The terminal paper seal and
research-only model evidence commit together. Alembic `0014` adds an SQL
replacement guard to the existing paper event journal.

## BTCUSDT public market smoke

The short trial used the registered BTCUSDT fit ending in `459c78` and its
first later entry hour at 09:00 UTC. It captured four fresh market
observations and one hourly forecast. Independent calculation from the
archived closed candles reproduced `-38.83105177058237339422235472311458`
basis points. All four simulated sell orders passed independent admission
and retained native fill events. The short trial finished with one open
forecast horizon and zero Testnet approvals.

The journal SHA-256 is
`d78c839ff1be110deba5b852dca8618003e32bcbeb70fc72eb687429b7528ab3`.
The report is retained as model evidence
`3aedeea37c04be5e2f6e721246ceb9c669adc46404f95009f53f1f1d16f3fb7c`.
Both exports reproduced byte for byte from a verified SQLite backup.
The real SOLUSDT journal at revision `0011` still exported with its
original seal. Smoke receipts are under the ignored path
`python/apps/quant-engine/dist/research/model-paper-btcusdt-20261123`.

The independent longer session `btcusdt-frozen-model-forward-20261123`
uses 45 observations at ten-minute intervals. Its first outcomes can resolve
after 14:00 UTC and the public funding boundary is 16:00 UTC. The longer
session uses a separate disposable SQLite database. Process and journal
queries independently confirmed two observations and zero approvals at the
checkpoint. The terminal and funding receipts are pending. A separate
verifier in the runtime archive is ready to check both upon completion.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python -` invoking `model-paper-trial`, `paper-evidence` and `model-evidence` | 0 | Four public book observations, one frozen forecast, four native simulated fills and zero approvals |
| Independent public candle calculation, `upgrade_sqlite`, `restore_sqlite`, and export readback via `uv run --project python --locked python -` | 0 | Matched exact forecast and journal digest. The verified backup reproduced both export files. |
| `uv build --project python --all-packages --wheel` and bounded `docker run --network=none --read-only` | 0 | Installed wheels applied `0014` to a disposable `0013` copy and reproduced the short trial journal bytes |
| `pnpm python:lint`, `pnpm python:typecheck`, and `pnpm python:test` | 0 | Ruff and Pyright passed. 719 Python tests passed with 283 upstream warnings. |
| `uv run --project python --locked pytest -q --tb=short` on model paper, rule-based paper, scheduled model and migration tests | 0 | 21 passed. Covered causal factor parity, label maturity, fills and abstention, failed terminal publication and immutable journal rows. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TS, Bundle, tooling and offline OpenAPI checks passed |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | 14 Testnet bridge and sandbox native-process tests passed |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Official Bundle lifecycle and generated-code isolation passed |
| `pnpm run security:deps`, `pnpm run sbom` and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. Dependency scanners reported no known vulnerabilities, with six editable workspace packages skipped. |
| `git diff --check`, redacted `gitleaks git`, working files through `gitleaks stdin`, and both local trial archives through `gitleaks dir` | 0 | No reported credential matches or tracked whitespace errors |

The first typecheck caught a dict type boundary and the fixture's generator
annotation. The deterministic mix of simulated orders and abstention
required two distinct cost models. An initial scenario legitimately stayed
within the forecast cost band and exposed the incorrect fill assertion.

## Open acceptance

The current public smoke establishes execution and evidence lineage. The
longer public trial is the remaining receipt for resolved forecast labels and
funding. Model promotion and authenticated venue execution remain separate
acceptance requirements.

## Long-run protection and independent retry

The original 45-observation session exited 1 and sealed `protected` after
six observations with `research_market_sample_unavailable`. Its process
exited and SQLite reported migration `0014_paper_journal_guards` and zero
approval rows. The exact cause of the source rejection was not retained.
Three later `BybitPaperMarket.sample()` calls against the official public
Testnet endpoint returned valid quotes aged 643–1,762 ms and an aligned
closed hourly window. Funding was due at 16:00 UTC.

Using `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python -u -`,
a read-only SQLite backup created a separate verified copy. The old file's
digest matched before and after the backup. The retained model version and
training bytes were verified before `model-paper-trial` started with fresh
session `btcusdt-frozen-model-forward-retry-20261123`, PID `46753`, 45
observations and a 600-second interval. The new trial was live with one
captured observation at checkpoint. The first forecast label can resolve
after 15:00 UTC. The estimated finish is 17:31 UTC if sampling remains
healthy. The protected predecessor stays in its original archive.

The independent retry from 10:11 UTC also sealed as protected, after five
observations. A third independent session started at 11:18 UTC after bounded
recovery and safe terminal diagnostics were implemented. Its initial sample
was observed. [Recovery verification and active trial](BUILD_REPORT_PAPER_MARKET_RECOVERY.md)
