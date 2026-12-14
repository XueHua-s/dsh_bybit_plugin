# Bybit linear market strategy evidence

The original brief §7 and AT-018 require funding and basis research, open interest analysis, liquidation imbalance, order-book imbalance and volume profile. The funding-only strategy already runs on candle archives. The other five rules need observations that candle archives do not carry.

| Registered strategy | Input and research hypothesis |
| --- | --- |
| `funding_basis` | Use a fresh linear ticker. When the mark/index premium and indicated funding agree and clear separate thresholds, take the side opposite the funding payer. The premium is relative to the index, and the result is a single-instrument hypothesis. |
| `open_interest_momentum` | Confirm mark direction only when the published open interest size grows over a roughly one-minute same-connection interval. The comparison uses the mark and open interest from each endpoint of that interval. |
| `liquidation_imbalance` | Measure liquidated long and short base size over a complete observed minute. Follow the forced-flow direction once imbalance is material. A quiet minute returns a neutral signal. |
| `order_book_imbalance` | Compare summed bid and ask size across the same number of top levels per side. Produce a directional score only when imbalance clears the threshold and the spread is within range. |
| `volume_profile` | Build equal-width price bins weighted by executed trade size over a complete observed minute. Fade displacement of the latest trade from the highest-volume bin. A tie or a one-price profile produces a neutral signal. |

The public adapter owns derivative-field parsing, delta continuity and a bounded one-second sampled open-interest history. The local service owns per-stream readiness and converts one same-connection observation into immutable strategy inputs. The strategy package owns thresholds, normalized signals and registry metadata. Reuse the shared evaluator and add a typed read-only research endpoint and its DSH tool. Neither consumer makes its own exchange requests. [Bybit ticker](https://bybit-exchange.github.io/docs/v5/websocket/public/ticker) · [Open-interest units](https://bybit-exchange.github.io/docs/v5/market/open-interest) · [Liquidation side](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation) · [Public trades](https://bybit-exchange.github.io/docs/v5/websocket/public/trade)

Trade and liquidation outputs become measurable once one full minute has elapsed since acknowledgement. The retained trade tape is limited to 60 rows. Any incomplete or truncated window abstains. Use matched volume instead of assigning candle volume to inferred prices. Raw inputs, timestamps and coverage travel with signals so a caller can reproduce an observation outside the live engine. The API has no credential, order or approval authority. A candle-only archive explicitly declines these strategies before native replay.

## Build manifest

| Files | Purpose |
| --- | --- |
| `quant_strategies/venue_observation.py`, `venue_rules.py`, `families.py` | Immutable inputs, five deterministic rules, metadata and shared evaluation |
| `quant_engine/market_derivatives.py`, `market_data.py`, `service.py` | Validated derivatives and current-generation comparison inventory |
| `quant_engine/market_venue_api.py`, `market_stream_api.py`, `strategy_evidence.py`, `research_history.py`, `research_strategy_api.py` | Read-only capture, research catalogue, and explicit candle archive compatibility |
| `contracts/openapi/quant-engine.v1.json`, `quant-api-client`, `apps/dsh-plugin/src` | Generated contract, DSH research tool and Strategy Center compatibility |
| Strategy, market and Host fixtures, bilingual READMEs and build report | Deterministic calculations, warmup and reconnect, installed Host path, and acceptance evidence |

The scope leaves historical market-event archives and promotion of these rules pending. Package-wide implementation digests continue to bind candidate evidence to the installed source. The verification gate includes the root check and a public Testnet observation with the independently running engine.
