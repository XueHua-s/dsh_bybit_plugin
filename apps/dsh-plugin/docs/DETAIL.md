# Bybit quant

A Bybit toolkit for DeepSeek Harness: the agent can read live market data, backtest a
strategy on real candles, run an **AI decision track** whose views are journaled and scored,
run a simulated USDT book, and validate exchange-order intent as a preview. Separately configured native Testnet and Mainnet owners can submit orders only within their current operator authorization, account identity, reconciliation and risk limits. New installations use Testnet. The background loop and Mainnet execution are disabled by default. OAuth alone does not authorize execution, and an accepted request does not guarantee a fill. A **Bybit** entry in the sidebar opens a dashboard with the candle chart, the AI decision card, the paper book, and the last backtest. Chart symbol, market, and timeframe controls change the displayed market data.

- **Instruments and watchlist** shows spot and USDT perpetual listings, trading status,
  price ticks, quantity steps and minimums. Search covers the entire category, including
  results from later exchange pages. Save up to 24 selections across markets and pages.
  The Host stores the display preference beside its state file, separately for each environment. This view
  uses public Testnet data in a Testnet Profile and public Mainnet data in Demo and Live.
- **AI research team** displays Testnet research job progress, analyst reports and advisory
  conclusions. Open the latest job or look up an earlier report by its job ID. Stored job
  metadata identifies the provider and model used for each job.
  Only completed jobs with a terminal proposal have a **Final research proposal**.
  A **Frozen draft** is separately labeled while review is pending or after an
  unfinished run. It remains audit evidence and grants no trading authority.
  Missing final proposals stay explicit; historical expiry is retained and labeled.
  Its **Repository source evidence** form directly checks a reviewed root/blob/raw
  URL and optional revision/path without model routing (Testnet with AI enabled).
  It shows the exact selected commit/file, independent source/implementation,
  license and version proof outcomes, complete hashes and bounded plain-text
  excerpts. A miss or unavailable file remains explicit; no account is accessed.
- **Strategy center** reads installed strategy versions, completed replay reports and retained
  research candidates. With Testnet native observation configured, it shows authorized versions
  and up to 12 recorded strategy plans with their order receipts and planned portfolio weights.
- **Risk management** reads the selected Demo, Testnet or Mainnet owner's policy and signed exposure (limits remain unknown when not supplied),
  order reservations and up to 20 recent risk, emergency or authorization events. Account evidence
  expires after 30 seconds. AI simulation limits have their own section. The emergency button prepares
  a scoped DSH conversation draft for the operator to send and review through the one-time approval flow.
- **Settings** shows the active environment, default instrument, analysis intervals, simulated risk limits,
  and automation state. It links to the individual strategy versions and native risk settings. An
  explicit API permission check returns the key's access mode and supported permission flags.
- **Exchange history** searches Bybit for closed USDT perpetual orders or fills through the configured native
  account owner. Select a UTC date range of up to seven days. Pagination retains the selected range and
  omits duplicated records from later pages. Run a fresh search after the page handle expires.

In a new Testnet Profile, **Trading environment · Testnet** identifies the account environment. **Market data · Bybit public Mainnet** identifies the ordinary chart’s public price feed. The source row marks cached snapshots and refreshes. A missing quote or unidentified source displays **Source unknown**.

- **Market data** — ticker, candles, order book, funding history, and instrument rules for
  USDT perpetuals (`linear`) and spot. The ordinary chart, bybit_market, backtest and local paper/AI tools use public Mainnet prices even in a Testnet or Demo Profile. The instruments/watchlist panel and research-team evidence use public Testnet data in Testnet. That panel uses public Mainnet data in Demo/Live. These are separate from signed account observations.
- **Backtests** — `ma_cross`, `rsi_reversion`, and `breakout`, single asset, long-only, full
  notional per trade, fees and slippage on both sides. Returns total return, buy & hold,
  max drawdown, win rate, profit factor, Sharpe, fee drag, and the strategy's current signal.
- **Paper book** — a simulated USDT account that fills at the live mark, tracks average
  price, realized and unrealized PnL, and keeps a trade journal. It never touches the
  exchange.
