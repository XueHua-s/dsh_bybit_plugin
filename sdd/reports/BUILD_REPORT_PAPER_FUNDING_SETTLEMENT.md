# Prospective paper funding settlement

2026-11-23. Implemented the funding cost portion of AT-024 through AT-026
for prospective paper trials. [Design](../features/DESIGN_PAPER_FUNDING_SETTLEMENT.md)

At a scheduled rollover the market adapter reads the exact historical
funding rate and the close of the preceding one-minute public mark candle.
The paper owner calculates the signed USDT amount from the carried native
position. It reconciles native cash and the SQLite projection before
submitting another order. Cash and the immutable funding event commit
together. The evidence digest includes that event, and the market
observation count remains independent. Existing revision 0011 databases
and earlier trial digests are supported.

The one-minute candle close approximates the settlement mark used by the
exchange. If the schedule changes or the exact historical funding record
and mark window are unavailable, the trial protects the session before
further simulated trading.
[Bybit funding formula](https://www.bybit.com/en/help-center/article/Funding-fee-calculation) · [Funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [Mark price candles](https://bybit-exchange.github.io/docs/v5/market/mark-kline)

## Execution evidence

Controlled rollover tests applied both a debit and a credit while a
real spawned Nautilus paper process held a long position. Each funding
event appeared between the pre- and post-rollover samples. SQLite cash
matched the native settlement result. A direct native short-position test
credited the positive rate and verified that replaying the same settlement
left cash unchanged.

A public SOLUSDT source probe read the actual settlement at 04:00 UTC on
2026-11-23. The historical rate was `0.00005`. The closed mark candle's
close was `71.371` USDT. The adapter accepted the exact historical period
and minute window through its credential-free public transport.

The independent live-clock trial `sol-public-funding-20261123` completed
24 observations at five-minute intervals and two native simulated fills.
At the 08:00 UTC settlement on 2026-11-23, the Sandbox held 5.1 SOL. The
public rate of `0.00005` and the preceding mark candle close of `71.723`
produced a debit of `0.01828936` USDT. Simulated cash reconciled from
`9999.7802872` to `9999.76199784` USDT. The worker shut down, protected
the session and sealed its journal. Final marked equity was
`10001.58999784` USDT from `10000` simulated USDT at the start.

An independent verifier reread the public rate and closed mark, checked
the debit, pre/post cash, final equity and SHA-256 evidence against SQLite,
and confirmed zero approvals. The sealed journal digest is
`43ee9c8bb9e8b2b3aa5586ac129bc13e68c7f3dc6e392b7c4f8eaadb115053d5`.
Its original export reproduced byte for byte on a migrated copy and
with the verified pre-migration backup restored. Files are under the
ignored local directory
`python/apps/quant-engine/dist/research/public-sol-funded-trial-20261123`.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_paper_trial.py python/packages/quant-execution/tests/test_paper_runtime.py` | 0 | 17 focused tests passed, including both funded rollover directions |
| `uv run --project python --locked pytest -q --tb=short python/packages/quant-execution/tests/test_bybit_paper_funding.py python/packages/quant-execution/tests/test_paper_runtime.py::test_native_funding_credits_short_usdt_once` | 0 | Four checks passed for the exact rate and mark, mismatched venue times, and idempotent rejection of duplicate native funding |
| `uv run --project python --locked python -` invoking `BybitPaperMarket.funding` | 0 | Read the prior actual SOLUSDT rate and mark through public Testnet HTTPS |
| `uv run --project python --locked quant-engine-research paper-status` and `paper-evidence` on the original completed SOLUSDT trial, with a digest recomputation | 0 | Five observations and both stored digests matched the prior receipt. The digest was independently reproduced from the exported events. |
| Initial live-clock trial launcher calling the public orderbook before worker start | 1 | One transient public transport failure before the research database or worker was created |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python <archive>/run.py` | 0 | Bounded public read retry reached the market. All 24 planned observations and the exact settlement were sealed in the trial database. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python <archive>/verify.py` | 0 | Recomputed debit and digests, queried Bybit public history independently, checked shutdown, native fills and zero approvals |
| SQLite online backup, `upgrade_sqlite`, `restore_sqlite` and `paper-evidence` via `uv run --project python --locked python -` | 0 | Verified identical journal exports from the original, the `0012` upgraded copy and the `0011` restored copy |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff, format and Pyright passed. The first typecheck identified narrow typing issues in the trial tests that were corrected. |
| `pnpm python:test` | 0 | 687 tests passed with 35 upstream deprecation warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TS build, lint, typing, unit, SDK, Bundle and tooling gates passed |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check` | 0 | Existing FastAPI contracts matched |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:paper-process --skip-nx-cache --output-style=static` | 0 | Existing DSH Host and native paper process retained its tested behavior |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | DSH Plugin Manager lifecycle passed in disposable profiles. Generated-code isolation denied host filesystem, network and a writable root. |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | No known dependency vulnerabilities reported. Six editable workspace packages are excluded from the Python scan. Both SBOMs regenerated. |
| Redacted `gitleaks git` and `gitleaks stdin` on the working patch and scoped untracked files, and `git diff --check` | 0 | No credential matches reported |

The public trial uses only simulated funds. No active DSH profile, exchange
account, production database or trading grant was used.
