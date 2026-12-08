# Prospective paper evidence and public Testnet rehearsal

2026-11-23. Implements the prospective paper portion of the strategy
research progression in [Define](../features/DEFINE_BYBIT_AI_QUANT.md)
and [Design](../features/DESIGN_PROSPECTIVE_PAPER_EVIDENCE.md).

The earlier evaluation ledger accepted paper receipts supplied by the
reviewer. The new CLI can produce a receipt from its own public market
observations and native paper fills. It first checks the recorded
historical result and installed strategy identity. A dedicated paper
process evaluates the same configured strategy on newly closed candles
and uses a public top-of-book quote collected after the worker is ready.
The paper engine reconciles the order and any resting remainder before
advancing. The journal retains the market data, risk limits, signal,
command identity, fees and equity. SQLite seals the paper digest and
updated evaluation in one transaction after a clean fenced stop.

## Public Testnet rehearsal

The isolated replay used locked runtime artifacts, NautilusTrader 1.231.0
and a digest-pinned Python 3.12 base image. At runtime it had no network,
no credentials, a read-only root and input mount, a non-root user, dropped
capabilities, and CPU, process and memory limits. The SOLUSDT input used
386 closed one-hour candles and 97 settled funding rates. The installed
host and isolated image returned identical historical results, with 250
native fills in the continuous historical replay. The paper runs used
public Testnet market data and simulated capital.
[Bybit Kline](https://bybit-exchange.github.io/docs/v5/market/kline) · [Funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [Orderbook](https://bybit-exchange.github.io/docs/v5/market/orderbook)

| Session | Observations | Native paper fills | Outcome |
| --- | ---: | ---: | --- |
| BTCUSDT `public-forward-smoke` | 3 | 0 | The participation cap allowed less than one lot on two quotes. The third order was blocked by `funding_risk`. The trial retained observations and stopped with `research_trial_no_fills`. |
| SOLUSDT `sol-public-forward-smoke` | 5 | 3 | Three sandbox fills totaled 8.1 SOL, with 0.353646 USDT in simulated fees and two risk vetoes. Final marked equity was 9999.349354 USDT on 10000 USDT of simulated cash. |

The SOLUSDT quote times span 10.920 seconds. The checks matched all three
filled command IDs to SQLite native fill events, reproduced the journal
digest, and found zero approval rows. Its historical fields matched the
source evaluation. The paper evidence digest is
`29e6af41bc40db66fdb27b45f955c472b1ff7a8123067033bfa91b07aa926179`.
The completed evaluation digest is
`6502f3672c3a24ae7f829ce51d4ca2fe1f96f5bf6e285d3ede7bc8647418ba15`.
The data, isolated replay, migrated databases, receipt and evidence exports
are in the ignored local directories
`python/apps/quant-engine/dist/research/prospective-paper-smoke` and
`python/apps/quant-engine/dist/research/prospective-paper-sol`.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked pytest` on the trial, approval and legacy paper process files | 0 | Ten targeted native-process checks passed in the first trial implementation |
| `docker build --progress=plain` from a temporary exported lock using pip dependency resolution | 1 | Pip rejected the repository's existing patched fsspec pin against Nautilus upstream metadata |
| `uv export --locked --no-default-groups --all-packages --no-emit-workspace`, `uv build --all-packages --wheel`, and `docker build` using the fully pinned, hash-checked export with `--no-deps` | 0 | Six workspace wheels and locked binary libraries installed, retaining the repository's fsspec security override |
| `docker run --network=none --read-only` with isolated resource limits and `quant_engine.research_cli replay` | 0 | BTCUSDT and SOLUSDT native historical results retained |
| `uv run --project python --locked python -` running `upgrade_sqlite` and `restore_sqlite` on the disposable BTCUSDT database | 0 | SQLite advanced from `0010_strategy_approvals` to `0011_paper_trial_evidence`. Restored backup retained the prior schema and stored evaluation, and passed `integrity_check`. |
| `quant-engine-research paper-trial` for BTCUSDT | 1 | Protected terminal state, retained funding veto, source evaluation only |
| `quant-engine-research paper-trial` for SOLUSDT | 0 | Complete prospective trial with simulated fills |
| `quant-engine-research paper-status`, `paper-evidence`, and `evaluation`, plus `uv run --project python --locked python -` for digest and fill checks | 0 | Reproduced the sealed paper digest and verified the input and completed evaluation digests and durable fill linkage |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff, formatting check and Pyright passed |
| `pnpm python:test` | 0 | 681 passed with 35 upstream deprecation warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm run typecheck:tests` with the same Nx settings | 0 | Build, lint, typing, unit, SDK, Bundle and tooling gates |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects` | 0 | All nine workspace projects discovered |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check` | 0 | Existing FastAPI contracts matched |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache` and `test:paper-process` with the same settings | 0 | Built Host Testnet status and legacy native Paper processes passed |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Official Plugin Manager lifecycle in temporary DSH 0.2.2-rc.5 profiles and existing generated-code isolation passed |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | npm and Python scanners reported no known vulnerabilities. The Python scan excludes six editable workspace packages. Both SBOMs regenerated. |
| `gitleaks git`, the working patch and scoped untracked files through `gitleaks stdin`, both public rehearsal archives through `gitleaks dir`, and `git diff --check` | 0 | Redacted scans found no credential matches. Tracked files passed the whitespace check. |

## Open acceptance

The rehearsal verifies end-to-end evidence capture and scope. A longer trial
must account for funding settlement and retain sufficient market coverage
for strategy review. The autonomous experiment loop, Demo venue and
authenticated Testnet execution are separate open work. Active profiles,
user databases, account credentials and exchange funds were outside these
runs. No approval or deployment grant was created.
