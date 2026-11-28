# Recorded market-event replay

The original brief §15 requires causal Nautilus replay and explicit execution assumptions. The candle archive cannot supply the five linear venue strategies' live inputs. The engine already returns bounded, authenticated feature observations, including exact decimal amounts and an input digest. Add a recorder for those inputs and replay them with actual observed book prices and displayed size. [Venue strategy inputs](DESIGN_VENUE_STRATEGY_EVIDENCE.md) · [Nautilus backtesting](https://nautilustrader.io/docs/latest/concepts/backtesting/)

## Archive and replay contract

- `quant-engine-research venue-capture` connects only to the existing same-user market capability and matching loopback origin. It captures a bounded window for one configured symbol, binds it to a single acknowledged stream, verifies every input digest, and publishes a private file at an unused path after the window validates. A disconnected engine, incomplete execution book, overlapping timestamps or lost capture period rejects the window.
- `quant-engine-research venue-replay` independently loads a sealed archive and a replay specification. The specification names one or more installed venue strategy IDs, the instrument increments and minimum sizes, sample partitions, IOC participation cap, fees, slippage, market impact and delay. Every comparison uses the same archive, time partitions and costs. Each declared window begins with zero inventory. The walk-forward measurements use fixed settings throughout.
- Decisions are timestamped at observation capture. The selected signal must predate the execution book's exchange timestamp by the configured delay. An unavailable signal abstains and keeps any current inventory. Unchanged book event timestamps provide a mark but contribute zero executable depth. Execution uses the smaller of the observed touch sizes on both sides, the configured participation fraction and a per-step cap. Quantities round down to the lot size. The observed spread and adverse execution adjustments remain in the evidence.
- The operator supplies the funding cadence and complete settled rates and marks for any settlement within the archive. These are applied to carried inventory before the next eligible fill. Indicated funding captured in the ticker remains a strategy input. [Bybit settled funding](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate)
- Saved reports bind the archive bytes, settings, installed implementation and execution traces. Return and tail statistics retain observation-based units. Candle-only annualization and approval receipts are omitted for these windows. Short captures can verify behavior and do not establish a trading edge.

## Build manifest

| Paths | Responsibility |
| --- | --- |
| `quant_engine/market_venue_api.py` | Publish the acknowledged observation period alongside the capture |
| `quant_engine/research_venue_archive.py`, `research_venue_replay.py`, `research_venue_cli.py`, `research_cli.py` | Bound, validate, publish and replay recorded venue inputs through the research CLI |
| `quant_engine/research_files.py`, `research_parquet.py` | Share atomic publication with existing research artifacts |
| `quant_execution/historical.py`, `quant_engine/research_metrics.py` | Reuse native IOC replay with an explicit funding valuation mark and observation-scale statistics |
| OpenAPI, generated SDK and Host test fixture | Maintain the live wire shape and existing consumers |
| Venue archive and replay regressions, bilingual READMEs, research runbook and build report | Causal timing, stored inputs, sizing, settlements, verified real public capture, and acceptance receipts |

The [Strategy Center replay design](DESIGN_STRATEGY_CENTER_VENUE_REPLAY.md) uses this archive workflow for operator-configured research. Prospective validation and promotion have separate evidence requirements.
