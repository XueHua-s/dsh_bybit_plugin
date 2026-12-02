---
name: quantitative-backtesting
description: Measure how a Bybit trading rule would have performed and compare strategies over the same history and costs. Use for backtests, net performance and held-out validation. 用于历史回测、同口径绩效比较、成本检验与样本外验证。
---

Begin with the rule, instruments, period and comparator. Read the method even if dates or a dataset are not yet supplied; establish the available sample and costs before reporting a result. `quant_*` names below are business tools; `quant-engine-research` is a repository CLI, not a Skill. 先明确规则、标的、期间和比较基准；缺日期或数据材料也可先读方法，取得实际样本与成本假设后再出结果。下文业务工具及仓库 CLI 不是 Skill 名。

Use `quant_backtest` for a single-asset long-only screen with `ma_cross`, `rsi_reversion`, or `breakout`. Record the symbol, category, interval, selected parameters, bar count, and per-side fee and slippage in basis points. The screen models a long or flat position. Check whether the last candle has closed and whether the sample represents the requested period.

For stronger validation, use the independent `quant-engine-research` CLI when the repository tools and a validated historical input are available. Use its native replay for order and cost behavior, and `model-study` or `model-cpcv` for trained forecasts. Keep an untouched chronological holdout outside all tuning. Anchor comparisons to identical data, cash and cost assumptions. Account for funding and venue constraints when evaluating perpetual contracts.

Report net return, drawdown, exposure, trades and the comparison baseline. Identify sample limitations and which checks actually ran. A favorable backtest still needs prospective and operational evidence before a strategy can advance.
