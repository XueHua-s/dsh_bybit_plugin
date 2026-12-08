# Offline reinforcement learning for a USDT perpetual

The project brief requires offline training on archived market data and chronological backtesting for a reinforcement-learning strategy. The catalogue currently has no trained RL policy. The existing historical study accepts bounded target exposures and applies the same Nautilus fees, latency, hourly liquidity, lot size, and funding settlement logic to each policy.

## Policy and validation

- Use tabular Double Q-learning as the reproducible first benchmark. Fit two action-value tables with randomly assigned updates and seeded exploration. Freeze policy choices during each replay. The state consists of lagged short and medium return buckets and the last requested target. Actions use cash, one-quarter or one-half of the configured exposure allowance. This caps modeled exposure at half of equity before fills. Ties select the lowest exposure. [Original Double Q-learning algorithm](https://proceedings.neurips.cc/paper_files/paper/2010/hash/091d584fced301b442654dd8c23b3fc9-Abstract.html)
- Use closed hourly candles and the existing signal delay for features. Each training transition uses a return between two archived opens, the applicable settled funding rate and the configured cost of a change in target. Keep the training proxy explicit. Track the prior requested target in the state and keep inventory, lot rounding, partial fills and settlement in the native evaluation. Record that this is an unlevered long-only benchmark with no liquidation emulator in the training proxy.
- End training before the validation signal cutoff, including the last observed outcome. Freeze the resulting policy for its whole window. Apply the same rule to development, out-of-sample, rolling and continuous runs with causal refits as appropriate. Run always-flat and constant-exposure benchmarks through the same replay. Preserve both frozen Q tables, cutoffs, target paths, native fills and performance together with the archive, parameter and implementation identities.
- Use the target-weight interface audited in FinRL-X and review ElegantRL's twin value estimates as a comparison. Implement the compact tabular benchmark independently from the original Double Q-learning algorithm. [FinRL-X](https://github.com/AI4Finance-Foundation/FinRL-Trading) · [ElegantRL](https://github.com/AI4Finance-Foundation/ElegantRL) · [Project repository audit](../../docs/research/github-repository-audit.md)

## Build scope

| Area | Implementation |
| --- | --- |
| Quant strategies | Add a discrete, deterministic Double Q-learning implementation under the dedicated research policy package. |
| Quant engine | Add a bounded study CLI that reads the existing archive format, prepares purged chronological transitions, produces frozen target paths, and evaluates three policies using the same historical runner. |
| Evidence | Cover learning, deterministic replay, holdout mutation causality, exact time and cost scopes, archive-backed execution, and positive or negative comparison outcomes. Run the installed-wheel public-history read and offline study as separate steps. |

This first benchmark has offline research status. An approval, prospective paper run and requirements for a live risk owner are separate governed steps.
