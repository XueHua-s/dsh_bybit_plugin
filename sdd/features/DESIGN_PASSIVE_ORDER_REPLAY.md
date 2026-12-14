# Passive order evidence for grid trading and market making

The strategy library requires grid trading and market making. Both need working limit orders, time priority assumptions, partial fills and explicit cancellations. The sampled venue archive carries the best bid and ask with size vectors, plus a rolling list of price, size and timestamp observations. It drops the other level prices, trade identity and aggressor side. Its native replay submits IOC orders. These differences prevent that archive from supporting a passive fill claim. [Bybit order book stream](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook) · [Bybit public trades](https://bybit-exchange.github.io/docs/v5/websocket/public/trade) · [Nautilus venue data](https://nautilustrader.io/docs/latest/concepts/backtesting/data-and-venues/)

## Market data and replay

- Capture a bounded, opt-in single-symbol public Testnet stream for offline research. Reuse the Bybit frame parsers and continuity checks. Keep a book snapshot and subsequent deltas with prices, sizes and exchange sequence, and deduplicated trades with exchange ID, price, size and aggressor. Preserve arrival order across streams and record the local observation time so a later frame cannot influence an earlier decision. Write only validated fields. Abort capture on a reconnect, book reset, overflow or coverage break and publish an archive only after continuity checks.
- Use the matching inputs supported by the locked NautilusTrader version. Pin the passive matching behavior with fixtures before wiring a public archive into the runner. Define a conservative rule using opposing recorded trades and credited quantity. Preserve market-by-price queue assumptions in every result. An initial snapshot, a trade seen before submission, a duplicate print, a same-side print or a size-only cancel cannot justify allocating a maker fill. [Nautilus trade-based execution](https://nautilustrader.io/docs/latest/concepts/backtesting/trade-based-execution/)
- Maintain outstanding orders in the isolated backtest with native acknowledgement, partial fill, rejection and cancel events. Calculate reserved exposure from filled inventory and all orders that can still fill. Pause order replacement until cancellation is settled. At the final observation, cancel working orders and value the carried inventory, fees and funding.
- Include the archive digest, matching and timing assumptions, order events, fills and code hashes in the retained research report. Keep the existing candle and sampled-tick research entry points available for their compatible strategy versions.

## Policies

| Policy | Order behaviour |
| --- | --- |
| Grid | Establish tick-aligned levels around one observed anchor per partition. Divide a bounded budget across levels. Open one order per level and limit inventory accumulation. A filled order may replenish its paired exit at the neighboring level. Track cumulative filled quantity so a partial fill cannot schedule a larger exit. |
| Market making | Maintain at most one bid and one ask around a causally observed reference price. Refresh at an explicit interval and skew quoted size or distance toward reducing inventory. Cap both worst-case positions including open quantities. Pause quotes when market data loses continuity. [Hummingbot market-making behavior](https://hummingbot.org/strategies/v1-strategies/pure-market-making/) |

## Acceptance

- Deterministic fixture shows a resting order survives until a later trade, partial volume cannot be reused, the grid replenishes only filled inventory, and stale market-making quotes are cancelled before replacement.
- A missing initial snapshot, an out-of-order observation or an invalid book update rejects the archive. Re-reading identical data and settings produces the same trace digest.
- A finite public Testnet capture uses read-only subscriptions and verifies one complete archive and deterministic local replay. Zero observed fills is a valid outcome and is reported explicitly.
- Strategy Center offers the two versions for compatible archives once evidence reaches these checks. The research catalog confers no trading authority.

## Locked engine feasibility probe

A one-off `python/.venv/bin/python` probe ran NautilusTrader 1.231.0 against a synthetic L2 book with queue position tracking and consumption enabled. A 0.200-unit post-only buy joined 0.100 units already at the bid. A same-side buyer print and an initial 0.050-unit seller print produced zero fills. Subsequent seller prints filled 0.075 and 0.125 units as maker. The order ended filled with no working orders. This passed with exit 0. The first harness attempt exited 1 because the existing IOC quote fixture requires three quotes. The final probe constructed the single synthetic quote directly. Cancellation, actual capture and policy validation remain open.

## Implementation boundaries

| Module | Responsibility |
| --- | --- |
| Existing Bybit book and trade parsers | Validate exchange frames for both service observations and the recorder. The book parser also accepts the recorded receive clock when revalidating a tape. |
| Engine passive archive, capture, and venue CLI | Own the bounded tape format, typed normalization, strict continuity, one-session Testnet transport, and private publication. |
| Execution passive fills | Use the simulation clock to admit only a matching opposing print whose exchange time follows native submission. Keep venue queue and liquidity consumption in Nautilus. |
| Strategy policies and passive native runner | Produce deterministic working quotes and use native lifecycle events to update inventory and retain evidence. |
| Passive replay adapter | Bind an archive to instrument increments, market data ordering and verifiable run settings. A delayed print from before the most recent observed depth is removed before native matching so it cannot reduce that depth's queue. |

The CLI entry point `quant-engine-research passive-replay` runs a continuous tape and returns an archive- and implementation-bound report with native fills, quotes, cancellations and funding evidence. Strategy Center uses the same runner for each configured window and the full tape.

For Strategy Center, register operator-selected tape and settings pairs at engine startup through the same capability boundary as the existing venue replay. A compatible manifest must identify a passive tape distinctly from sampled market events, including actual record counts, an archive digest and an assumptions digest. The caller selects manifest and strategy identities. For windowed runs, reconstruct each starting book from the last state known at the partition boundary, reset simulated inventory and reserve a separate final mark. Require independent bounds for each evaluation window and preserve full-run execution alongside those windows. Expose the new manifest through OpenAPI, generated SDK validation and the panel, then verify comparison and exact readback across an engine restart using the existing immutable result store.

## Strategy Center contract

- The operator sets development, holdout and rolling fold sizes in observed depth records. Their sum must exactly cover the tape. Include at least two observations per window and two folds. Use millisecond boundaries in the API and retain nanosecond timestamps in the underlying traces.
- Each partition starts at its first received depth update. Apply earlier depth updates only to reconstruct the book. Start with fresh cash, inventory and queue, then consume trades strictly within the window using the existing passive runner. Value the final book known before its right boundary. The native window runs continuously over the whole tape. These rolling windows evaluate fixed policy settings without parameter fitting.
- A `passive_tape` manifest exposes depth and trade counts and compatibility for both strategy versions. Use a common operator spec for instrument rules, funding, costs, and per-run capital. Preserve the continuous trace and each measured window's metrics and digests in the existing immutable repository. Revalidate the passive implementation, archive and spec identity when reading reports.
- The Strategy Center exposes the same archive selector and replay actions for both strategies. The compiled Host comparison and generated SDK must reject mismatched clock scope, incorrect partition coverage and entries outside the manifest's strategy set.

The affected boundaries are the passive replay adapter and dataset loader, strategy metadata and registry entry points, engine startup and report storage, the generated contract and panel, and the associated HTTP, SDK and installed-process acceptance tests. Earlier tape records stay available through the existing CLI.
