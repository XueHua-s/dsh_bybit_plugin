# Statistical arbitrage across two USDT perpetual contracts

The advanced catalogue calls for statistical arbitrage. Existing research inputs describe a single symbol and the portfolio correlation estimate measures paired returns for risk. Implement a separate researched pair whose synchronization, fitted spread, multi-leg fills, funding and imbalance remain auditable throughout backtest, holdout and rolling validation.

## Research inputs and sizing

- Join two distinct settled USDT perpetual series on exact, strictly increasing UTC hour openings. Require complete shared time coverage and preserve each contract's own volume, price and lot increments, settled funding grid, and archive digest. Bind the direction of the regression to the manifest. Price data used for an order must have closed before its decision cutoff. [Bybit K line](https://bybit-exchange.github.io/docs/v5/market/kline) · [Bybit funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate)
- Fit log price of the dependent leg on log price of its hedge with an intercept. Test cointegration using a documented residual test that accounts for the fitted regression and its price-series assumptions. Fit the intercept, positive hedge coefficient and residual scaling from the declared training range. Record test configuration, result and numerical method. Abstain when the pair fails qualification or the fit is ill-conditioned. Keep the fit fixed during each holdout, and refit for a rolling evaluation using only earlier eligible bars. [Statsmodels Engle–Granger API](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)
- Open a bounded spread when its fitted residual crosses the entry threshold. Target opposite exposures sized by the hedge coefficient and a shared gross budget. Apply the convergence exit, time limit and exposure checks to the joint state. Quantize and check both legs against instrument rules before submitting any new spread.

## Native group lifecycle

- Use one Nautilus venue and one simulation account containing both instruments. Use time-ordered instrument books and the common delayed IOC convention for historical hourly execution. Bind every native request and fill to a group and a leg. Maintain stock of open and filled quantities for both instruments across the entire continuous run. Apply each leg's own funding and commission and use joint marks for equity. [Nautilus backtest venue data](https://nautilustrader.io/docs/latest/concepts/backtesting/data-and-venues/)
- Derive committed hedge quantities from actual native fills before opening a new group. If only one leg fills or fills are imbalanced, mark the residual, restrict new spread openings and manage the imbalance at the next available quote within the replay limits. Stop and retain evidence if resolution is unavailable. Count leg imbalance duration and peak unhedged value separately from net return. Record terminal positions plus pending imbalance status.
- Store the source data digests, model fit ranges and assumptions with leg-specific orders, fills, and settlement records in the report. Surface the pair as research and attach validation and approval only through existing governance gates.

## Verification

- Fixtures cover mismatched time coverage, causality against mutated holdout data, abstention for an unstable or degenerate pair, exact lot sizing, partial and one-sided execution, recovery of residual exposure, distinct funding periods and final joint valuation.
- A public Testnet comparison uses an archive with both actual contract rules, complete candles and settled funding. Retain the qualification and lifecycle results including zero trades where appropriate. Re-run from the retained archive and settings with the same trace identity.

## CLI implementation

| Boundary | Responsibility |
| --- | --- |
| Research capture | Fetch both validated public Testnet archives for one UTC range, with independent instrument rules and funding. Publish one owner-private artifact after both tapes validate. |
| Quant strategies | Fit a hedge and residual scale. Screen both log levels and differences using an ADF constant and BIC selection up to four lags. Apply the fitted-residual Engle–Granger test with four fixed lags using the locked Statsmodels package. |
| Quant execution | Admit both lot-rounded, fee-aware IOC sizes before opening a group. Track the actual fills. A nonzero mismatch beyond one lot or a one-sided fill triggers reduce-only flattening of actual inventory at upcoming opens. Keep a recorded residual if the run ends during recovery. |
| Engine study and CLI | Reuse the hourly opening model. Apply the initial pre-development fit to development, holdout and continuous runs. Refit each walk-forward window from prior eligible closes only. Report both contract identities, per-window calibration and hashes, and the full native trace. |

The `pair-capture` and `pair-replay` commands seal and run the CLI archive. For archived hourly inputs the initial calibration uses up to the existing 128-bar warmup and requires at least 64 observations. The independent windows and full continuous run retain separate traces.

## Strategy Center

Start the engine with `--pair-dataset ARCHIVE`. The configured manifest contains ordered symbols, canonical leg digests, the exact archive-file digest, alignment and lookback bounds, and the estimator version. Its assumptions digest binds both leg specifications, costs, parameters, and the canonical input. Register the strategy in the offline Strategy Center catalogue. Its hour-based studies require a paired archive.

Run the same replay as the CLI through the configured dataset and the existing bounded Strategy Center dispatcher. Use the established metrics and window contract for qualification, calibration range, p-value, residual exposures and terminal quantities. The panel displays the pair identity, qualification, calibration period, peak residual and unresolved terminal imbalance. Validate the pair identity and exact hour and cutoff boundaries in the SDK.

Store reports under the existing `0027_strategy_backtest_results` migration. Scope report retrieval by the strategy reference, complete manifest, engine build, replay implementation, report metric code and default parameters. Retain the full continuous native trace with the same hash as the CLI, including orders, fills, marks and per-leg funding. Verify that a reopened database returns the exact report and that changing settings under the same label does not retrieve the earlier row.

## Feasibility evidence

An inline `python/.venv/bin/python` public-data probe exited 0. BTCUSDT and ETHUSDT provided 400 exact shared hourly openings from 2026-11-10 06:00 through 2026-11-26 22:00 UTC exclusive, with 50 and 200 funding settlements respectively. A 300-bar exploratory fit froze the hedge coefficient at 0.966425 for the 100 later bars. The later residual mean was 0.519787 training standard deviations from the fitted mean. The sealed capture and its independent full replay are recorded in the build report. [Build report](../reports/BUILD_REPORT_STATISTICAL_ARBITRAGE.md)

A separate native synthetic two-instrument `python/.venv/bin/python` probe exited 0. The first BTC order filled 0.200, and the ETH leg filled 0.100 of its requested 0.400. Both actual positions closed using the next quote pair. The account ended flat with zero working orders. This validates that the locked engine exposes the asymmetric fills needed for the group lifecycle.