- **AI candidate universe** — `quant_watchlist` sets the symbols the AI is allowed to analyze
  and choose from. It is not a command to trade every listed symbol. It can set, add, or remove
  an optional allow-list, and each name is verified against the exchange. With no configured or
  saved allow-list, AI tools discover candidates from Bybit's complete Instrument Info catalogue
  and a current ticker snapshot. They keep active USDT Spot or linear perpetual instruments
  with valid quantity/price rules, at least USD 1 million 24-hour turnover, and a spread no
  wider than 75 bps, then expose up to 30 candidates ranked by turnover. A non-empty allow-list
  only narrows that set. The AI chooses up to four candidates for detailed analysis at a time,
  may choose none, and may abstain. Dashboard filters affect only the displayed market data.
- **Signal library** — `quant_signals` evaluates published, attributed algorithms on eligible
  candidates and selected timeframes: Supertrend, Squeeze Momentum (Bollinger inside Keltner), Ichimoku
  cloud state, Donchian breakout, and Wilder's ADX/DI regime. Each returns a directional
  score, and the weighted consensus is deliberately conservative: a squeeze that is still
  compressing casts no vote.
- **AI simulation track** — `quant_brief` assembles multi-timeframe trend, volatility regime,
  funding, order-book imbalance, and the risk limits. `quant_decide` records a strict
  decision (action, size, confidence, stop, take, horizon, thesis, invalidation) and opens a
  hypothetical position only when the **code-owned risk gate** accepts it. `quant_review` scores the journal
  (hit rate, expectancy, R, Brier calibration, drawdown, buy-and-hold baseline). The model
  supplies the thesis, the code supplies the arithmetic and the veto.
- **Runtime boundary** — conversation-triggered operation is the default. The optional background
  AI loop is disabled by default. In ordinary Testnet mode it records simulated decisions.
  Internal-paper mode uses the separately configured synthetic service. With a matching native
  Testnet owner, `testnetProposalSocket`, current operator strategy grant and eligible reviewed
  evidence, it can instead request a bounded native Testnet strategy plan. The owner recomputes
  and risk-checks the plan. In Live, the scheduler uses the separate `mainnetProposalSocket`
  to request one reviewed strategy target per cycle under an expiring owner grant. The owner
  independently checks the target before forwarding an eligible order to Nautilus.
  Keep the scheduler off while the operator verifies the first Mainnet order and its signed fill.
- **Execution boundary** — `bybit_trade` only previews create, cancel, cancel-all and close intent.
  `dryRun: false` returns `execution_authority_unavailable` before any Bybit request. It does not
  become an execution tool after OAuth or owner setup. Native execution uses separate scoped
  capabilities, operator authorization and durable owner receipts. Healthy prices, OAuth, or a
  connection do not prove account, reconciliation, admission or execution readiness.

## Tools

| Tool | What it does | Needs a key |
|---|---|---|
| `bybit_market` | ticker / candles / order book / funding / instrument rules | no |
| `bybit_account` | wallet balance, open positions, open orders | yes, read |
| `bybit_trade` | create, cancel, cancel-all, close preview. This tool never submits | optional, read-only previews |
| `quant_backtest` | backtest a strategy on real candles and return metrics plus the current signal | no |
| `quant_paper` | status, buy, sell, reset the simulated book | no |
| `bybit_instruments` | discover listed instruments (spot / USDT-USDC perpetuals), filter by quote, contract type, name | no |
| `quant_watchlist` | list / set / add / remove eligible AI candidates. Does not request trades | no |
| `quant_signals` | Supertrend, Squeeze, Ichimoku, Donchian, ADX + consensus on eligible candidates | no |
| `quant_brief` | multi-timeframe brief plus the risk limits | no |
| `quant_decide` | journal one decision, risk-gate it, update the simulated AI track | no |
| `quant_review` | score the journal, calibration, and the baseline | no |

## Quick start

Ask in the conversation:

- 「BTC 现在多少钱？资金费率多少？」 → `bybit_market`
- 「用 ma_cross 快 10 慢 30 在 ETHUSDT 4h 上回测 800 根」 → `quant_backtest`
- 「按刚才的信号，模拟盘买 500 USDT 的 ETH」 → `quant_paper`
- 「先生成简报，再明确记录一条模拟观点」 → `quant_brief` → `quant_decide`
- 「这套 AI 决策现在表现如何？」 → `quant_review`
- 「看一眼我的模拟盘」 → `quant_paper` status。或点侧边栏的 **Bybit**

