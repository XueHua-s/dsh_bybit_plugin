# Closed-bar strategy families

The original brief requires six closed-bar families beyond the initial catalog. The existing catalog covers moving-average and channel rules, an ADX filter, time-series momentum, several reversion signals, ATR breakout and funding carry. It has no separate trend-strength, thresholded ROC, multi-timeframe momentum, statistical mean reversion, volatility expansion or volatility-regime evaluator. This is a partial implementation of §7 and AT-018. [Parent acceptance](DEFINE_BYBIT_AI_QUANT.md)

| Strategy ID | Research hypothesis and signal | Required history at defaults |
| --- | --- | ---: |
| `trend_strength` | Signed close displacement divided by total absolute close movement. Scale exposure by the signed ratio once it clears the efficiency threshold. | 21 bars |
| `rate_of_change` | Fractional change between current and lagged close. Follow its direction only above a minimum absolute return. | 13 bars |
| `multi_timeframe_momentum` | Compare a base-bar return with a return over multiples of the base interval. Follow only when the two directions agree. | 39 bars including alignment margin |
| `statistical_mean_reversion` | Fit an AR(1) on prior log closes. Follow the expected reversion only when the coefficient is in the configured stable positive range and the predicted move exceeds an innovation-volatility threshold. | 42 bars |
| `volatility_expansion` | Compare dispersion of log returns in disjoint recent and baseline windows. Follow the recent drift once the recent window expands sufficiently. | 27 bars |
| `volatility_regime` | Reduce the target to zero when recent volatility expands. Fade recent displacement in the lower-volatility regime and follow it in the middle regime. | 27 bars |

Each rule uses the most recent closed bars supplied by its caller, with no future observations. A higher timeframe ends at fixed UTC multiples of the verified base cadence. Incomplete higher timeframes contribute only to the base signal. Misaligned base bars or a gap within the used window make the multi-timeframe signal unavailable. Flat or unstable statistics can produce a zero target with an explicit reason. [Fractional ROC convention](https://ta-lib.org/functions/rocp.html)

Bybit REST can return an open candle with a temporary close price. The evidence API filters bars using the supplied Bybit interval and a single request observation time. For monthly bars the cutoff is the first day of the previous UTC month. The echoed newest timestamp describes the supplied window. Freshness and age are based on the most recent closed input, so an open bar cannot make old evidence fresh. Native replay and owner paths already supply closed bars. [Bybit Get Kline](https://bybit-exchange.github.io/docs/v5/market/kline)

The strategy package owns parameters, warmup, signal calculation and research metadata. A separate module keeps these rules out of the existing evaluator branches while sharing `evaluate`, `MarketSnapshot`, and `Signal` with all callers. The registry, evidence API, historical replay and candidate review use this existing interface. The new strategies begin in `research` and `not_started`, with no order authority. Historical approvals and trained model artifacts stay on disk. Workflows requiring the original package-wide implementation digest will require fresh evidence at the new digest.

An isolated non-editable sync initially installed local wheels built before the source changes. The Python workspace members now include their packaged source files in uv's cache keys. The data package also keys on the Alembic configuration, template and migration files shipped in its wheel. This lets the documented operator sync refresh the build without a forced reinstall. [uv cache configuration](https://docs.astral.sh/uv/concepts/cache/#dynamic-metadata)

The aggregate test reproduced a Testnet owner recovery failure. After protecting the account and retiring the first node, a Nautilus actor executor worker was collected while still pending. The owner treated that loop report as a background failure in the replacement attempt. Tracing task creation showed that Nautilus recreates its actor worker during trader stop, after initial registration. Before disposing the kernel, node shutdown identifies the pinned actor-worker coroutine by its code object and verifies its actor is bound to the retiring kernel's thread executor. The runtime cancels and joins those workers while the owner loop stays available for other work. Account protection and the supervisor's retry budget continue to own the recovery decision.

## Build manifest

| Path | Purpose |
| --- | --- |
| `python/packages/quant-strategies/src/quant_strategies/bar_rules.py` | Calculations, parameter definitions and warmup for the six rules |
| `python/packages/quant-strategies/src/quant_strategies/families.py` | Shared catalog, configuration validation and dispatch |
| `python/apps/quant-engine/src/quant_engine/api.py` | Filter candles that have yet to close before strategy measurement |
| `python/packages/quant-strategies/tests/test_bar_rules.py` | Thresholds, zero targets, outlier, warmup, base alignment and causal statistics |
| `python/apps/quant-engine/tests/test_{builtin_strategies,strategy_evidence_api,research_history}.py` | Registry, research capability and native historical replay |
| `apps/dsh-plugin/test/strategy-research-process.ts` | DSH Host compare tool exercises a new rule through the real engine |
| `python/apps/quant-engine/pyproject.toml`, `python/packages/*/pyproject.toml`, `docs/runbooks/engine-service.md` | Refresh cached workspace wheels when packaged sources or migrations change |
| `python/packages/quant-execution/src/quant_execution/bybit_native_node.py` | Join the retiring actor executor worker before restarting a native owner |
| `README.md`, `README.zh-CN.md`, `sdd/reports/BUILD_REPORT_CLOSED_BAR_STRATEGIES.md` | Operator-facing catalog and recorded verification |

The original catalog still requires crypto market structure and advanced execution or learning families. Their data and execution constraints are tracked separately in the original brief. The verification gate comprises strategy and engine fixtures, the complete workspace check, a native historical replay via the existing research interface and reviewed digest behavior.
