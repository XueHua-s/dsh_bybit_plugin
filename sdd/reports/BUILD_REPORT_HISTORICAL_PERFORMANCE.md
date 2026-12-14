# Historical trade performance and tail loss

2026-11-23. Progress on AT-026 and §15. [Design](../features/DESIGN_HISTORICAL_PERFORMANCE.md)

The historical replay now reports net win rate, profit factor and
expectancy for closed-position episodes in every validation window.
It measures position P&L from native fills and allocates commissions
and funding to the affected exposure. Closed and open P&L reconcile
to terminal equity. Hourly historical VaR and expected shortfall use
the same return series as the existing risk-adjusted metrics and expose
the tail sample count. Execution shortfall and modeled slippage are
both reported in the replay result.

## Common-input replay

Both strategy replays consumed the same archived public BTCUSDT Testnet
dataset and cost assumptions. Every scored window's native execution
digest matched the earlier replay. The final native traces matched
exactly. The expanded metric documents have new artifact digests.

The continuous native window covered 256 hourly returns. The 95% tail
estimates use 13 observations, with fractional weight on the boundary
observation. The figures describe this historical sample.

| Strategy | Closed episodes | Win rate | Net profit factor | Mean closed P&L (USDT) | Hourly VaR 95% | Hourly ES 95% |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| `sma_cross` | 7 | 28.57% | 3.053 | 28.88 | 0.186% | 0.359% |
| `ts_momentum` | 9 | 22.22% | 2.022 | 16.25 | 0.168% | 0.361% |

The local archive is
`python/apps/quant-engine/dist/research/historical-performance-btcusdt-20261123`.
It includes both replay outputs, a comparison and an isolation receipt.
The macOS host and network-disabled Linux container produced byte-identical
reports with the final calculation. The first comparison surfaced a
last-digit difference in logarithm and exponentiation for Calmar. Fixed
Decimal precision removed that platform dependency.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_metrics.py python/apps/quant-engine/tests/test_research_history.py python/packages/quant-execution/tests/test_historical_replay.py` | 0 | Nine focused accounting, tail, CLI and native replay checks |
| `quant-engine-research replay --input <archived dataset> --strategy-id <strategy>` twice per candidate, compared through `uv run --project python --locked python -` | 0 | Both candidates repeated byte for byte. Data, cost, and execution identity matched the prior artifacts. |
| Initial `docker run` with network disabled and read-only root | 1 | The initial host-to-container equality check detected a Calmar rounding difference |
| `uv build --project python --all-packages --wheel` and `docker run --network=none --read-only` with the pinned Python runtime, resource limits and read-only input mounts | 0 | Both packaged replays matched the host. The receipt includes package and result hashes. |
| Initial `pnpm python:typecheck` | 1 | Pyright discovered uninitialized locals in an ignored live-trial launcher under `dist/`. The saved launcher now initializes those values explicitly. The live process continued using its loaded code. |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff, formatting and Pyright passed |
| `pnpm python:test` | 0 | 691 tests passed with 35 upstream deprecation warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TypeScript, Bundle, tooling and published OpenAPI checks passed |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects` and `pnpm run typecheck:tests` with the same Nx settings | 0 | Nine Nx projects discovered and TypeScript test typing passed |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Official temporary-profile Bundle lifecycle and generated-code isolation passed |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | Fourteen built-Host and native Testnet sandbox process checks passed |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both inventories regenerated. Dependency scanners reported no known vulnerabilities, with six editable packages excluded from the Python scan. |
| Redacted `gitleaks git`, the working patch and scoped untracked files through `gitleaks stdin`, the local comparison archive through `gitleaks dir`, and `git diff --check` | 0 | No credential matches or tracked whitespace issues reported |

## Open acceptance

Parameter sensitivity, trained-model purging and cross-validation,
latency from recorded quotes, liquidation modeling, and authenticated
venue acceptance remain open. The separately running SOLUSDT prospective
trial was confirmed live with four recorded observations. Its 08:00 UTC
funding settlement and terminal receipt remain pending.
