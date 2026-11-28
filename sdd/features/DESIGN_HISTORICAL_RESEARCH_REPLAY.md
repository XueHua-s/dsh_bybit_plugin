# Reproducible historical strategy replay

2026-11-23. Original §§10 and 15 and [Define](DEFINE_BYBIT_AI_QUANT.md)
AT-024 through AT-026 require reproducible experiments and final Nautilus
validation. The research ledger accepts reviewed results. The existing
Nautilus fixture uses stationary quotes and a single batch of predefined
orders. Neither produces chronological evidence for the strategy used by
the Testnet planner.

## Decisions

- Add an offline replay for installed deterministic built-in strategies on
  explicitly sourced one-hour USDT-linear OHLCV and realized funding data.
  Validate complete contiguous hours and a complete configured funding grid
  before calculation. Pin the normalized dataset, cost assumptions and exact
  strategy implementation/defaults by SHA-256. Reject missing inputs before
  opening a replay. The research command has no exchange endpoint or account
  configuration. It loads no user code or model binaries.
- Evaluate the same fixed defaults and 128 closed-bar window used by the live
  planner. Separate signal formation from execution by a positive bounded
  delay in hours. At the execution boundary use the next available indexed
  open for the limit and sizing, and earlier reported volume for modeled book
  capacity. Only historical funding observations available at the signal
  boundary can enter features. The order target never reads the execution
  candle's high, low, close or volume.
- Use NautilusTrader's finite BacktestEngine with one offline USDT perpetual
  and event-driven IOC limit orders. Feed bounded modeled depth, spread,
  slippage and market-impact assumptions. Read actual fill quantity, price
  and taker commission from native events. Mark the cash and signed inventory
  for P&L and charge the archived funding rates at modeled hourly opens
  against the carried exposure. Starting cash, instrument increments,
  minimum order notional, depth fraction and signal sizing are explicit.
  Limit to funded 1x exposure. Hourly OHLCV cannot prove historical spread,
  displayed depth, intrahour prices, or liquidation behavior. Distinguish
  modeled assumptions from measured native fill results in the evidence.
- Use disjoint historical, held-out, and rolling forward test windows. The
  fixed default configuration stays frozen throughout. Rolling lookbacks
  are only past context, not retraining. Run a continuous native pass over
  the entire scored interval as a separate final historical replay. Pass
  receipts attest to valid completed observation and fills, not expected
  profitability. Report net return, drawdown, Sharpe, Sortino, Calmar,
  turnover, exposure, fees, funding and modeled execution friction.
- Add `quant-engine-research replay` with explicit read-only dataset input.
  Return a bounded JSON experiment artifact with stable fill and window
  hashes. The command can emit a compatible draft evaluation when given a
  separately completed isolation receipt. Carry forward the existing manual
  review and paper gates. The historical CLI has no approval-writing action.

## Files and verification

| Files | Responsibility |
| --- | --- |
| `quant_execution/historical.py`, `fixtures.py` | Own offline market replay, native IOC fills and funding-aware equity, reusing precision-safe quote and book construction |
| `quant_engine/research_history.py`, `research_metrics.py`, `research_cli.py` | Validate inputs, partition windows, compute result metrics and export review evidence |
| `quant_execution/tests/test_historical_replay.py`, `quant_engine/tests/test_research_history.py` | Verify native fills, liquidity and cost effects, time alignment, split invariants, deterministic artifacts and CLI contract |
| `.github/workflows/ci.yml` | Include the existing strategy and portfolio project gates in the blocking Python job |
| `docs/runbooks/strategy-research-approval.md`, README in English and Chinese, Build report and architecture audit | Document source shape, assumptions and actual evidence |

Verify synthetic edge cases and run the same command on a snapshot of public
Bybit Testnet data. Keep external data out of automated CI and document the
snapshot identity. [Bybit Kline](https://bybit-exchange.github.io/docs/v5/market/kline)
and [Nautilus data and venues](https://nautilustrader.io/docs/latest/concepts/backtesting/data-and-venues/)
provide candle and matching semantics. The pinned Nautilus engine behavior
is also exercised against local fixtures.
