# Market-event replay in the Strategy Center

Original §15 and §18 require comparable native backtests and visible strategy reports. The CLI can replay five venue rules on recorded market data. The strategy catalogue and DSH dashboard currently accept only candle archives. [Recorded replay](DESIGN_VENUE_ARCHIVE_REPLAY.md) · [Strategy Center](DESIGN_DSH_STRATEGY_CENTER.md)

- Operators configure `--venue-dataset ARCHIVE SPEC` on the loopback market engine. At startup the engine loads canonical data and validated replay settings, checks the window, book and settlement assumptions, and rejects duplicate IDs across candle and event archives. Up to four market-event archives can be configured. The catalogue exposes their real sample cadence, dates, digests and supported strategy IDs. Paths and settings supplied by a browser or a tool are outside the request contract.
- The existing catalogue, run and completed-performance APIs serve both archive types by exact version. Candle records retain their wire fields and validation. A market-event manifest carries its own time and coverage fields. The research Lab still resolves candle inputs through its candle-only reader. Both replay types share the existing native execution lock and publish the in-process comparison together on success. Output is research-only.
- The DSH dashboard filters archives by compatibility, provides a deliberate replay button, and reads completed reports from the same engine session. The action uses a separate authenticated POST with a same-origin request header. It binds the result to the requested strategy and archive. Market-event reports render UTC seconds and per-observation tail risk. The existing dialogue comparison compares two to four installed versions on one archive and one setup.

| Paths | Responsibility |
| --- | --- |
| `research_venue_replay.py`, `research_venue_cli.py`, `research_venue_datasets.py` | Share prepared replay between the CLI and operator-configured datasets |
| `research_strategy_api.py`, `research_strategy_models.py`, `research_strategy_reports.py`, `bootstrap.py`, `api.py` | Validate configuration and publish typed research observations |
| Market-engine OpenAPI, generated SDK, `strategy.ts`, `host-tools-strategies.ts` | Validate both archive and replay shapes and preserve version and scope checks |
| `strategy-center-contract.ts`, `host-strategy-center.ts`, browser component and translations | Filter, explicitly run and display replay reports |
| Python API, SDK and dashboard regressions, readmes and runbooks, build report | Configuration, authorization, selection, competing requests, regression and native end-to-end acceptance |

Verify the exact returned archive and strategy across catalogue, single run, comparison and completed read. A failed comparison must leave no new partial reports. Test old-style candle responses, rejected archive and strategy combinations, cross-origin POST rejection and stale browser responses. Promotion and trade admission continue to require their own evidence.
