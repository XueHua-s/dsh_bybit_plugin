---
name: portfolio-risk-management
description: Assess portfolio exposure, order reservations, loss limits and protected state before a Bybit Quant trade decision.
---

Identify the account, venue, environment, reconciliation revision and open-order reservations before discussing available exposure. Use `quant_get_portfolio`, `quant_get_positions` and `quant_get_orders` with an explicit environment, and `quant_get_testnet_observation` for the Testnet worker's health and entry fence. Compare the source and observation time across views. A missing, stale, mismatched or protected account state requires abstaining from new exposure. Let unavailable valuations remain unknown.

Evaluate intended risk against the code-owned controls for loss, position size, gross exposure, precision, notional and visible liquidity. `quant_get_testnet_strategy_plan` is advisory and applies to reviewed symbols reported by the native owner. Tool availability, a chat request, a model proposal or a favorable backtest provides no order grant. Confirm that the operator's authorized action, scope and time window independently match before any execution-capable workflow.

Use the original request ID with `quant_get_testnet_observation` or `quant_get_testnet_strategy_receipt` when reconciling a result. Distinguish acceptance, fill, cancellation and protected state. Submit no replacement request during uncertainty. Treat loss reduction, cancellation, closing, and changes to the entry gate as distinct actions requiring the applicable authority.

`quant_stop_trading` and `quant_emergency_stop` require one-time DSH approval and a capability for the explicit environment. On Testnet, stop freezes new entries and emergency stop also initiates cancellation of tracked orders. Query `quant_get_testnet_observation` for the current revision and pending count, or `quant_get_paper_status` for the synthetic session. Read the position ledger to determine remaining exposure. Testnet resume requires the local operator.

For an AI research proposal, inspect its frozen evidence digest, independent counter-case and measurable thesis criterion before interpreting confidence. Read pending, expired_unknown and unavailable outcomes as missing evidence. Public price return, cash at zero and same-window passive long gross movement are limited research comparisons; hypothetical exposure-weighted movement excludes actual fees, funding, slippage, execution timing and fills. Net strategy performance remains unknown unless separately verified. An untriggered falsifier is not agreement, economic acceptance, risk approval or a trading grant.
