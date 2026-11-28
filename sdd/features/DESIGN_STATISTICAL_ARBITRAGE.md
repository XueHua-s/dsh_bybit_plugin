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

## Feasibility evidence

An inline `python/.venv/bin/python` public-data probe exited 0. BTCUSDT and ETHUSDT provided 400 exact shared hourly openings from 2026-11-10 06:00 through 2026-11-26 22:00 UTC exclusive, with 50 and 200 funding settlements respectively. A 300-bar exploratory fit froze the hedge coefficient at 0.966425 for the 100 later bars. The later residual mean was 0.519787 training standard deviations from the fitted mean. This probe measured input alignment and fitted-residual drift. Cointegration and strategy qualification remain open.

A separate native synthetic two-instrument `python/.venv/bin/python` probe exited 0. The first BTC order filled 0.200, and the ETH leg filled 0.100 of its requested 0.400. Both actual positions closed using the next quote pair. The account ended flat with zero working orders. This validates that the locked engine exposes the asymmetric fills needed for the group lifecycle.
