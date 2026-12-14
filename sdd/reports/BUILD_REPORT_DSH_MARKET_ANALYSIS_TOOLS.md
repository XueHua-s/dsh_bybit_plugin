# DSH market analysis tools build report

2026-11-23. Implements `quant_analyze_market` and `quant_detect_market_regime`. Together with the existing sentiment and engine snapshot tools, these cover the four named Market Analysis entries in §17. [Design](../features/DESIGN_DSH_MARKET_ANALYSIS_TOOLS.md)

The Host uses the same closed-candle and order-book evidence for both views. Current candles are excluded using Bybit server time. The result reports data quality and source. The criteria describe trend, volatility, breakouts, liquidity and market stress. Both tools are research-only. The Market Analysis Skill and both README versions explain tool discovery and evidence quality.

## Verify Gate

| Command | Exit | Result |
| --- | --- | --- |
| `node apps/dsh-plugin/test/bybit-read-tools.ts` | 0 | Verified both schemas, exclusion of the open candle, trend directions, range, high and low volatility, breakouts, market stress, stale/crossed/empty books, candle gaps, stale windows, insufficient history, invalid OHLC, cancellation and redacted failures. An initial assertion depended on JSON key order and was replaced by field checks. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Build, lint, typecheck, unit, Bundle, SDK and hook checks passed. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Passed after build. The first simultaneous run exited 1 while the bundler was recreating generated declarations. |
| `env -i PATH="$PATH" LANG=C.UTF-8 node --input-type=module` with a temporary Host and a Testnet-only GET guard | 0 | Real Testnet case results were ready for BTCUSDT spot 15-minute and linear hourly, four-hour and daily candles. Both detailed views reported 100 closed candles. Both views reported research-only output and no execution readiness. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 discovered both tools across install, upgrade and automatic restore. Uninstall removed them. The official Skill loader and synthetic state preservation checks passed with the final Skill bodies. |
| `git diff --check` and redacted `gitleaks stdin --no-banner --redact` on tracked and untracked text | 0 | No whitespace errors or detected leaks. |

## Open acceptance

The regime thresholds are descriptive heuristics. Validation of their use for strategy selection, the remaining named §17 tools, and active Profile deployment have separate acceptance. BTCUSDT paper evaluation was still recording at five of 45 observations. Release remains open.