## Configuration

For the standard account connection, open **Bybit → Settings → Connect with Bybit OAuth** and select the subaccount. No configuration Bundle is needed for this connection.

Native services and advanced nonsecret settings use a separate configuration-only Bundle:

1. Preserve the complete current Host config and check higher-priority overrides. The patch replaces the config object rather than merging omitted fields.
2. Give the configuration Bundle its own package name and version. Declare `dsh.bundle.patch` in its manifest. Target `bybit-quant` with the complete config and no secret values.
3. Install and enable the product first. Install the configuration archive through the official **Plugin Manager** after the product. Choose **Enable now** when offered.
4. For upgrade or rollback, retain the config archive and remove its layer before replacing the product. Reinstall and enable that layer after the chosen product. Check the effective settings and service observations.

Do not edit managed Profile files. [Configuration Bundle steps](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/desktop-public-market.md#apply-a-configuration-only-bundle) · [Install and replace](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/dsh-bundle-upgrade.md#install-or-replace)

| Field | Default | Meaning |
|---|---|---|
| `env` | `testnet` in the Bundle patch | `demo`, `testnet`, or `live` (real money) |
| `apiKeyEnv` / `apiSecretEnv` | Environment-specific names below | Names of a complete environment pair. Prefer the DSH-managed OAuth connection. Do not put credential values in plugin configuration |
| environment variables | — | Testnet: `BYBIT_API_KEY` / `BYBIT_API_SECRET`. Demo: `BYBIT_DEMO_API_KEY` / `BYBIT_DEMO_API_SECRET`. Mainnet: `BYBIT_MAINNET_API_KEY` / `BYBIT_MAINNET_API_SECRET`. Each pair must be complete and from one environment |
| `credentialsFile` | `$DSH_HOME/bybit-quant/credentials.json` | Standalone encrypted credentials. DSH OAuth normally uses its credential manager. Demo uses `demo/credentials.json`. Mainnet uses `live/credentials.json`. Testnet selects `testnet/` if the root belongs to another environment or an isolated target already exists |
| `maxOrderNotionalUsd` | `24` in the Bundle patch | Preview-only ceiling for one proposed order (`price × quantity`) |
| `paperBalanceUsd` | `10000` | Starting cash of the simulated book |
| `defaultSymbol` | `BTCUSDT` | Symbol used when a tool call omits one |
| `defaultCategory` | `linear` | `linear` (USDT perpetual) or `spot` |
| `backtestFeeBps` | `6` | Default fee per side used by `quant_backtest` |
| `recvWindowMs` | `5000` | Signed-request receive window |
| `timeoutMs` | `15000` | Per-request HTTP timeout |
| `stateFile` | `$DSH_HOME/bybit-quant/state.json` | Local simulated book and journal, not the venue ledger. Demo uses `demo/state.json`, Mainnet `live/state.json`. Testnet may select `testnet/` as above. Owner databases are separate |
| `mainnetStatusBaseUrl` | `http://127.0.0.1:8768` | Loopback origin for the independently configured Mainnet owner |
| `mainnetSessionId`, `mainnetObservationSocket` | — | Owner session and private observation socket |
| `mainnetControlSocket` | — | Separate private socket for Mainnet activation, stop, emergency cancellation and position reduction, backed by DSH one-time approval |
| `aiEnabled` | `true` | Turns the AI decision track on or off |
| `aiStartEquity` | `paperBalanceUsd` | Starting equity of the AI track |
| `aiRiskPerTradePct` | `1` | A stop hit may cost at most this share of equity. Enforced in code |
| `aiMaxPositionPct` | `50` | Largest single position as a share of AI equity |
| `aiMaxOpenPositions` | `2` | Concurrent AI positions |
| `aiMaxDailyLossPct` | `3` | Trading stops for the day after this loss |
| `aiMaxDrawdownPct` | `20` | Trading stops after this drawdown from peak equity |
| `aiSymbols` | `[]` | Empty enables dynamic discovery. A non-empty list narrows eligible AI candidates, independent of panel filters |
| `aiTimeframes` | `[240, 60, D]` | Brief timeframes, primary first |
| `aiBackgroundLoopEnabled` | `false` | Opt in to periodic bounded Agent cycles. Native Testnet strategy requests additionally require the separate owner, proposal scope and grant described above |
| `testnetProposalSocket` | — | Separate native Testnet strategy-request capability. Observation or OAuth alone grants no execution |
| `aiBackgroundLoopIntervalMs` | `900000` | Cycle cadence, clamped to 1 minute–24 hours |
| `aiBackgroundEnvironment` | `testnet` | `testnet` or `internal_paper`. Demo and Mainnet are rejected |

Authorize an AI sub-account from the repository root with `pnpm --filter @bybit-quant/dsh-plugin oauth -- start`
for Testnet, or add `--env=live` for Mainnet. Keep `start` running through the Bybit browser
authorization, then use the same environment flag with `exchange`, `accounts`, and `select`.
The separate `create` action creates a new AI sub-account only when explicitly requested.
The standalone selected pair is encrypted in the environment-specific credentials file above. See [key protection and rollback](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/credential-storage.md). In DSH use the managed OAuth connection without copying its keys into configuration. Separately, Mainnet
tokens and keys never overwrite Testnet files. Mainnet OAuth grant, code exchange, and a
read-only account-list request succeeded against Bybit on 2026-11-19. The list was empty, so
no Mainnet AI sub-account was selected. That dated observation is not a current account discovery or execution result. OAuth by itself does not grant execution. Native owner setup and independent operator approval remain required.

Existing profiles may retain former allowLiveTrading, allowTestnetTrading, or allowMainAccount
keys after an update. The plugin ignores those legacy flags. They cannot enable bybit_trade submissions or replace a native owner authorization.

## Safety

- Default local state lives under `$DSH_HOME/bybit-quant/` (`~/.dsh/bybit-quant/` if DSH_HOME is unset), not the workspace. Demo uses `demo/`, Mainnet `live/`, and Testnet normally the root or its isolated `testnet/` target. Explicit paths take precedence. [Credential isolation and rollback](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/credential-storage.md) explains read-only legacy sources. Unmarked history is not a Demo venue ledger.
- Market and account observations are read-only. Protective actions prepare a scoped DSH conversation draft and still require its one-time approval and an independently configured control principal. Optional native-paper controls are separate from exchange execution. An observation socket cannot authorize a stop, resume or order.
- In Demo, Testnet and live Profiles, **Account and trading** reads the Profile's reconciled owner and shows USD equity, USDT balances and P&L, signed positions and working orders, and recent managed-order fills.
- The plugin validates preview quantities against the instrument step, minimum quantity,
  minimum notional, and `maxOrderNotionalUsd`. This ceiling is preview-only and grants no
  exchange execution capability.
- The shipped Bundle uses `[TESTNET]`. Mainnet requires a live Profile and separate credentials.
  Mainnet order admission defaults to protected. `quant_enable_live_trading` requests bounded activation,
  `quant_get_mainnet_observation` reports readiness and cancellation progress, and `quant_stop_trading` revokes new entry.
  `quant_emergency_stop` also authorizes cancellation of tracked working orders.
  `quant_reduce_mainnet_position` requests independent approval for one reduce-only IOC limit order and revokes entry at confirmation.
  In a live Profile, **System and runtime status** includes a read-only **Check Mainnet** action.
  The separate operator order socket belongs to the owner process. Testnet orders likewise need a separately launched native owner and current operator authorization. Its strategy requests also require admitted strategy evidence. Owner rejection, pending reconciliation and missing evidence remain visible. This installation guide does not establish venue fill acceptance.
- Missing credentials leave signed account reads unavailable. Credential loading fails closed for a malformed selected file, environment mismatch, partial
  environment pair, or partial Harness Credential Store pair is rejected. Key and secret halves
  are never combined across sources.

## AI decision workflow

1. The model first calls `quant_brief` without symbols to receive a fresh candidate snapshot,
   then chooses up to four eligible candidates for detailed `quant_brief` and `quant_signals`
   evidence. It decides which eligible symbol or symbols merit a decision, or abstains. Panel
   filters never enter this choice.
2. For each symbol it actually selects, the model may call `quant_decide` with a falsifiable
   thesis and an invalidation. `quant_signals` gives it objective signal facts (which signal
   says what, and why the consensus is flat) instead of raw candles to eyeball.
3. The risk gate checks per-trade risk, position cap, open positions, daily loss, and
   drawdown. A rejected decision is journaled without a fill — the model can shrink its size
   or decide flat.
4. Accepted decisions open a simulated position with the declared stop, take, and horizon.
   `quant_decide` and `quant_review` settle open positions against fresh 1h candles first
   (stop, then take, then horizon at market).
5. Every decision stores the brief hash and a compact context snapshot, so a later review can
   replay what the model saw.

These steps run when an Agent calls the tools in a conversation or in an explicitly enabled
ordinary background simulation cycle. The separately authorized native Testnet mode uses owner strategy requests instead of these local simulated writes. A cycle is a bounded Agent turn, not a persistent trading process.
An ended turn does not prove that `quant_decide` wrote a journal entry. The loop does not turn
the Bundle into an unattended exchange trader.

## Supported instruments

Nothing is hard-coded: `bybit_instruments` reads Bybit's live catalogue
(`/v5/market/instruments-info`) and the watchlist verifies every symbol against it.
AI candidate discovery is also automatic: each refresh reads the complete catalogue and current
ticker snapshot, applies the eligibility and liquidity rules above, and fails closed if discovery
is unavailable. A configured or saved allow-list can narrow candidates. An empty list does not
fall back to fixed symbols. The AI still selects the instruments it analyzes or decides on.

| Type | Category | Status |
|---|---|---|
| Spot | `spot` | supported (incl. Tokenised stocks such as `AAPLXUSDT`) |
| USDT perpetual | `linear` | supported |
| USDC perpetual | `linear` | supported (`BTCUSDC` and friends) |
| Equity perpetual | `linear` | supported (e.g. `AAPLUSDT`, `MSFTUSDT`, `SPYUSDT`) |
| Inverse contract (`BTCUSD`) | `inverse` | later — quantity is in USD contracts, not base coin |
| Options | `option` | later — different pricing and settlement model |

## Signal attribution

The library re-implements published methods rather than importing a repository, so every
formula is readable and testable here:

| Signal | Origin |
|---|---|
| Supertrend | ATR band trend, popularised on TradingView and re-implemented across freqtrade strategies |
| Squeeze Momentum | LazyBear's TradingView indicator (Bollinger inside Keltner + momentum histogram) |
| Ichimoku | Goichi Hosoda's cloud. Standard TradingView drawing |
| Donchian | The Turtle channel rule |
| ADX / DI | J. Welles Wilder, *New Concepts in Technical Trading Systems* (1978) |

Public strategy repositories (`freqtrade/freqtrade-strategies`, `microsoft/qlib`,
`AI4Finance-Foundation/FinRL`) are useful as ideas and for factor lists, but copying them
wholesale imports their overfitting and their stack. If a specific method is worth adopting,
it belongs here as a readable, tested function with its own backtest.

## Limitations

- Backtests are single-asset, long-only, no leverage, no funding cost, and fill at the next
  close with configured fees and slippage. They are research, not a forecast.
- The AI track fills at the live mark with a flat fee, models no funding cost and no
  slippage beyond the fee, and settles stops against 1h candles — a real stop would fill
  worse in a gap.
- The AI track is a paper book. It is not evidence of skill until the journal has enough
  closed decisions and the Brier score and expectancy hold up out of sample.
- Market data is REST polling. The panel polls every 5 seconds and the Host caches a
  snapshot for 4 seconds. The panel reads the authenticated bridge route
  `GET /api/bybit-quant` (`?view=health` for diagnostics), so it answers only a signed-in
  browser of this Host, exactly like the rest of the Web GUI.
- Local account, authorization and lifecycle regressions use synthetic fixtures and native sandboxes.
  They do not prove that a particular real account can submit or fill an order. Check the owner’s
  current signed preflight, grant, reconciliation and request receipt. Do not infer these from OAuth.
- The ordinary Host market views use REST polling. The separately installed Python market/owner services use their configured public/private WebSocket streams and expose reconciliation and reconnect status. Installing this Bundle does not launch those services. No options, inverse-contract execution or copy-trading flow is provided here.
- Historical acceptance and research results retain the version and conditions of their original
  reports. This documentation update does not re-run or improve those results and grants no trading authority.
