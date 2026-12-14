# Bybit AI Quant

**Bundle 1.8.5.** Download the CI artifact, extract the ZIP and select the `.tgz` in DeepSeek Harness **Plugins**. Enable the Bundle. Open **Bybit → Settings → Connect with Bybit OAuth** and select your subaccount. New installations use Testnet. The desktop connection uses DSH's credential manager. For standalone use, the terminal commands and native owner encrypt new credentials with AES-256-GCM. macOS stores the master key in Keychain. On a headless host, the operator supplies a separate protected key file. Existing files remain readable and can be encrypted with the appropriate `protect` command. [Credential protection, backup and rollback](docs/runbooks/credential-storage.md) · [Download and verify the Bundle](#install-the-bundle) · [Previous 1.7.8 acceptance](sdd/reports/ACCEPTANCE_1_7_8_2026-12-04.md) · [Previous 1.7.7 acceptance](sdd/reports/ACCEPTANCE_1_7_7_2026-12-04.md) · [Previous 1.7.6 acceptance](sdd/reports/ACCEPTANCE_1_7_6_2026-12-03.md)

The Demo dashboard connects to its own account owner. Open **Bybit → Risk management** to see the selected account’s reconciled exposure and risk events. Choose **Internal paper** to inspect the simulated ledger. The Demo trading panel shows recent fills and lets you query order or execution history. On small screens, swipe within a table or focus it with Tab and use the arrow keys to see the remaining columns. A Demo emergency stop needs a separate control connection and one-time DSH approval. Its status shows how many managed orders still await cancellation. [Installed Bundle guide](apps/dsh-plugin/README.md) · [Demo connections and controls](docs/runbooks/demo-reconciliation-owner.md)

The six bilingual skills cover research, backtesting, portfolio risk, market analysis, repository review and operations. To inspect a reviewed GitHub file, enable AI research in Testnet and open **Bybit → AI research team → Repository source evidence**. Paste the file URL and select **Check source**. The panel shows the selected commit and file, matched or unavailable proofs, and the excerpts actually displayed. Each license has its own result. For the TradingAgents thesis review, use revision `1.0.1` and path `specs/skills/thesis-review/SKILL.md`, or paste its pinned file link. The same verifier serves the chat tool `quant_get_research_reference`; its `reference.evidenceSummary` covers the selected source and related files. The index covers 14 repositories and 26 snapshots. In the five-question Qwen3-4B check, ordinary chat fully substantiated none of the four positive cases. Use the panel to check which files the chat actually cites. [TradingAgents example](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/thesis-review/SKILL.md) · [Reviewed sources](docs/research/github-repository-audit.md) · [Source and chat evaluation](sdd/reports/ACCEPTANCE_1_7_6_2026-12-03.md)

