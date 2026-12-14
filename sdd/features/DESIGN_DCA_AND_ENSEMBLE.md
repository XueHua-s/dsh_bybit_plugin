# Scheduled DCA and fixed-weight strategy ensemble

The advanced catalogue in §§7 and 8 calls for DCA and ensemble composition. The current catalogue exposes single-instrument exposure signals and its offline IOC replay. Add a scheduled fixed-quote-budget strategy for isolated USDT perpetual research and an ensemble of existing closed-bar signals. [DCA definition](https://www.investor.gov/introduction-investing/investing-basics/glossary/dollar-cost-averaging) · [Nautilus order instructions](https://nautilustrader.io/docs/latest/concepts/orders/)

- DCA partitions start with the same declared initial cash and a fresh installment schedule. Divide the allocated share of initial capital into equal USDT budgets. Submit at most one buy IOC at each installment time, sizing against the modeled ask with fees and instrument increments. A partial fill or a missed installment leaves the residual cash unspent. Carry inventory, funding and equity into later marks. Each validation window uses the same schedule rules and cost assumptions. The final mark has no installment.
- DCA requires an offline capital and schedule context. Register and expose it in the Strategy Center with the `1h` archive contract. A candle-only live signal request returns an explicit unavailable result. DCA cannot create a Testnet strategy approval draft from this replay.
- The ensemble combines trend strength, multi-timeframe momentum and Z-score reversion with fixed nonnegative weights. Weights are normalized once against all chosen components. If a weighted member lacks data, abstain. If neither direction clears the agreement threshold, return a flat target. Retain constituent outputs and agreement for attribution. Each constituent independently follows the same closed-bar cutoff and the ensemble follows the existing risk and approval boundary.
- Store both results using the existing research database. Compare on the same archive with the same delay, quote depth, fees and validation partitions. The native result traces contain actual simulated fills. Catalogue registration and simulation confer no order authority.

| Paths | Responsibility |
| --- | --- |
| `quant_strategies/advanced.py`, `families.py` and package export | Advanced strategy metadata, validation and ensemble computation |
| `quant_execution/historical.py`, `quant_engine/research_dca.py`, `research_history.py` | Native buy budget sizing and isolated per-window installment schedules |
| `quant_engine/research_backtest_results.py`, tests, docs and report | Include schedule code in replay identity, verify registry and persistence, report results on shared market data |

Verify regular buy timestamps, native partial fill without catch-up, cash and fee bounds, funding and a terminal mark. Verify contradictory signals, missing component data, disabled weights, causal boundaries and replay receipts. The remaining grid, market-making, statistical arbitrage and model-policy work keeps its separate scope.
