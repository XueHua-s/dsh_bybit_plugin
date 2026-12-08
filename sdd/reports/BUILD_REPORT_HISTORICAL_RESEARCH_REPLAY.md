# Historical research replay and public Testnet evidence

2026-11-23. Implemented against [Define](../features/DEFINE_BYBIT_AI_QUANT.md)
and [Design](../features/DESIGN_HISTORICAL_RESEARCH_REPLAY.md).

`quant-engine-research replay` loads bounded JSON with closed one-hour
candles, an explicit funding schedule, instrument rules, costs and split
lengths. It feeds the installed deterministic strategy with 128 past
completed bars, delays the signal, and uses native IOC orders against
modeled opening depth. The result records matched quantities, prices and
commissions, and derives equity and funding from carried positions. It
produces separate historical, held-out, forward test and continuous native
replays. A separately supplied isolation receipt can accompany a draft
evaluation for the existing ledger and review workflow.

The first native fixture exposed an exact decimal-precision mismatch in the
book delta. Normalizing quote and book values to the instrument precision
resolved it. Subsequent fixtures verified partial fills, no orders against
empty depth, funding settlement before rebalancing, fixed train/test
boundaries, identical replay sequences, and the existing paper gate. The
exported CLI schema declares the same decimal string input tested by the
parser.

## Public data rehearsal

The read-only rehearsal fetched 386 `BTCUSDT` one-hour candles and 48 settled
funding rates on Bybit Testnet from 2026-11-07 03:00 UTC through 2026-11-23
05:00 UTC exclusive. It retrieved the public instrument rules at capture
time and used those rules, fixed costs and modeled depth for both strategies.
The final native interval covered 256 scored hours, with four 64-hour test
segments. Each strategy replay repeated byte for byte on the same input.
[Bybit Kline](https://bybit-exchange.github.io/docs/v5/market/kline) · [Funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [Instrument information](https://bybit-exchange.github.io/docs/v5/market/instrument)

| Local replay | Filled IOC orders | Partial orders | Commission (USDT) | Modeled funding cost (USDT) |
| --- | ---: | ---: | ---: | ---: |
| `sma_cross` | 120 | 91 | 22.83823746 | -14.235221864547 |
| `ts_momentum` | 134 | 106 | 26.92550676 | 10.858734705565 |

Negative funding cost denotes a credit in the local marked-equity account.

The shared `data_sha256` is
`a14565eba844f76419034090154177c99038b083406eea1a5062d9d596c3f021`.
The shared `cost_model_sha256` is
`0f97f32720c3655160e34be63739ce0cab279e0aac1ba09306174f7dc9f5e715`.
The normalized data, both replay documents and their checksum receipt are
in the local ignored directory
`python/apps/quant-engine/dist/research/bybit-testnet-btcusdt-20261123t05z`.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short python/packages/quant-execution/tests/test_historical_replay.py python/apps/quant-engine/tests/test_research_history.py` | 0 | Five native, causal-input, determinism and CLI draft tests passed |
| `uv run --project python --locked python -` with public Testnet GETs and local `quant_engine.research_cli replay` processes | 0 | Built the local archive and reproduced each result twice with NautilusTrader 1.231.0 |
| `uv run --project python --locked python -` against archived `dataset.json` | 0 | Verified the stored dataset and replay checksums and reproduced both replay files byte for byte |
| `uv run --project python --locked python -` building temporary quant-execution and quant-engine wheels and replaying with those imports | 0 | The packaged Python wheels reproduced the archived SMA result byte for byte |
| `uv run --project python --locked quant-engine-research replay-schema` | 0 | Exported the installed CLI input contract with decimal strings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Plugin and SDK builds, lint, type checking, unit, Bundle and tooling gates |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | All three checked-in FastAPI contracts matched |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | 14 process checks with the real built DSH Host probe |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff and Pyright checks passed |
| `pnpm python:test` | 0 | The final run passed all 678 tests with 35 upstream deprecation warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run-many -p quant-portfolio quant-strategies -t lint typecheck test --parallel=1 --skip-nx-cache --output-style=static` | 0 | The two projects added to the blocking CI matrix passed locally, including 43 tests |
| `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Pinned generated-code isolate denied host file access, network and a writable root |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 temporary-profile CLI and Host preserved synthetic state across the lifecycle |
| `pnpm run security:deps`, `pnpm run sbom` and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | No known dependency vulnerabilities reported. Python excluded six editable workspace packages. Both SBOMs regenerated. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow`, the working patch and scoped untracked task files via `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow`, `gitleaks dir` on the local replay archive with redaction, and `git diff --check` | 0 | No credential findings or tracked whitespace errors |

## Open acceptance

The experiment models spreads, impact and displayed depth from explicit
assumptions applied to hourly opens. Funding is priced at the modeled opening
mark. Validation using archived quotes, actual order latency and liquidation
behavior, full performance metrics, training and parameter selection,
automated paper evidence, production-model evaluation, and authenticated venue
execution remain open. The public rehearsal used offline synthetic capital
and local matching. It created no strategy approval or exchange order.
