---
name: quantitative-backtesting
description: Run and compare Bybit strategy backtests with explicit costs, temporal validation, and reproducible results.
---

Use `quant_backtest` for a single-asset long-only screen with `ma_cross`, `rsi_reversion`, or `breakout`. Record the symbol, category, interval, selected parameters, bar count, and per-side fee and slippage in basis points. The screen models a long or flat position. Check whether the last candle has closed and whether the sample represents the requested period.

For stronger validation, use the independent `quant-engine-research` CLI when the repository tools and a validated historical input are available. Use its native replay for order and cost behavior, and `model-study` or `model-cpcv` for trained forecasts. Keep an untouched chronological holdout outside all tuning. Anchor comparisons to identical data, cash and cost assumptions. Account for funding and venue constraints when evaluating perpetual contracts.

Report net return, drawdown, exposure, trades and the comparison baseline. Identify sample limitations and which checks actually ran. A favorable backtest still needs prospective and operational evidence before a strategy can advance.