In **Bybit → AI Research Team**, open a job to see which roles submitted an accepted report, where the team stopped, and whether a frozen proposal has an independent counterargument and a follow-up price observation. Engine 0.5.5 evaluates strategy admission from native out-of-sample fills, cash and passive benchmarks, and a sealed prospective paper record. Back up an existing engine database and apply Alembic revision `0035_mainnet_proposal_timing` or later before starting the 0.5.5 Mainnet owner. [Strategy approval](docs/runbooks/strategy-research-approval.md#record-and-approve) · [Database backup and recovery](sdd/reports/ADR_MIGRATION_BACKUP.md)

Across four frozen out-of-sample weeks, the BTCUSDT/ETHUSDT dynamic selector returned an average of −0.895% after execution costs. Cash returned 0% and the same-budget passive long benchmark returned +1.722%. These results support research and paper use. The selector fell short of the live admission benchmarks. Reproduce the frozen study with `quant-engine-research selector-study-freeze` and `selector-study-replay`. [Period returns and replay conditions](sdd/reports/evidence/selector-replay-1.7.2-2026-12-03.json) · [Original strategy review](sdd/reports/STRATEGY_QUALITY_REVIEW_2026-12-02.md) · [Selector study design](sdd/features/DESIGN_CAUSAL_SELECTOR_STUDY.md)

![Installed research panel showing accepted, attempted and unstarted roles in a synthetic job](docs/research/research-team-en.png)

The historical Mainnet check used an existing OAuth subaccount for signed reads and a 16.6488 USDT margin simulation. Bybit accepted the simulation; order and execution history showed zero entries. That grant included wallet transfers, so the owner correctly denied live dispatch. The current live path uses an explicit bounded policy and activation; its first real order still requires local user takeover, and venue acceptance remains pending. [Historical acceptance](sdd/reports/ACCEPTANCE_2026-12-03.md) · [Autonomous Mainnet design](sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md)

If the browser does not return automatically, enter the authorization code from this attempt in local DSH Settings and select **Exchange code** within five minutes. Select the verified subaccount UID and confirm **Bybit OAuth is connected** before linking the independent Mainnet engine. Use the reviewed contract's minimum executable size and signed available margin when planning the local acceptance. [Mainnet OAuth and first order](docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

On a machine that requires a local HTTP proxy, configure DSH's launch environment for OAuth and public market requests. Give the separate Mainnet owner the same route through `--proxy-url` for preflight, reconciliation and Nautilus. [Mainnet network setup](docs/runbooks/mainnet-reconciliation-owner.md#run-the-signed-preflight)

Bybit AI Quant is a DeepSeek Harness (DSH) Bundle with a TypeScript Host and browser Client, organized in an Nx and pnpm workspace. The Python uv workspace supplies market ingestion, persistence, simulated paper execution and native Testnet and Mainnet owners. The dashboard displays Bybit market data, deterministic indicators, backtests, paper results and runtime status. Chart filters affect display data. The background loop defaults to off. Testnet and Mainnet execution each require a separately configured native owner and expiring operator grant. Mainnet scheduling is accepted only in a live Profile with that owner configured.

The independent Python engine consumes public Testnet WebSocket tickers and 50-level order books. DSH uses a generated, runtime-validated TypeScript SDK for engine and owner observations. Nautilus powers historical replays and the isolated sandboxes used to verify the native order lifecycle. The official Plugin Manager handles desktop installation and upgrades. The handoff records the installed version and acceptance evidence. [Current handoff](sdd/handoffs/HANDOFF_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Architecture audit](sdd/reports/ARCHITECTURE_IMPLEMENTATION_AUDIT_2026-11-19.md)

The independent Testnet worker joins signed account reads with private WebSocket events. The default mode observes a protected account. A trusted launcher can separately authorize a single IOC limit order, cancellation of a specific open order, a partial reduction or a full-position close. The worker checks current evidence, hands the durable command to Nautilus, and continues protected reconciliation. The Nautilus sandbox has verified fills, cancellation, reductions and closes. The signed Testnet order preview returned Bybit code `10024`, leaving venue fill acceptance pending. [Testnet reconciliation worker](docs/runbooks/testnet-reconciliation-owner.md) · [Signed acceptance record](sdd/reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#已批准的-testnet-oauth-验收)

The Mainnet scheduler can run an opt-in bounded proposal loop. Each cycle gets a fresh Agent session, may submit at most one proposal from the owner's immutable reviewed strategy roster, and uses the original request ID for durable recovery. The owner independently checks the active grant, account and reconciliation generation, strategy approval, market freshness, margin and risk before Nautilus dispatch. Same-direction reductions and flattening are allowed only as reduce-only IOC orders capped by the target delta, fresh signed position, grant notional, visible depth and instrument quantity rules; a proposal cannot reverse an open position. After the one-time grant is approved, later cycles run without per-order approval inside its expiry and limits. The first real Mainnet order requires the user to take over locally and complete the handoff. The Mainnet status card also shows proposal queue depth, timestamped proposal age and strategy version, durable risk vetoes, reconciliation age and process health. Strategy rollback disables scheduling, revokes the grant, restores the last reviewed owner policy, and requires a fresh generation and grant. [Mainnet owner and loop setup](docs/runbooks/mainnet-reconciliation-owner.md#enable-the-unattended-proposal-loop) · [Loop contract](apps/dsh-plugin/src/prompts/bybit-quant/background-mainnet/LOOP_SPEC.md)

The Demo and Testnet operators can separately approve a fixed-quantity stop-loss or take-profit limit exit. The signed account projection retains venue conditional-order states and trigger parameters. A waiting or triggering order is treated as a working obligation by native admission and protective controls. [Demo exit](docs/runbooks/demo-reconciliation-owner.md#authorize-one-native-demo-position-exit) · [Testnet exit](docs/runbooks/testnet-reconciliation-owner.md#reduce-close-or-place-a-conditional-exit)

Use `quant-engine-bybit-owner` to configure a native Demo or Testnet account in a private terminal, run signed preflight and start protected reconciliation. The launcher passes credentials and any separately approved action to the native owner through distinct pipes. [Testnet launcher](docs/runbooks/testnet-reconciliation-owner.md#local-operator-launcher) · [Demo launcher](docs/runbooks/demo-reconciliation-owner.md#local-operator-launcher)

The native handoff checks the cached quote and funding timestamps, visible liquidity, limit price and minimum order notional. Admission binds signed USDT capital, gross positions and outstanding order reservations to the same account revision. An approval against a changed reservation book must be recalculated. For a supported USDT Unified wallet, observed loss and drawdown use recorded equity and checked transaction windows with transfers removed. The estimate source combines Bybit's margin tiers, configured leverage, Nautilus prices and 48 paired hourly mark-price returns. Its cross-margin result measures a gross adverse-move scenario. The sandbox exercises the assembled handoff.

## Install the Bundle

A successful [CI run](https://github.com/XueHua-s/dsh_bybit_plugin/actions/workflows/ci.yml), including a draft PR, provides a `bybit-quant-ci-<checkout SHA>-<attempt>` download under **Artifacts**. The artifact appears after the required verification, macOS Keychain and PostgreSQL jobs pass and the packaging job builds, unpacks and secret-scans its inputs. Fork PRs may first need a maintainer to approve the workflow. GitHub keeps the CI download for 14 days and requires sign-in.

Extract the downloaded ZIP into a new directory. It contains one DSH `.tgz`, six `bybit_quant_*.whl` workspace packages, the two generated SBOMs, hash-pinned `native-runtime-requirements.txt`, `manifest.json` and `SHA256SUMS`. Verify every file from that directory:

```sh
sha256sum --check SHA256SUMS
# macOS alternative:
shasum -a 256 --check SHA256SUMS
```

Use **Plugins → Install Bundle** with the verified `bybit-quant-dsh-plugin-1.8.5.tgz`. Install the base native engine using the packaged wheels and hash-pinned third-party requirements. The artifact manifest records the PR head, build checkout, package versions, file sizes and SHA-256 values. [Native engine installation](#offline-native-execution-and-verification-limits)

If no successful, unexpired artifact is available, build from source. Node/pnpm/uv, `tar`, `unzip` and `gitleaks` must be on PATH. The following makes the same finite download set in a new directory outside the checkout, including a fresh source build and archive scan:

```sh
pnpm install --frozen-lockfile
uv sync --project python --locked --all-groups --extra postgres --extra vectorbt --extra qlib
artifact_dir="$(mktemp -d)/downloads"
node scripts/ci-artifacts.ts --output "$artifact_dir"
```

The local manifest records whether the checkout has uncommitted changes. To install directly from `apps/dsh-plugin`, build the Host and browser entries with the commands below. Then select the built directory in the official Plugin Manager. Its `install_bundle` operation updates the Harness profile.

```sh
pnpm install --frozen-lockfile
pnpm build
pnpm bundle:check
```

Keep the packed archive in a persistent directory before installing it. The Bundle includes compiled commands for terminal OAuth, credential status, state backup and the research sandbox. The dashboard clears the previous quote when you change symbol, market or interval and shows account information after the Host responds. A successful operator backup survives later dashboard saves, and an interrupted replacement can restore its last committed snapshot. [Installed Bundle instructions](apps/dsh-plugin/README.md)

The Bundle patch inserts the `@bybit-quant/dsh-plugin` Host row and defaults to `[TESTNET]`. It contains no credentials. Use the Plugin Manager for lifecycle operations and keep user-owned state and credential files under `$DSH_HOME/bybit-quant/`. The deployment runbook covers archive verification, linked installations and rollback. [Bundle upgrade runbook](docs/runbooks/dsh-bundle-upgrade.md)

To reproduce the disposable CLI lifecycle check without touching the active
Harness profile, run `pnpm --dir apps/dsh-plugin run bundle:lifecycle`. It
packs the current Bundle and uses the official DSH CLI in a temporary
`DSH_HOME` to install it, upgrade it by one patch version, reinstall the
original version, and remove it. After each operation it verifies the hashes
of synthetic credential, OAuth and trading state files at the plugin's default
paths. A second disposable SDK profile uses the official `plugin_manager`
tool and Host update service against a loopback registry to verify runtime
registration, upgrade, automatic restoration after a rejected update, and
unload. Set `DSH_BUNDLE_ARCHIVE` to an absolute `.tgz` path to run the lifecycle
against that exact packed artifact. Set `DSH_BIN` if the installed DSH CLI is
outside the standard macOS application locations and `PATH`.

The disposable CLI and Host checks also passed on DSH `0.2.3-alpha.2` with Node.js `24.22.3`. [Alpha lifecycle results](sdd/reports/BUILD_REPORT_DSH_ALPHA_LIFECYCLE.md)

## Dashboard

The **Trading environment** badge identifies the account Profile. In a new Testnet Profile the ordinary chart uses public Mainnet prices by default, and the native engine reads Testnet. The chart’s **Market data** row shows the source and marks cached snapshots and refreshes. A missing quote, a custom endpoint or an older Host that omits the source shows **Source unknown**.

A completed research job with a terminal proposal shows a **Final research proposal**. Independent review in progress and failed, timed-out or unsealed jobs can retain a separately labeled **Frozen draft**, which is audit evidence without final-decision or trading authority. Jobs without a terminal proposal have no final proposal. Historical completed reports keep their original validity times and show **Expired** after expiry.

Open **Instruments and watchlist** in the Bybit dashboard to search spot and USDT perpetuals and inspect their trading rules. Select up to 24 instruments across markets and pages, then save the selection. The list is stored beside the configured Host state file, with a separate list for each environment. The panel uses unsigned public Testnet data in a Testnet Profile and public Mainnet data in Demo or Live. The `quant_watchlist` tool separately manages the AI candidate allow-list.

In a Testnet Profile, expand **AI research team** to follow the latest job or look up an earlier job by the ID returned by `quant_start_research_team`. The panel shows each role's progress, the model selected for that job, market and strategy reports, bull and bear cases, and the portfolio manager's rationale and proposal expiry.

Scheduled reports show the model's mean absolute forecast error and the training-mean baseline on the same observations. The strategy report records the paired sample count, the verified comparison, and a measurable next check. When a later report meets the observation requirements, the Host records the outcome and evidence digest and makes them available to the next strategy review. [Scheduled research](docs/runbooks/strategy-research-approval.md#bring-scheduled-evidence-into-dsh-research)

Open **Strategy center** for the installed strategy versions and their default parameters. Select a replay archive to view the completed Nautilus report for that version. The center lists retained research candidates and shows authorized versions, operator-pinned versions, transition weights and order outcomes from the configured Testnet owner.

Six built-ins use closed candles for trend strength, rate of change, multi-timeframe momentum, statistical mean reversion, volatility expansion and volatility regimes. They are discoverable in Strategy Center and can run in historical replay. An execution approval requires current research and paper evidence. [Closed-candle strategies](sdd/features/DESIGN_CLOSED_BAR_STRATEGIES.md)

Strategy Center also compares **DCA** and **Ensemble** on the same hourly archive. DCA models scheduled fixed-USDT purchases for a linear perpetual and is available for offline research. Ensemble combines trend strength, multi-timeframe momentum and mean reversion, with a weighted agreement threshold before taking a position. Reports retain Nautilus fills, fees and funding assumptions. [Replay instructions](docs/runbooks/strategy-research-approval.md#replay-historical-data)

The research CLI captures public Testnet depth and trades for **grid** and **market making**. With a passive tape configured, Strategy Center compares their development, holdout, rolling and full-run results. The research database retains the reports and native order traces across restarts. [Passive replay instructions](docs/runbooks/strategy-research-approval.md#replay-grid-and-market-making-orders)

The research CLI also captures and replays a **statistical-arbitrage pair** of USDT perpetuals. Start the engine with `--pair-dataset ARCHIVE` to run the pair from Strategy Center and see both symbols, qualification, calibration windows and residual exposure. The research database retains the joint Nautilus trace, including fills and funding by leg. [Paired replay instructions](docs/runbooks/strategy-research-approval.md#replay-a-statistical-arbitrage-pair)

Open **Risk management** to see the configured owner's limits, fresh reconciled exposure and recent risk events. A Demo Profile reads the Demo account. Use the explicit Risk ledger selection to inspect the separate internal paper owner; unavailable Demo evidence never falls back to paper. Paper daily loss uses a UTC start-of-day equity reference and its drawdown uses the session peak. These references survive a protected owner restart. Older paper sessions without recorded references show the gap. The AI simulation has its own limits. With emergency control configured, **Prepare emergency stop** prepares a DSH conversation draft for the selected environment. The operator sends the draft, then reviews the one-time approval.

Open **Settings** to review the account environment, instruments, strategy defaults, risk limits and automation settings. Testnet checks available funds and API permissions automatically when you open Settings or connect with OAuth. Expand **API permission details** to see the reported permissions and optional IP binding. The signed native preflight determines account and instrument eligibility. [Testnet account checks](docs/runbooks/testnet-reconciliation-owner.md#check-the-oauth-key-and-funds)

In **Account and trading**, expand **Exchange history** to search closed USDT perpetual orders or fills in a UTC date range of up to seven days. The configured Testnet or Mainnet owner verifies the account for each signed page. Exchange order history may be delayed, and available order statuses depend on the selected dates. [Bybit order history](https://bybit-exchange.github.io/docs/v5/order/order-list)

## Available tools

- `bybit_market`, `bybit_instruments`, and `bybit_account` read public market/instrument data or authenticated account data. The compatibility account tool reports only validated account fields. Its `key` view shows account type, access, IP-binding status, recognized permissions and expiry.
- `quant_signals`, `quant_backtest`, and `quant_watchlist` provide deterministic indicators, long-only backtests, and an exchange-verified symbol list.
- `quant_paper` operates a local simulated USDT book.
- `quant_brief`, `quant_decide`, and `quant_review` build a market brief, apply code-side limits to an AI proposal, journal simulated decisions/positions, and score completed simulations.
- `quant_start_research_team` takes a `symbol` and `category` (`linear` or `spot`) in Testnet mode. Use the returned `jobId` with `quant_get_research_team` to follow the seven analysts, the portfolio manager’s frozen draft, the independent challenge and the final proposal when the job completes. The team uses the DSH profile's selected model, unsigned Testnet public data and the local engine's strategy evidence. It has research access only. Job records live in `research-team/` beside the Host state file. [Research team design](sdd/features/DESIGN_DSH_RESEARCH_TEAM.md)
- `quant_analyze_sentiment` combines public Testnet funding and open interest with recent Cointelegraph headlines and Hacker News comments for supported assets. Results identify source coverage and label external excerpts as untrusted. The team gives raw excerpts only to its restricted sentiment analyst. [Sentiment evidence design](sdd/features/DESIGN_DSH_SENTIMENT_EVIDENCE.md)
- `quant_get_research_reference` accepts reviewed GitHub repositories, revisions and paths, including the TradingAgents skills. The result identifies the selected commit and reports verification separately for the source and each reviewed license file. In team jobs, the restricted Strategy Researcher uses those notes to form testable hypotheses. [Repository audit](docs/research/github-repository-audit.md)
- `quant_get_engine_status`, `quant_get_market_snapshot`, `quant_get_market_orderbook`, `quant_get_market_liquidations`, and `quant_get_market_trades` read public Testnet data through the generated SDK. Depth covers up to 50 levels per side. The trade tape shows up to 60 unique trades matched in the last minute. Liquidation and trade windows use the current acknowledged connection. [Market service](docs/runbooks/engine-service.md#http-observation-and-lifecycle)
- `quant_get_instrument_metadata` reads versioned public Testnet spot and USDT perpetual specs for configured symbols. It preserves exact precision and venue order limits, with the original observation time and a stale marker after an unsuccessful refresh. [Instrument metadata storage](docs/runbooks/engine-service.md#instrument-metadata-storage)
- `quant_get_venue_strategy_evidence` reads five research strategies from the same public Linear Testnet connection. It returns funding basis, open-interest momentum, liquidation imbalance, order-book imbalance and trade volume profile with sampled inputs and per-feed coverage. Configure a recorded archive with `--venue-dataset ARCHIVE SPEC` to run a compatible version from the Strategy Center or compare versions with `quant_compare_strategies`. [Market-event replay](docs/runbooks/strategy-research-approval.md#replay-recorded-market-events)
- `quant-engine-research venue-capture` records a continuous window of those inputs. `venue-replay` compares the strategies offline in Nautilus using observed bid and ask prices, delayed signals, capped depth, fees and explicit funding settlements. Reports are for research. [Market-event replay](docs/runbooks/strategy-research-approval.md#replay-recorded-market-events)
- `quant_get_testnet_observation` reads native Testnet reconciliation and entry control, or finds a durable order receipt by its original request ID.
- `quant_get_testnet_strategy_plan` computes advisory targets for symbols in an operator-reviewed Testnet strategy roster. The native owner supplies closed-hour candles, funding and reconciled portfolio evidence. [Strategy roster setup](docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-plans)
- `quant_request_testnet_strategy` submits one strategy request from the active armed Testnet cycle. `quant_get_testnet_strategy_receipt` retrieves the durable result by the original request ID.
- In a configured live Profile, `quant_get_mainnet_strategy_plan`, `quant_request_mainnet_strategy` and `quant_get_mainnet_strategy_receipt` expose the reviewed Mainnet roster, one bounded proposal per cycle and its durable receipt. They do not expose credentials or a raw order transport.
- `quant_get_paper_status`, `quant_start_paper`, `quant_stop_paper`, `quant_submit_paper_order` and `quant_get_paper_command` address the separate native synthetic service; mutations require explicit paper configuration and default-off control opt-in.
- `bybit_trade` previews create, cancel, cancel-all and close intent locally. `dryRun: false` returns `execution_authority_unavailable` before any Bybit request. Native order controls use their own authorization and owner connection.

The Host's `quant_backtest` tool screens single-asset long-only strategies using fees and slippage. Use the independent native research runner to validate funding and execution assumptions.

## Bybit read-only tools

| Tool                     | Reads                                                                                                                                                                            |
| ------------------------ | -------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `bybit_test_connection`  | Public server time by default. Set `scope` to `signed` to verify that the configured account can read V5 account information.                                                    |
| `bybit_get_account`      | Unified Trading Account balances with an optional `coin` filter.                                                                                                                 |
| `bybit_list_instruments` | Spot or linear rules, with optional `symbol` or `baseCoin` filters. Use `nextCursor` for linear pages. Spot has no cursor, so check `truncated` and narrow the filter as needed. |
| `bybit_get_market_data`  | Ticker, candles, order book, recent public trades, funding history, or instrument rules. Candle pages return all received rows, oldest first. Funding rates are fractions.                             |
| `bybit_get_positions`    | Open linear positions for a symbol or settlement coin. The default settlement coin is USDT.                                                                                      |
| `bybit_get_orders`       | Open spot or linear orders. Linear defaults to USDT when a symbol is omitted. Spot can query across symbols.                                                                     |

The public read tools in this table use Testnet in a Testnet Profile and public Mainnet data in a Demo or Live Profile. The response includes `dataEnvironment`. Signed reads use the account environment and resolve credentials through the Host. Positions and orders return `nextCursor` for continuation. Prices, quantities, and balances use decimal strings. Unavailable values such as account-wide available balance in some margin modes are returned as `null`.

The Bybit read tools return `rate_limited` when Bybit enforces a limit and `cooldown` when the Host postpones an affected read locally. Both include `retryAfterMs`. The Host health response counts the two events under `runtime.bybitReadLimits`.

## Market analysis tools

`quant_analyze_market` reads one explicit symbol and returns a closed-candle window, order-book quality, and evidence for trend, volatility, breakout, liquidity, and market stress. `quant_detect_market_regime` returns the same classifications and their indicators. Set `interval` to `15`, `60` (default), `240`, or `D`. Both report the venue timestamp and data environment. Missing or stale candles yield unknown classifications. These results are research observations.

## Strategy research tools

Use `quant_list_strategies` to find installed versions and local archives. `quant_get_strategy_details` reads a version’s metadata and default parameters. `quant_run_backtest` runs a single installed version through NautilusTrader. `quant_compare_strategies` runs two to four versions on the same archive, cost assumptions and time windows. `quant_get_strategy_performance` reads a result from the current engine process. It can be reproduced by replaying the retained archive after restart.

To make a validated hourly USDT perpetual archive available, append `--strategy-dataset /absolute/path/dataset.json` to the existing `quant-engine` command. Use the returned `dataset_version` in DSH. The archive supplies closed candles, settled funding, instrument rules, costs and the chronological splits. Results include held-out and walk-forward windows, fill-based costs and hashes. The separate `quant_select_strategy` tool needs the protected Testnet observation service and returns the selector’s advisory choice or abstention.

Testnet strategy plans identify upward and downward trends, ranges, high and low volatility, breakouts, market stress and abnormal liquidity. The planner records the candle window and fresh top-of-book evidence. During market stress or abnormal liquidity the affected symbol receives no strategy target. Low-volatility and breakout strategies require an explicit review for the observed regime. [Testnet strategy plans](docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-plans)

In Strategy Center, expand a recorded Testnet strategy transition and open **Reconciled fills and costs**. The view joins signed fills to the strategy version and review that directed each order. It shows the weighted fill price, reported USDT fees and slippage from the midpoint recorded at decision time. Older records can have unavailable fees or slippage. [Testnet execution evidence](docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-execution-evidence)

Use **Testnet closed-position P&L** in Strategy Center to query a symbol for a UTC date. The report shows realized P&L, funding, fees and sampled drawdown for positions closed on that date with a verified single strategy owner. It can follow an opening into the preceding day and displays gaps in signed ledger coverage. [Testnet position performance](docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-position-performance)

Configure a separate research result database at `0027_strategy_backtest_results` to recover candle, market-event and paired backtests in Strategy Center after an engine restart. The database retains the replay settings and complete continuous execution evidence. [Result storage and recovery](docs/runbooks/engine-service.md#research-result-storage)

## AI research lab

`quant_research_factor` measures one Alpha158 factor on chronological archive partitions. It includes only samples whose future return is realized inside the same partition. `quant_generate_strategy_candidate` records a versioned parameter configuration linked to a factor report. `quant_evaluate_strategy_candidate` compares that frozen configuration with the installed defaults on a later, disjoint archive. `quant_evaluate_model` runs a registered frozen model on a later archive, with a training-mean forecast baseline and a native factor-strategy baseline. `quant_get_research_report` retrieves these records or registered model-evidence metadata by digest. [Candidate validation workflow](docs/runbooks/strategy-research-approval.md#validate-a-strategy-candidate)

Start `quant-engine` with `--strategy-dataset /path/to/archive.json`. Select a separate migrated result database with `--research-artifacts-postgres-service bybit-quant-research-output` or `--research-artifacts /path/to/artifacts.sqlite`. To evaluate registered models, select the read-only source with `--research-model-ledger /path/to/model-registry.sqlite` or `--research-model-postgres-service bybit-quant-models`. Supply the model version and original training evidence digests. The tools return structured summaries. The result database retains the full native evaluation and sample evidence. [Result storage setup](docs/runbooks/engine-service.md#research-result-storage) · [Model registry setup](docs/runbooks/strategy-research-approval.md#retain-a-trained-model-version)

Use `quant-engine-research candidate-paper-trial` to run the exact frozen configuration with fresh public Testnet quotes and native simulated fills. The paper journal links the result to the original comparison and recorded parameters. [Prospective candidate paper workflow](docs/runbooks/strategy-research-approval.md#run-the-frozen-candidate-in-prospective-paper)

`quant-engine-research approve-candidate` records a scoped Testnet review of the frozen parameters after matching the isolated replay and the durable paper fills. Rollback restores the prior version through the existing approval ledger. [Candidate approval workflow](docs/runbooks/strategy-research-approval.md#approve-a-frozen-strategy-candidate)

Run generated JavaScript candidates through the operator's `sandbox:run` command. It returns a bounded research receipt with the source hash, pinned image and cleanup status. [Isolated candidate workflow](docs/runbooks/strategy-research-approval.md#run-a-generated-javascript-candidate-in-isolation)

`eval:research-team` runs the DSH research prompts with a local model against fixed evidence and verifies the resulting advisory receipts. [Model behavior evaluation](docs/runbooks/strategy-research-approval.md#evaluate-the-dsh-research-model)

`eval:background` exercises the scheduled Host against synthetic market and Testnet-owner responses. It checks tool order, simulated position changes, risk rejection, duplicate receipts, and the conditions for requesting a Testnet strategy. [Background decision evaluation](docs/runbooks/strategy-research-approval.md#evaluate-the-dsh-background-decisions)

`eval:paper` runs the scheduled DSH model with the Python paper service and checks synthetic fills and original receipt recovery against the temporary database. [Internal-paper evaluation](docs/runbooks/strategy-research-approval.md#evaluate-the-dsh-internal-paper-cycle)

An active paper session refreshes its synthetic market evidence every 60 seconds and preserves original cycle receipts across refreshes. [Paper service runbook](docs/runbooks/paper-service.md)

## Trading ledger and paper controls

`quant_get_portfolio`, `quant_get_positions` and `quant_get_orders` take an explicit `environment` of `internal_paper`, `demo`, `testnet`, or `mainnet`. Each view includes its source, capture time and session generation. Exchange views require the configured owner, a healthy private stream and a fresh revision. Demo and Mainnet views are scoped to their matching DSH Profiles, with `env: demo` and `env: live` respectively. Paper can report durable balances, positions and order reservations after its worker stops. Valuation fields are `null` when fresh paper evidence is unavailable. Monetary values and quantities are decimal strings.

In a Demo, Testnet or live Profile, open the Bybit sidebar panel and select **Refresh account** in **Account and trading**. The read-only book shows signed Unified account equity in USD, USDT balance and P&L, current positions, working orders, available take-profit and stop-loss prices, and up to 25 reconciled fills for managed orders in the last 24 hours. The Profile determines the owner. The card expires with the reconciliation snapshot and displays missing amounts as dashes. [Account book design](sdd/features/DESIGN_DSH_EXCHANGE_BOOK.md)

`quant_start_paper_trading`, `quant_stop_trading` and `quant_emergency_stop` accept `environment: internal_paper`. Each uses a one-time DSH approval and the local paper control capability. Paper emergency stop protects the session, attempts cancellation of tracked working orders, and shuts down the native worker. Query `quant_get_paper_status` if the control response is uncertain.

On a Testnet Profile with a separate control socket, `quant_stop_trading` freezes new entries and `quant_emergency_stop` also requests cancellation of tracked orders. Each requires separate DSH approval. The receipt records the durable entry-fence revision. Inspect `quant_get_testnet_observation` for pending reconciliation and query the position ledger for remaining exposure. The local operator controls resume. [Testnet owner runbook](docs/runbooks/testnet-reconciliation-owner.md)

In a Demo Profile, the account card remains visible when observation is not configured. Recent fills and paged order/fill history are read-only; unavailable evidence is distinct from a confirmed empty result. Configure `demoEntryControlSocket` separately from `demoObservationSocket` to prepare a Demo freeze/stop request. The current owner must confirm control is enabled and DSH must approve that specific tool call once. An absent cancellation scope leaves orders pending or unknown; it never means all orders were cancelled. Query `quant_get_demo_observation` after an uncertain result. [Demo control scope](docs/runbooks/demo-reconciliation-owner.md)

### Trading observation API

The Paper, Demo, Testnet and Mainnet owners expose authenticated loopback reads for `/api/v1/bybit/status`, `/api/v1/account`, `/api/v1/positions` and `/api/v1/orders`. Paper, Testnet and Mainnet also expose `/api/v1/risk`. Snapshot responses identify the owner session, source and observation time. The owner applies its normal freshness and protection rules.

The workspace package `@bybit-quant/quant-api-client` provides `createTradingReadClient`. Pass the owner's observation capability. Call `events({ after: '0' })` for the first page of committed events or `subscribe()` for status and trade events starting from the current tail. Save the last processed cursor and pass it as `after` when reconnecting. Direct HTTP callers can use `Accept: text/event-stream` and `Last-Event-ID`. An obsolete cursor returns HTTP 409. [Observation API design](sdd/features/DESIGN_TRADING_OBSERVATION_API.md)

The independent market service exposes `/api/v1/instruments` for live public Testnet spot and USDT perpetual discovery. With the market observation capability, call `client.instruments({ category: 'spot' })` and pass the returned `next_cursor` as `cursor` to continue. The same service exposes the strategy catalog at `/api/v1/strategies`. [Observation API design](sdd/features/DESIGN_TRADING_OBSERVATION_API.md)

When a research artifact store is configured, `client.strategies.recordBacktest(request)` returns a persistent comparison ID. Pass it to `client.strategies.backtest(id)` to retrieve the report after a restart. The performance endpoint `/api/v1/performance` returns measured results for a configured dataset and strategy version.

The DSH Web Profile serves `/api/v1/bybit/connect` for managed OAuth, `/api/v1/agents/status` for actual scheduler and research activity, and `/api/v1/decisions` for the simulated journal and sealed research decisions. The generated `createDshApiClient` uses the authenticated Harness Web session. A separate Testnet owner serves `/api/v1/strategies/select`, `/api/v1/strategies/activate` and `/api/v1/strategies/activations`. An operator can pin a reviewed strategy version within the current grant and restore automatic selection with `strategy: null`. [Testnet control runbook](docs/runbooks/testnet-reconciliation-owner.md)

## DSH Skills

Profiles with the DSH Skills service list these bundled guides. The official `skill` tool loads the full guide by name. Existing tool permissions and operator grants govern any action described by a guide.

| Skill                            | Use                                                                |
| -------------------------------- | ------------------------------------------------------------------ |
| `bybit-quant-operations`         | Diagnose the Bundle, environment, account reads and service status |
| `quantitative-market-analysis`   | Review instruments, liquidity, indicators and sentiment            |
| `quantitative-strategy-research` | Form and test a hypothesis with scoped research evidence           |
| `quantitative-backtesting`       | Compare backtests with explicit costs and chronological validation |
| `portfolio-risk-management`      | Check reconciled exposure, order reservations and protected state  |
| `algorithm-repository-audit`     | Inspect pinned upstream code, tests, licensing and compatibility   |

The temporary SDK Profile smoke verifies catalog discovery, official tool loading, upgrade replacement, rollback and removal. [Skill verification](sdd/reports/BUILD_REPORT_DSH_PRODUCT_SKILLS.md)

## Trading safety

The Bundle defaults to `env: testnet` and a 24 USDT preview-validation ceiling. Mainnet reads use isolated credentials. Mainnet execution starts protected and requires a separately launched Nautilus owner, an operator policy and explicit one-time activation. The first real order also requires the user to take over locally and complete its handoff. After that handoff, the live scheduler may submit at most one proposal per cycle within the expiring grant, reviewed strategy roster, symbol scope, order and exposure ceilings, loss and drawdown limits, and emergency-stop path. The owner rechecks account identity, reconciliation, instrument precision, available margin and risk for every request. Testnet authorization applies only to Testnet.

The panel provides REST views and demand-driven engine checks through the authenticated DSH bridge. Its native-paper card shows status. The background scheduler supports simulated decisions, an explicitly armed Testnet strategy cycle and an explicitly configured live proposal cycle. Testnet requests require a current recorded evaluation and operator approval. Mainnet proposals require the reviewed owner roster and expiring live grant. The Testnet grant can authorize increases and reduce-only rebalancing, or a reversal after the close fills and the owner confirms a flat position. A Mainnet proposal may reduce same-direction exposure or flatten through a capped reduce-only IOC, but may not reverse an open position. Python services bind to loopback addresses. [Strategy approval](docs/runbooks/strategy-research-approval.md) · [Testnet execution setup](docs/runbooks/testnet-reconciliation-owner.md#optional-background-testnet-entries) · [Mainnet loop design](sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Browser acceptance record](sdd/reports/BUILD_REPORT_DSH_TESTNET_STATUS_BRIDGE.md#installed-web-profile)

An enabled scheduler uses a local Profile lease and saves its cadence. After a restart, an interrupted dispatch pauses new decisions until the Host can verify the original request. [Scheduler recovery](docs/runbooks/engine-service.md#dsh-background-scheduler-recovery)

### Mainnet operator preflight

`quant-engine-mainnet-preflight` uses the global Bybit REST endpoint for an explicitly bound Mainnet USDT-perpetual scope. It verifies subaccount identity, trade-only permissions, UTA 2.0 cross margin, available USDT margin, instrument rules, and complete position and open-order pagination. Preflight is always read-only and reports `order_submission_allowed: false`; only the separately launched, activated owner can accept bounded strategy requests.

Use the protected file written by Mainnet OAuth account selection with `pnpm mainnet:owner preflight`. Supply the independently verified `--expected-uid`, a `--profile-ref` and the reviewed `--symbol`. The launcher sends the credentials through an inherited FIFO. The command returns JSON and exits nonzero if the evidence is denied or unavailable. [Mainnet owner OAuth setup](docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

`quant-engine-mainnet-owner` uses the same isolated credential binding to reconcile continuously. It retains generations and revisions in the migrated database and starts protected. A trusted launcher can supply an expiring operator policy and separate local control and order sockets. [Mainnet owner setup](docs/runbooks/mainnet-reconciliation-owner.md)

DSH's `quant_enable_live_trading` shows the account scope, symbols and ceilings and requests one-time approval for an expiring grant. `quant_stop_trading` revokes entry. `quant_emergency_stop` also authorizes cancellation of tracked working orders. `quant_reduce_mainnet_position` remains a separately approved manual exit: it previews the signed one-way position and requests approval for one reduce-only IOC limit exit or a GTC stop-loss or take-profit limit. The autonomous loop uses its separate proposal capability; before the first real order, the user must take over locally and complete the handoff. Later same-direction reductions or flattening are allowed only within the active grant and as reduce-only IOC orders capped by target delta, fresh signed position, grant notional, visible depth and instrument quantity rules. Opposite-side targets are refused until a later cycle observes a flat position. Use `quant_get_mainnet_observation` or **Check Mainnet** under **System and runtime status** in a live Profile to inspect entry protection, reconciliation, cancellation progress and the latest reduction. Strategy proposals pass through the separate socket and Nautilus. Alembic revisions 0017–0020 retain manual approvals and order linkage; revisions 0032 and 0033 record each strategy request and its plan, intake and dispatch reconciliation revisions. Revision 0034 records unused request IDs closed during Host recovery. The live owner and loop have isolated implementation coverage; actual first-order takeover and venue acceptance remain to be completed. [Mainnet exit and cancellation](docs/runbooks/mainnet-reconciliation-owner.md#reduce-close-or-place-a-conditional-exit) · [Autonomous loop design](sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md)

Keep the scheduler disabled while checking the signed wallet, positions, orders and fills in protected mode. The local operator then submits the first native order and matches the venue receipt and fill to the owner ledger before enabling unattended operation. [First Mainnet order](docs/runbooks/mainnet-reconciliation-owner.md#verify-the-first-mainnet-order-locally)

## Bybit OAuth

Open the plugin's **Settings** and select **Connect with Bybit OAuth**. Authorize in the browser, then return to DSH and choose the existing AI sub-account by UID. For a missed callback, use **Exchange code** with the code from the current attempt within five minutes. Use **I already have an access token** only for a previously exchanged token. Keep both out of chat. DSH discards the token after retrieving the selected account's signing credential. [Bybit AI-agent connection guide](https://www.bybit.com/en/learn/ai-subaccount/agent-connect)

For Mainnet OAuth, sign in to the Bybit main account that owns the AI subaccount. After selecting the subaccount in DSH, run `pnpm mainnet:owner link-dsh` locally and enter its one-time link code under **Link the independent Mainnet engine**. The launcher writes a new encrypted file for signed preflight. Extra permissions in the signed response, including wallet transfers, keep the owner blocked. [Mainnet owner OAuth setup](docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

An OAuth grant that includes transfer permissions can serve account queries. For a Testnet validation run, the trusted launcher can explicitly accept the reviewed grant for the selected sub-account. The engine checks the signed scope and separate order approval. [Testnet OAuth validation](docs/runbooks/testnet-reconciliation-owner.md#accept-fixed-testnet-oauth-permissions-for-a-validation-run)

Use **Link an independent Testnet engine (optional)** to let the engine reuse the same grant after DSH exits. Confirm the launcher's one-time code to bind the selected Bybit UID. The launcher stores the binding under a local label for preflight and restarts. Order submission requires signed preflight and separate trading approval. [Link the native Testnet process](docs/runbooks/testnet-reconciliation-owner.md#link-a-dsh-managed-bybit-account)

After local linking, run the signed GET-only preflight using that encrypted source. Keep the scheduler off during protected startup and verify the signed account book. [Mainnet signed preflight](docs/runbooks/mainnet-reconciliation-owner.md#run-the-signed-preflight)

For a terminal-only setup, use the bundled OAuth commands. Testnet is the default and `--env=live` selects Mainnet. Both entry points use PKCE, the `ai-account` scope and a loopback callback on `127.0.0.1`. Run the commands from the repository root and keep `start` running while you finish browser authorization.

```sh
pnpm --filter @bybit-quant/dsh-plugin oauth -- start
pnpm --filter @bybit-quant/dsh-plugin oauth -- exchange
pnpm --filter @bybit-quant/dsh-plugin oauth -- accounts
pnpm --filter @bybit-quant/dsh-plugin oauth -- select <sub_member_id>
```

For signed Testnet preflight and native owner startup, use the protected
credential file from OAuth account selection with the selected sub-account ID.
[Testnet OAuth connection](docs/runbooks/testnet-reconciliation-owner.md#local-operator-launcher)

Environment credentials remain available. Testnet uses `BYBIT_API_KEY` and
`BYBIT_API_SECRET`. Mainnet uses `BYBIT_MAINNET_API_KEY` and
`BYBIT_MAINNET_API_SECRET`. Configure both variables for the chosen environment.

The operator explicitly selects an existing account. Account creation is a separate `create` command. The OAuth CLI stores tokens and the selected signing pair in protected local files. Mainnet records go under `$DSH_HOME/bybit-quant/live/`, with `~/.dsh` as the default `DSH_HOME`. Testnet records go in the parent directory.

## Workspace layout

```text
apps/dsh-plugin/       DSH Host, browser client, tools, scripts, tests
python/packages/quant-data/  Alembic data package and local durable command ledger
python/packages/quant-risk/  Pure deterministic risk veto foundation
packages/ts/quant-contracts/ Shared market DTOs
packages/ts/quant-api-client/ Generated engine SDK + runtime validation
python/packages/quant-execution/ Offline native Nautilus foundation
python/apps/quant-engine/   Independent read-only Testnet service
sdd/                   Brainstorm, Define, Design, and evidence reports
```

`dist/` contains the generated plugin entries. The workspace uses strict TypeScript and limits handwritten source files to 500 lines each. Nx discovers the plugin, two TypeScript packages and six Python projects. Python dependencies are managed by uv.

## Development and verification

```sh
pnpm install --frozen-lockfile
uv sync --project python --locked --all-groups
pnpm dev
pnpm graph
```

`pnpm dev` rebuilds the DSH Host and Client when plugin or workspace dependency sources change. Stop the watcher with Ctrl+C. Start the independent market engine with the command below.

```sh
pnpm format:check
pnpm test
pnpm check
pnpm nx affected -t build
pnpm run sbom
```

`pnpm test` builds the Bundle and runs the TypeScript, SDK, internal-paper process and Python suites with local fixtures. `pnpm check` also runs static and OpenAPI checks, dependency audits and the Gitleaks scan. Install Gitleaks on your PATH for the tooling tests and security checks. Use `pnpm exec nx run @bybit-quant/dsh-plugin:test:network` for the separate public Testnet smoke, and `pnpm --dir apps/dsh-plugin run bundle:lifecycle` to exercise the official Plugin Manager in a disposable Profile.

To activate the repository’s Lefthook checks in your clone, run `git config --local core.hooksPath .githooks`.

## Independent Testnet engine

The market engine, internal paper process, Demo, Testnet and Mainnet account owners, and DSH Host can export OpenTelemetry metrics to an explicitly configured local OTLP receiver. Execution processes include per-session order rejection and risk totals. The Bybit account owners also count venue read limits and local cooldowns. The Testnet owner reports strategy scheduling readiness and the active request phase. The DSH Host reports background Agent and research team state. [Collector setup and metric definitions](docs/runbooks/engine-service.md#opentelemetry-metrics)

Run from the repository root with an explicit symbol set:

```sh
uv sync --project python --locked
ENGINE_DB="$(mktemp -d)/market.sqlite"
sqlite3 "$ENGINE_DB" 'PRAGMA user_version=0;'
pnpm db:upgrade "$ENGINE_DB"
bq_ipc_root=/tmp
if [ "$(uname -s)" = Darwin ]; then bq_ipc_root=/private/tmp; fi
ENGINE_SOCKET="$(mktemp -d "$bq_ipc_root/bqm.XXXXXX")/engine.sock"
uv run --project python --locked quant-engine --database "$ENGINE_DB" \
  --capability-socket "$ENGINE_SOCKET" --symbols BTCUSDT ETHUSDT
```

Set `engineCapabilitySocket` to that path in the DSH plugin configuration.
The authenticated loopback service exposes market readiness, current ticker data,
and persisted public market provenance at `127.0.0.1:8765`. It uses public
data and stores the latest observation per symbol in SQLite. Readiness requires
a fresh ticker and two-sided order book for every configured symbol. Partial price
updates retain null fields. The DSH dashboard reads health when **Check
engine** is selected. After an abrupt stop, a service manager can restart the engine on the same socket path and DSH obtains a fresh capability. [Engine runbook](docs/runbooks/engine-service.md)

Closed historical inputs can be stored in Parquet, queried offline with DuckDB,
and replayed with their original evidence digests. [Historical archive workflow](docs/runbooks/strategy-research-approval.md#archive-and-query-historical-research-inputs)

The local Compose stack starts PostgreSQL, an OpenTelemetry Collector and Prometheus for the host engine. It retains operational metrics and evaluates local alerts. [Local infrastructure setup](docs/runbooks/local-compose.md)

## Historical parameter sensitivity

The research CLI can freeze a cohort against the observed public Testnet
catalogue and compare its declared strategies in Nautilus once the full
window closes. It requires aligned data for every originally selected
instrument. [Compare a frozen cohort](docs/runbooks/strategy-research-approval.md#compare-a-frozen-instrument-cohort)

The research CLI tests declared strategy parameter grids against common
costs and archived market data. It selects from prior calibration windows
and measures the selected variant and default baseline on a final holdout.
The optional VectorBT screen ranks the calibration candidates in one batch
and sends the shortlist and default to Nautilus for validation. [Run a parameter study](docs/runbooks/strategy-research-approval.md#compare-parameter-sensitivity)

A separate offline model study trains the five-factor ridge baseline,
purges overlapping labels, and verifies holdout forecasts and native
matching under the same execution assumptions.
[Run the model study](docs/runbooks/strategy-research-approval.md#validate-a-trained-factor-model)

The optional Qlib study runs the released Alpha158 factor formulas and
ridge model on the same sealed Bybit history, then measures the selected
fit on an independent Nautilus holdout.
[Run the Qlib study](docs/runbooks/strategy-research-approval.md#run-the-qlib-factor-and-model-study)

The offline Double Q-learning study trains a bounded exposure policy from archived perpetual futures data. It compares frozen out-of-sample and rolling policies with flat and constant-exposure baselines in Nautilus. [Run the reinforcement learning study](docs/runbooks/strategy-research-approval.md#evaluate-a-reinforcement-learning-policy)

The margin replay compares one-times and selected leverage on the same sealed archive. It uses hourly Testnet marks and an archived risk-tier schedule. It records the maintenance trigger, native reduce-only fills and any residual position. [Replay a leveraged margin scenario](docs/runbooks/strategy-research-approval.md#replay-a-leveraged-margin-scenario)

The research CLI also assembles combinatorially purged development
paths and compares their native replay results. It keeps the final
holdout separate. [Run the combinatorial study](docs/runbooks/strategy-research-approval.md#compare-combinatorial-development-paths)

The research registry retains immutable trained-model versions and the
exact reports for independently reproduced validation runs. Compatible
combinatorial evidence can be attached to the same version by digest.
[Record and retrieve model evidence](docs/runbooks/strategy-research-approval.md#retain-a-trained-model-version)

The same fitted version can be reviewed on a later, equal-length window.
Degraded results retain a study proposal and the original model reference.
[Review a frozen model](docs/runbooks/strategy-research-approval.md#review-a-frozen-model-on-later-data)

The scheduled review worker archives closed public Testnet data and resumes from
its latest committed window. An opt-in policy measures one candidate per degradation
episode and compares it with the frozen model on a later independent holdout.
[Schedule public Testnet reviews](docs/runbooks/strategy-research-approval.md#schedule-public-testnet-model-reviews)

The supervised worker reports its current phase, process resources and due
windows. A replacement resumes from the same committed review database.
[Run and inspect the scheduled service](docs/runbooks/strategy-research-approval.md#supervise-the-scheduled-worker)

DSH can use a pinned scheduled report in research and optionally start the
research team once for each fresh evidence receipt, with a flat proposal
and a traceable window in the dashboard.
[Connect scheduled evidence to DSH](docs/runbooks/strategy-research-approval.md#bring-scheduled-evidence-into-dsh-research)

Enable signed Testnet feedback to include realized strategy outcomes beside the
forecast review. The worker compares adjacent windows for the same strategy
version, evaluation and opening regime and retains coverage and source observations.
[Include Testnet strategy feedback](docs/runbooks/strategy-research-approval.md#include-signed-testnet-strategy-feedback)

A protected Testnet launch grant can use qualifying declines to cap a strategy's
planned increase or select a specifically approved earlier parameter revision
within the same cap. Strategy Center shows the adjustment with the recorded plan.
[Configure bounded Testnet adjustments](docs/runbooks/testnet-reconciliation-owner.md#bounded-testnet-strategy-adjustments)

The prospective paper runner can submit a frozen model's targets through
the native Sandbox and retain its public inputs, paper ledger, and later
forecast outcomes. [Run a frozen model on paper](docs/runbooks/strategy-research-approval.md#run-a-frozen-model-on-the-prospective-paper-book)

## Offline native execution and verification limits

Engine 0.5.5 for Bundle 1.8.5 requires quant-execution 0.1.1 or later. Older 0.1.0 wheels may lack the proxy module imported at startup. Install all six wheels from one download into a new environment and retain the old environment for rollback. [Run the Mainnet launcher from the download](docs/runbooks/mainnet-reconciliation-owner.md#run-from-the-verified-download) without pnpm or a source checkout.

`uv run --project python --locked pytest python/packages/quant-execution/tests -q` runs NautilusTrader 1.231.0 `BacktestEngine` fixtures, including market fills, resting cancellation and partial fill then cancellation. The offline simulation API uses the explicit `backtest` environment. The continuous native paper service and the operator-authorized Testnet worker each have separate entry points.

For a native installation on Apple Silicon with CPython 3.12, the published NautilusTrader 1.231.0 wheel targets macOS 26 or later. A macOS 15 runner attempted to compile the source distribution and failed on a missing Cargo workspace member. [Published wheel metadata](https://pypi.org/pypi/nautilus-trader/1.231.0/json) · [Observed macOS 15 installation](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/47008041899/job/143918325378)

Use the locked `uv` workspace for native tests. NautilusTrader 1.231.0 pins fsspec 2026.2.0, which has a published vulnerability. The workspace resolves the patched 2026.6.0 dependency. Plain pip rejects the two version requirements. [Upstream metadata](https://pypi.org/pypi/nautilus_trader/1.231.0/json) · [Security advisory](https://osv.dev/vulnerability/PYSEC-2026-4217)

After verifying `SHA256SUMS`, install the base engine from the extracted CI artifact directory. It includes all six workspace wheels and exact public third-party requirements exported from the locked workspace, including the fsspec security override. No repository checkout is needed:

```sh
uv venv --python 3.12 .venv/bybit-native
uv pip install --python .venv/bybit-native/bin/python --no-deps --require-hashes -r native-runtime-requirements.txt
uv pip install --python .venv/bybit-native/bin/python --no-deps ./bybit_quant_*.whl
.venv/bybit-native/bin/python -I -m quant_engine.bybit_mainnet_launcher preflight --help
```

Check the installed commands with `.venv/bybit-native/bin/quant-engine-research --help`; installation does not start an engine or grant exchange access. Optional PostgreSQL, VectorBT and Qlib research extensions still use the matching source checkout and locked uv workspace described above. The downloaded requirements cover the base runtime.

Replaying an existing frozen selector study requires the recorded Python version, operating system, architecture and behavior dependencies. The base requirements include the pinned `six==1.17.0` used by the published v4 study. For another runtime, freeze a separate study and retain the original evidence.

The current acceptance audit records the local workspace checks, official Profile tests and hosted baseline separately. [Current acceptance audit](sdd/reviews/FINAL_ACCEPTANCE_AUDIT.md) · [Draft PR #1](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

## Risk and durable command foundations

The `quant-risk` package evaluates engine-owned snapshots, pending reservations and explicit policy using conservative Decimal gross-exposure arithmetic. `quant-data` stores idempotent commands, lifecycle transitions, single dispatch claims and append-only audit events in SQLite or PostgreSQL.

The independent native owners combine exclusive account ownership, atomic risk reservations and durable submission evidence. They reconcile uncertain outcomes using the original client order ID. Venue-authenticated execution acceptance is tracked in the current audit. [Risk design](sdd/features/DESIGN_QUANT_RISK.md) · [Command ledger design](sdd/features/DESIGN_COMMAND_LEDGER.md)

## Continuous native internal paper

The separate paper application runs Nautilus `TradingNode` in a spawned process. Engine-owned admission serializes risk evaluation, durable commands and reservations before native dispatch. The bundled fixture uses finite order-book depth and limit orders. A private Unix broker provisions the in-memory capability to the DSH Host for a fixed session and origin. A trusted launcher may also provision it through an inherited file descriptor. [Paper OpenAPI](contracts/openapi/quant-paper.v1.json)

The built Host process check exercises the private broker, SDK and native owner. It covers risk veto, native fills, recovery by original order identity, and owner operation after Host shutdown. The dashboard observes the paper account. Synthetic order tools require an explicit opt-in. [Paper process evidence](sdd/reports/DSH_PAPER_PROCESS_E2E_2026-11-17.md) · [Paper service runbook](docs/runbooks/paper-service.md)

The paper status card includes the latest measured local order observation delay after a native worker event. [Paper service runbook](docs/runbooks/paper-service.md)

The independent `quant-engine-testnet` worker receives credentials through a private inherited pipe. Its three action options each consume one scoped, expiring authorization from a second private pipe. The separate `quant-engine-testnet-control` command records a durable entry freeze or stop and resumes entries only from the current control revision. The native worker reconciles and cancels pre-stop managed orders. [Testnet reconciliation runbook](docs/runbooks/testnet-reconciliation-owner.md)

The optional Testnet observation bridge lets DSH read the native worker and recover an order receipt by its original request ID. The dashboard shows entry control, reconciliation, and the latest measured native order acceptance latency. A configured Testnet research scheduler checks the same entry revision before opening a cycle and writing a simulated decision. [Bridge configuration](docs/runbooks/testnet-reconciliation-owner.md#dsh-observation)

The `quant-engine-demo` worker verifies a Demo UID, tracks reconciliation generations and serves the read-only DSH account book. Separate launcher approvals authorize one native IOC limit order or one cancellation of a managed open order. The sandbox verifies risk denial, recovery and replay protection. A matching DSH Profile can read the durable order state with `quant_get_demo_order` or `quant_get_demo_cancellation`. An installed Web Profile rendered a fixture Demo account book. Venue-authenticated Demo acceptance remains pending. [Demo owner runbook](docs/runbooks/demo-reconciliation-owner.md)

## License scope

The repository root license is MIT. `quant-execution` is a mixed-license package with metadata `MIT AND LGPL-3.0-only`: [paper_sandbox.py](python/packages/quant-execution/src/quant_execution/paper_sandbox.py) adapts pinned NautilusTrader 1.231.0 source and retains LGPL-3.0-only; other original execution code is MIT. Its [NOTICE](python/packages/quant-execution/NOTICE.md) and `LICENSES/` ship with source and wheel distributions, including LGPLv3 and its incorporated GPLv3 base terms; accompanying GPL text does not change original MIT file licenses. The root MIT license does not relicense that adapted file or third-party dependencies as MIT.

## State and credentials

Legacy paper state and journals default to `$DSH_HOME/bybit-quant/state.json`. Native paper uses an explicitly selected migrated database and service-owned session. Exchange API credentials come from the DSH credential store, the documented environment variables, or a local permission-restricted file. They must never be committed, logged, or placed in the Bundle patch. The native-paper capability uses private in-memory provisioning. Use an explicit environment and backup plan for Alembic operations on durable data.

For offline SQLite recovery, use the backup path and SHA-256 from the
`pnpm db:upgrade` receipt. Run
`pnpm db:restore <backup> <new-database> --sha256 <receipt-sha256>` to create a
verified copy at a new path. Review the recovered revision and records before
service cutover. [SQLite migration and recovery procedure](sdd/reports/ADR_MIGRATION_BACKUP.md#recovery-procedure)

For PostgreSQL, restore and verify the backup on a separate candidate. The migration command checks the libpq target's database, schema and starting Alembic revision, then upgrades in one transaction. [PostgreSQL backup, restore and upgrade](sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

The public market, synthetic paper, Testnet, Demo and Mainnet services support migrated PostgreSQL databases through `--postgres-service`. Testnet protective control shares a database lock with the owner. The Demo and Mainnet owners check their exclusive database leases before native actions. The Nautilus Sandbox verifies that a worker losing its lease before dispatch cannot send the order and that its successor can look up the original client order ID. Mainnet starts protected and uses separate approvals for entry, position reduction and emergency cancellation. [Market storage](docs/runbooks/engine-service.md#postgresql-market-storage) · [Paper storage](docs/runbooks/paper-service.md#postgresql-storage-and-protected-restart) · [Testnet storage](docs/runbooks/testnet-reconciliation-owner.md#postgresql-storage) · [Demo storage](docs/runbooks/demo-reconciliation-owner.md#postgresql-storage) · [Mainnet storage](docs/runbooks/mainnet-reconciliation-owner.md#postgresql-storage)

## Limitations

The independent public market service reconnects and restarts workers in process. The native Testnet worker also restarts a failed Nautilus node after protected teardown, advances its durable reconciliation generation and exposes the original order receipts. Recovered nodes require a fresh launcher grant for strategy execution. The sandbox verifies strategy entries, reduce-only rebalancing, two-leg reversals and protected native recovery. The leveraged historical replay models a single USDT position at hourly mark observations. Persistent research deployment, and venue-authenticated execution and recovery remain open. [Research and paper workflow](docs/runbooks/strategy-research-approval.md) · [Current acceptance audit](sdd/reviews/FINAL_ACCEPTANCE_AUDIT.md)
