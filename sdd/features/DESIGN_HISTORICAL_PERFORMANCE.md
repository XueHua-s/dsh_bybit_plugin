# Historical performance accounting

AT-026 and §15 require strategy comparisons on common data and costs with
net trade performance and tail risk. The current replay reports aggregate
equity and execution costs. Its missing metrics are closed-position profit
factor, win rate, expectancy, empirical tail loss, and explicit slippage
attribution. [Define](DEFINE_BYBIT_AI_QUANT.md) · [Replay design](DESIGN_HISTORICAL_RESEARCH_REPLAY.md)

## Decisions

- Rebuild position episodes from native fill quantities, sides, prices and
  commissions. Begin a new episode at entry from flat or when a trade
  reverses the position. Allocate a reversal fill's commission by quantity.
  Charge each funding observation to the carried position before processing
  fills at that timestamp. Reconcile closed and open P&L to the replay's
  terminal equity. A partial reduction leaves the current episode open.
- Calculate profit factor, win rate and expectancy on closed episodes,
  including commissions and funding. Preserve the separate mark-to-market
  result for any open episode. Return null for ratios with an undefined
  denominator. Report counts of closed episodes and hourly tail samples.
- Use the same ordered hourly return series for Sharpe, Sortino, and the
  empirical 95% VaR and expected shortfall. Use the average of the worst
  5% of elapsed hourly returns with fractional weight on the boundary
  observation. Report loss magnitudes as fractions. Add geometric annual
  return divided by maximum drawdown alongside the existing linear Calmar
  estimate. Use fixed-precision Decimal logarithm and exponentiation for
  matching artifact hashes in the isolated runtime and on the host.
  Leave unidentifiable metrics null.
- Measure execution shortfall against pre-cost reference marks. Attribute
  modeled slippage from executed reference notional and the declared
  slippage setting. Maintain unchanged native fills, costs and input
  identities. Window artifact digests cover the expanded metrics. Previously
  recorded strategy evaluations and their receipts remain addressable by
  their original hashes.

## Files and verification

| Files | Responsibility |
| --- | --- |
| `research_trade_performance.py` | Reconstruct signed position episodes and reconcile P&L |
| `research_metrics.py`, `research_history.py` | Attach closed-trade, tail and slippage metrics to every existing CLI window |
| `test_research_metrics.py`, `test_research_history.py` | Calculate known partial exit and reversal results, test undefined and impaired cases, and verify native replay and CLI output |
| Research runbook, bilingual README and build receipt | Explain metric units and how to reproduce the public-data comparison |

Compare two installed strategies on the same archived BTCUSDT input and
cost assumptions. Verify repeatability and compare native execution traces
and input hashes with the prior artifact.
[Nautilus reports](https://nautilustrader.io/docs/latest/concepts/reports/) · [BIS market risk definitions](https://www.bis.org/committees/bcbs/basel-framework/standard/mar/10/inforce/2022-01-01/published/2019-12-15)
