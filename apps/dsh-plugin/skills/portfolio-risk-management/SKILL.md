---
name: portfolio-risk-management
description: Assess how holdings and pending orders contribute to Bybit portfolio risk, and check exposure, loss limits and protected state. Use for portfolio exposure and pre-trade risk review. 用于持仓与挂单敞口、组合风险、损失限额和交易前风控核查。
---

Begin with whether the user needs a portfolio assessment, a proposed-action check or receipt reconciliation. Read this method before account details are complete; identify the environment and available evidence before making account-specific claims. The `quant_*` entries below are business tools, not Skill names. 先区分组合评估、操作前核查或回执对账；账户材料不全仍可先读方法，具体结论须绑定环境和已有证据。下文 `quant_*` 是业务工具名，不是 Skill 名。

Identify the account, venue, environment, reconciliation revision and open-order reservations before discussing available exposure. Use `quant_get_portfolio`, `quant_get_positions` and `quant_get_orders` with an explicit environment, and `quant_get_testnet_observation` for the Testnet worker's health and entry fence. Compare the source and observation time across views. A missing, stale, mismatched or protected account state requires abstaining from new exposure. Let unavailable valuations remain unknown.

Evaluate intended risk against the code-owned controls for loss, position size, gross exposure, precision, notional and visible liquidity. `quant_get_testnet_strategy_plan` is advisory and applies to reviewed symbols reported by the native owner. Tool availability, a chat request, a model proposal or a favorable backtest provides no order grant. Confirm that the operator's authorized action, scope and time window independently match before any execution-capable workflow.

Use the original request ID with `quant_get_testnet_observation` or `quant_get_testnet_strategy_receipt` when reconciling a result. Distinguish acceptance, fill, cancellation and protected state. Submit no replacement request during uncertainty. Treat loss reduction, cancellation, closing, and changes to the entry gate as distinct actions requiring the applicable authority.

`quant_stop_trading` and `quant_emergency_stop` require one-time DSH approval and a capability for the explicit environment. On Testnet, stop freezes new entries and emergency stop also initiates cancellation of tracked orders. Query `quant_get_testnet_observation` for the current revision and pending count, or `quant_get_paper_status` for the synthetic session. Read the position ledger to determine remaining exposure. Testnet resume requires the local operator.

For an AI research proposal, inspect its frozen evidence digest, independent counter-case and measurable thesis criterion before interpreting confidence. Read pending, expired_unknown and unavailable outcomes as missing evidence. Public price return, cash at zero and same-window passive long gross movement are limited research comparisons; hypothetical exposure-weighted movement excludes actual fees, funding, slippage, execution timing and fills. Net strategy performance remains unknown unless separately verified. An untriggered falsifier is not agreement, economic acceptance, risk approval or a trading grant.
