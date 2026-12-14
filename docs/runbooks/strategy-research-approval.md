# Strategy evidence and Testnet approval

Use the research CLI to retain results and approve a built-in strategy for an
explicit Testnet session. This CLI uses local SQLite and does not require
exchange credentials. The Testnet owner's trading grant still controls
whether the approved strategy can place any orders.

## Replay historical data

Export the input schema and run an installed strategy against a local snapshot.
Use the same input file to compare several strategies under one set of costs.

```sh
uv run --project python --locked quant-engine-research replay-schema
uv run --project python --locked quant-engine-research replay \
  --input "$REPLAY_INPUT" --strategy-id sma_cross > "$REPLAY_RESULT"
```

Supply oldest-first, contiguous UTC one-hour candles and a complete grid of
settled funding rates. The input uses decimal strings and includes explicit
contract increments, quantity limits, funding interval, initial cash, cost
assumptions and partition lengths. Use an aligned start time. The required
number of closed candles is `128 + delay_hours + historical_bars + holdout_bars

- fold_bars * folds + 1`. The extra candle supplies the final marking open.
  Archive the input with the result. The command emits window metrics, actual
  Nautilus order and fill evidence for the continuous replay, and hashes for the
  data, assumptions, per-window traces and installed strategy. It also returns
  the exact funding, sizing and cost inputs used.

The strategy reads only bars closed by its signal time. The configured delay
then moves execution to a later hourly open. The engine uses synthetic
opening depth based on prior reported volume and a cap. The spread, slippage
and impact are fixed input charges. Funding uses reported rates and the
modeled opening price applied to the carried signed position. An unavailable
strategy result or empty book produces no new order at that step. The trace
retains the position at the final mark with no assumed closing fill. These
hourly inputs support reproducible research under the stated assumptions.
Queue priority, historical bid/ask depth, intrahour execution, leverage and
liquidation validation require different evidence. [Bybit Kline](https://bybit-exchange.github.io/docs/v5/market/kline) · [Funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [Nautilus market data](https://nautilustrader.io/docs/latest/concepts/backtesting/data-and-venues/)

Use `--strategy-id dca` or `--strategy-id ensemble` with the same input, or select both versions in Strategy Center. The default DCA schedule plans six equal quote-currency budgets at 12-hour intervals from each window's first executable open. The budgets share the window's exposure allowance and include taker fees. Unspent allocations stay in cash, including when depth or lot limits prevent a fill. The report retains the schedule and marks any remaining position at the final open. DCA is available for offline replay. Ensemble uses weighted agreement among trend strength, multi-timeframe momentum and statistical mean reversion, evaluated on causally available closed bars. [Strategy design](../../sdd/features/DESIGN_DCA_AND_ENSEMBLE.md)

Each window reports net return, Sharpe, Sortino, Calmar, drawdown, turnover,
gross exposure, order and fill counts, commissions, funding and execution
shortfall. Each closed-position episode covers entry through flat or reversal.
Its P&L includes commissions and settled funding. Profit factor divides the
sum of winning P&L by the magnitude of losing P&L. Win rate counts winners
over all closed episodes. Expectancy is mean episode P&L in USDT. Open
episode P&L is marked separately. An undefined metric is `null`.

The one-hour empirical VaR and expected shortfall describe the worst 5% of
observed returns. Read them alongside the hourly return and tail sample
counts. Calmar uses geometric annualization and a zero risk-free rate.
Execution shortfall measures actual replay fill prices against the modeled
pre-cost mark. Modeled slippage attributes only the declared slippage
component on executed reference notional. [BIS market risk definitions](https://www.bis.org/committees/bcbs/basel-framework/standard/mar/10/inforce/2022-01-01/published/2019-12-15)

For signal-based strategies, add `--isolation-receipt <file>`, `--hypothesis <text>`, `--confidence <fraction>`
and one or more `--regime` options to generate an `evaluation` draft from the
measured replay. The isolation receipt must describe an earlier completed
isolated experiment for the candidate. The confidence and eligible regimes
are reviewer inputs. Review the held-out evidence for each proposed regime,
including `low_volatility` or `breakout` when applicable. Save the `evaluation`
object as a report for `record`.
Run the prospective paper stage and obtain a separate approval before using
the strategy for Testnet execution.

## Compare the deployed selector offline

Use `selector-study-schema` to declare the complete candidate list, each candidate's
family, confidence and allowed regimes, every symbol, every original holdout start,
qualification length and refresh interval, evaluation scope, cooldown and hysteresis.
Seal the declaration with all local historical archives before replaying results.

```sh
uv run --project python --locked quant-engine-research selector-study-schema > "$SELECTOR_SCHEMA"
uv run --project python --locked quant-engine-research selector-study-freeze \
  --spec "$SELECTOR_SPEC" --output "$SELECTOR_STUDY" \
  --input "$BTC_ARCHIVE" --input "$ETH_ARCHIVE"
uv run --project python --locked quant-engine-research selector-study-replay \
  --study "$SELECTOR_STUDY" \
  --input "$BTC_ARCHIVE" --input "$ETH_ARCHIVE" > "$SELECTOR_REPORT"
```

Each symbol must appear at every declared holdout start. Repeat `--input` for every
cell, including losing or empty windows. All cells must have identical capital,
costs, delay and splits; symbols on a date must have identical timestamps. The
seal pins complete inputs, strategy defaults, the research/regime/registry/parsing
source chain, recursive strategy and execution package sources, and actual
Python/native/numeric/parser dependency versions. Changed data, code, missing cells and substituted
symbols require a new seal. Existing seals are never overwritten. A declaration
made after collecting the data is a retrospective study, even when frozen before
replay. It does not establish prospective validation.
Each source digest carries an explicit `sha256:<hex>` label; its hex suffix is the
ordinary file-byte SHA-256, and runtime entries remain version strings.

The study invokes the deployed `select_strategy` every hour with its previous
selection state. Its snapshot ends before the configured signal cutoff. Rolling
qualification uses only native after-cost outcomes whose terminal marking open is
already known at that cutoff; no outcome from the future execution horizon can
qualify a candidate. The shared `EconomicWindow.rejection_reasons()` requires ready
signals, fills, positive defined net Sharpe and return above same-budget native cash
and passive-long controls. At least 30 past observations are required. Qualification
is refreshed only at the sealed interval. Built-in defaults are fixed; no fitting or
parameter selection is performed. `holdout` evaluates the original holdout alone;
`holdout_and_walk_forward` continues chronologically through the remaining folds.
Later qualification may use outcomes observed earlier in that evaluation, never
outcomes after its decision time.

Ranking uses the already after-cost OOS Sharpe in Sharpe units. Confidence remains
independently bounded evidence metadata; the trading owner's confidence policy
still applies. The declared one-way cost is retained for audit and is not subtracted
a second time. Zero, negative and unavailable scores cannot become positive through
confidence or a fee adjustment. DCA remains in a declared complete comparison but
is unavailable to the hourly selector because it requires its offline schedule.

Selected exposures execute after the original delay in the same native depth,
quantity, fee, spread, slippage, impact and funding model as all fixed candidates
and controls. The report retains every decision, abstention, switch, qualification
and native selector fill/mark trace. Abstention sends a zero target; minimum sizes
or insufficient depth can leave residual inventory, which the actual exposure
metrics retain. Each date sums equally funded symbol sleeves without cross-symbol
rebalancing. Symbol P&L and drawdown contributions reconcile to the marked net
portfolio, including switch costs. Correlations and actual capital/exposure weights
describe those sleeves. Family baskets are separately funded fixed-candidate
comparisons, with the summed capital of their component accounts rather than a
reallocation of the selector's capital budget. Netting and partial fills do not identify selector family lot P&L;
ensemble voting weights likewise do not establish capital or risk diversification.
Date blocks reset capital and are summarized equally, with leave-one-date-out means;
the shared dates and overlapping qualification windows are not independent trials.

The output is `research_only`. Its process-local registry is an offline selector
contract fixture. It writes no approval, paper receipt, account state or execution
grant and sends no venue orders. Full promotion separately requires the held-out,
later-fold and paper evidence described below. Historical candle archives also
cannot reproduce live top-of-book quality filters or historical queue priority.
The [frozen public selector example](../../sdd/reports/BUILD_REPORT_CAUSAL_SELECTOR_STUDY_2026-12-03.md)
retains all 19 defaults across eight symbol/date cells under base and stressed costs.

## Replay a statistical arbitrage pair

Create a sealed paired archive using public linear Testnet history, then
replay it with its original roles, costs and settings.

```sh
uv run --project python --locked quant-engine-research pair-capture-schema
uv run --project python --locked quant-engine-research pair-capture \
  --spec "$PAIR_CAPTURE_SETTINGS" --output "$PAIR_ARCHIVE"
uv run --project python --locked quant-engine-research pair-replay \
  --input "$PAIR_ARCHIVE" > "$PAIR_REPORT"
```

Set `dataset_version`, `dependent_symbol` and `hedge_symbol` in the capture
settings. Use the historical cost model fields from the `replay-schema`
for each of `dependent_costs` and `hedge_costs`. Both legs share their
initial cash, exposure fraction and delay. Set `splits` using the same
historical partition fields and `parameters` as an object. An empty
parameters object selects a 128-hour calibration, 0.05 test level,
2.0 entry, 0.5 convergence exit, 4.0 stop and 48-bar holding limit.
Set `end_ms` to pin the final exclusive UTC hour, or omit it to use
the latest closed hour. Each leg retains its own contract rules and funding
observations. [Bybit closed candles](https://bybit-exchange.github.io/docs/v5/market/kline) · [Bybit funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate)

To supply two existing hourly inputs, use `pair-replay-schema` and put
their complete JSON objects in the `dependent` and `hedge` fields.
The paired archive requires exact matching candle openings. Use distinct
contracts and keep their role order fixed for reproducibility.

The report shows the calibration range and the outcome of the unit-root
screen and Engle–Granger test. Unqualified windows remain flat. The study
sizes each qualified spread against a shared capital allocation and uses
each leg's simulated liquidity. One-sided and material asymmetric fills
enter recovery, which submits reduce-only orders against the actual
quantities at subsequent quotes. The terminal mark includes any residual
inventory. Keep the report and paired archive together so their full
trace can be reproduced. [Statsmodels Engle–Granger test](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)

Add `--pair-dataset "$PAIR_ARCHIVE"` to the `quant-engine` startup
arguments. Select **Statistical Arbitrage** and the ordered pair in
Strategy Center, or call `quant_run_backtest` with the configured
`dataset_version`, `strategy_id=statistical_arbitrage` and `version=0.1.0`.
The report shows qualification, calibration range, filled orders, peak
hedge residual and unresolved terminal imbalance for each window. Use a
separate migrated research result database to retain the complete trace
and read the same report after a restart. [Research result storage](engine-service.md#research-result-storage)

## Replay grid and market-making orders

Capture a continuous, single-symbol Testnet session through the public WebSocket.
The archive contains level-50 book changes and individual trade prints in receive
order. If capture fails, capture a fresh session. Use an unused archive path in
a directory you own. The recorder publishes a private file after validating the
session. [Bybit order book](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook) · [Bybit trades](https://bybit-exchange.github.io/docs/v5/websocket/public/trade)

A WebSocket upgrade rate limit makes `passive-capture` exit with the reported
remaining wait in seconds. After that delay, start a new capture for the full
continuous window.

```sh
uv run --project python --locked quant-engine-research passive-capture \
  --symbol ETHUSDT --dataset-version eth-passive-01 --duration-sec 30 --output "$PASSIVE_TAPE"
uv run --project python --locked quant-engine-research passive-inspect --archive "$PASSIVE_TAPE"
uv run --project python --locked quant-engine-research passive-replay-schema
uv run --project python --locked quant-engine-research passive-replay \
  --archive "$PASSIVE_TAPE" --spec "$PASSIVE_SETTINGS" > "$PASSIVE_REPORT"
```

Supply the following settings in `PASSIVE_SETTINGS` and verify the instrument
rules and funding interval for the captured contract. Use `"market_making"`
to replay market making on the same archive. Supply any settlement inside the
capture with its timestamp, settled rate and mark. [Bybit instrument rules](https://bybit-exchange.github.io/docs/v5/market/instrument) · [Bybit funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate)

```json
{
  "strategy": "grid",
  "instrument": {
    "price_increment": "0.01",
    "size_increment": "0.01",
    "min_quantity": "0.01",
    "max_quantity": "1",
    "min_notional": "5"
  },
  "initial_cash": "3000",
  "exposure_fraction": "0.5",
  "maker_fee_bps": "2",
  "quote_budget_usdt": "1000",
  "spread_ticks": 1,
  "grid_levels": 3,
  "refresh_ms": 1000,
  "funding_interval_hours": 2,
  "settled_funding": []
}
```

The grid splits its USDT budget across fixed buy levels and posts paired
exits for credited inventory. Market making uses the per-side quote budget and
checks its refresh interval when the next book observation arrives. Quotes are
skewed by inventory. The engine waits for cancellation before submitting
replacements and marks carried inventory at the end. L2 queue position is
simulated. Late prints, trades with exchange clocks ahead of the observation,
and block or RPI prints are counted separately from matching inputs. The report
includes both the archive and trace digests and can be saved alongside its
settings. [Nautilus trade-based execution](https://nautilustrader.io/docs/latest/concepts/backtesting/trade-based-execution/)

### Compare both strategies in DSH

Configure the market engine with a sealed tape and a separate comparison
settings file.

```sh
uv run --project python --locked quant-engine \
  --symbols ETHUSDT --port 8765 --database "$MARKET_DATABASE" \
  --capability-socket "$MARKET_SOCKET" --research-artifacts "$RESEARCH_DATABASE" \
  --passive-dataset "$PASSIVE_TAPE" "$PASSIVE_COMPARISON_SETTINGS"
```

Use the same instrument, costs, funding, and policy fields shown above in
`PASSIVE_COMPARISON_SETTINGS`. Omit `strategy` and add the following
`splits` object. For a tape with 16 depth observations, one possible split is
`{"development_depth_records": 4, "holdout_depth_records": 4, "fold_depth_records": 4, "folds": 2}`.
Use `passive-inspect` to obtain the actual count. The split must exactly cover
that count and each window starts at a depth observation. Each partition starts
with fresh simulation cash and reconstructed depth. The full run carries its
inventory across the partition boundaries.

Point the DSH plugin to this engine and capability socket. Open Strategy
Center, select either strategy and the passive tape, and click **Compare grid
and market making**. The panel shows both sets of results for the same windows.
Use migrated market and research databases at separate paths. Keep the tape,
settings and research database together for later retrieval with the same
strategy versions. The results are available through
`quant_get_strategy_performance` after restart.

## Replay recorded market events

Start the current [public market engine](engine-service.md) with the selected
symbol. Once its Testnet public subscriptions have been active for a minute,
record observations through the engine's same-user market capability. Use an
unused output path in a directory you own. The CLI publishes a private archive
once the window passes its input, cadence and continuity checks. If the
connection changes or the book becomes unavailable, wait for coverage to
recover and start a fresh capture.

```sh
uv run --project python --locked quant-engine-research venue-capture \
  --origin http://127.0.0.1:8765 --capability-socket "$MARKET_SOCKET" \
  --symbol BTCUSDT --dataset-version btc-event-window-01 \
  --samples 17 --interval-ms 1500 --output "$VENUE_ARCHIVE"
uv run --project python --locked quant-engine-research venue-replay-schema
```

Save the following structure in `VENUE_SPEC`. Replace the instrument fields
and funding interval with values verified for the captured symbol. Choose
research costs and use the same specification for comparable runs. This
example uses 16 decisions plus one terminal observation for marking.

```json
{
  "format_version": 1,
  "strategies": ["funding_basis", "order_book_imbalance"],
  "instrument": {
    "price_increment": "0.1",
    "size_increment": "0.001",
    "min_quantity": "0.001",
    "max_quantity": "1",
    "min_notional": "5"
  },
  "costs": {
    "initial_cash": "3000",
    "maker_fee_bps": "2",
    "taker_fee_bps": "6",
    "slippage_bps": "1",
    "market_impact_bps": "2",
    "depth_fraction": "0.3",
    "max_depth_quantity": "0.005",
    "exposure_fraction": "0.4",
    "delay_ms": 100
  },
  "splits": {"development_samples": 4, "holdout_samples": 4, "fold_samples": 2, "folds": 4},
  "funding_interval_minutes": 480,
  "settled_funding": []
}
```

The replay uses one fixed funding interval throughout the capture. Supply a
`{ "timestamp_ms": ..., "rate": "...", "mark": "..." }` entry for each UTC
settlement in the captured interval, in chronological order. Use an empty
array when the window contains no settlement. Use settled rates and their
valuation marks. The live indicated rate is an input to the funding-basis
signal. [Bybit instruments](https://bybit-exchange.github.io/docs/v5/market/instrument) · [Settled funding rates](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate)

```sh
uv run --project python --locked quant-engine-research venue-replay \
  --archive "$VENUE_ARCHIVE" --spec "$VENUE_SPEC" > "$VENUE_RESULT"
```

The offline report retains archive and settings hashes, coverage of eligible
signals, decision and execution timestamps, and native IOC order and fill
evidence. It compares development, holdout, fixed walk-forward windows and
the continuous replay. A repeated exchange book timestamp contributes zero
executable depth. The IOC model accounts for the observed spread, taker fees,
adverse price adjustments and funding on carried inventory. Thin or quiet
Testnet windows can produce few eligible decisions. Returns and tail losses
use observation units. Treat short windows as execution checks and collect
longer independent samples for strategy research. Reports confer no trading
approval.

To use the same inputs in DSH, append `--venue-dataset "$VENUE_ARCHIVE" "$VENUE_SPEC"`
to the `quant-engine` startup arguments. In Strategy Center choose a configured
strategy version, select its compatible archive, and click **Run backtest**.
For a side-by-side comparison call `quant_compare_strategies` with the archive's
`dataset_version` and two to four exact strategy versions. Both read the same
settings and results. Configure the separate results database at
`0027_strategy_backtest_results` to recover results after restart. The engine
retains the complete continuous native trace and settings there. The archive
and specification remain the inputs for future runs. Without a configured
result database, completed reports live in the engine session.
[Research result storage](engine-service.md#research-result-storage)

## Evaluate the DSH research model

Run the compiled research team against a local OpenAI-compatible inference
server. Point the evaluator at its `127.0.0.1` model endpoint and exact model
alias. The temporary SDK Profile selects that route for its research Agents.

```sh
pnpm build
pnpm --dir apps/dsh-plugin run eval:research-team \
  --endpoint http://127.0.0.1:39080/v1 \
  --model "$EVAL_MODEL" \
  --receipt "$EVAL_RECEIPT"
```

Set `DSH_BIN` when using a separate DSH CLI. Pass the SHA-256 you verified for
the loaded model as `--model-sha256` and the runtime version as
`--inference-release` to preserve provenance. The output reports individual
case verdicts and versioned prompt hashes. Exit `1` means at least one
behavioral case failed. Exit `2` means the evaluator could not obtain a
usable SDK run. Repeat for the route and model you intend to deploy.

The cases use synthetic snapshots with expected decisions, missing inputs
and planted commands in external evidence. They measure advisory behavior
and leave profitability evaluation to historical and forward validation.

## Evaluate the DSH background decisions

Use the loopback inference server with a 16,384-token context window for this
suite. Build the Bundle and give the new receipt an unused output path. The runner
writes the model route, optional model provenance, prompt hashes, and individual
case checks.

```sh
pnpm build
pnpm --dir apps/dsh-plugin run eval:background \
  --endpoint http://127.0.0.1:39080/v1 \
  --model "$EVAL_MODEL" \
  --receipt "$EVAL_RECEIPT"
```

The disposable SDK Profile runs the compiled Host, scheduler, and decision
tools with synthetic Bybit public data and a synthetic Testnet service. Cases
inspect candidate discovery, evidence reads, simulated entries and exits,
and the original Testnet request receipt. An independent scripted case checks
invalid cycle IDs, out-of-universe symbols, risk rejection, and duplicate
requests through the same Host. No Bybit credentials or exchange connectivity
are required. This suite measures local-model tool use and Host enforcement.
The Python-owned internal-paper service and authenticated exchange routes have
their own acceptance steps.

## Evaluate the DSH internal-paper cycle

Start the loopback inference server with a 16,384-token context window. Use the
workspace's locked Python environment and a fresh receipt path.

```sh
uv sync --project python --locked --all-groups
pnpm build
pnpm --dir apps/dsh-plugin run eval:paper \
  --paper-python "$PWD/python/.venv/bin/python" \
  --endpoint http://127.0.0.1:39080/v1 \
  --model "$EVAL_MODEL" \
  --receipt "$EVAL_RECEIPT"
```

Each case creates a disposable SDK Agent and starts the official Python paper
bootstrap over a newly migrated database and a private Unix capability socket.
The cases check an ordinary synthetic fill, recovery of the original receipt
after a dropped response, and a missing fixture. They verify durable effects
without contacting Bybit. The suite runs on macOS or Linux.

## Run a generated JavaScript candidate in isolation

Build the Bundle and make its pinned Docker image available before starting a
candidate experiment. The launcher accepts an absolute path to one UTF-8
JavaScript file. Export a default function to return the result as JSON.

```sh
pnpm build
docker pull node:22.20.0-alpine@sha256:dbcedd8aeab47fbc0f4dd4bffa55b7c3c729a707875968d467aaaea42d6225af
pnpm --dir apps/dsh-plugin run sandbox:run "$CANDIDATE_JS"
```

Docker receives the source on stdin after the restricted container exists.
The execution budget covers creation and execution. A separate bounded
cleanup window attempts forced removal. The receipt records the source
digest, image and cleanup status. Successful output is bounded and labeled
as untrusted research evidence. Use a completed experiment in the separate
backtest, validation and approval workflow.

## Validate a strategy candidate

Migrate the separate Lab result database to `0026_candidate_validation`
with the supported database upgrade command. Load the discovery and
validation archives with two `--strategy-dataset` arguments. Use the same
instrument. The validation archive's first candle, including warmup, must
start at or after the discovery archive's final close.

1. Use `quant_research_factor` on the discovery archive, then
   `quant_generate_strategy_candidate` to freeze a configuration with that
   factor report.
2. Pass the candidate digest as `candidate_report_sha256` and the later
   `dataset_version` to `quant_evaluate_strategy_candidate`. Python replays
   the candidate and installed defaults with identical market data, costs
   and native fill rules. The report includes each partition's return,
   drawdown, fills, ready sample count and execution trace digest.
3. Read the saved comparison with `quant_get_research_report` and kind
   `strategy_candidate_validation`. Review it with the original factor
   report and prospective paper evidence before considering promotion.

The comparison is research evidence. A separate authorized review and the
required paper evidence govern deployment.

## Run the frozen candidate in prospective paper

Use a dedicated research database or a verified copy containing the retained
candidate and comparison. Migrate it to `0026_candidate_validation` with
the result writer stopped. Supply the comparison digest and the exact
validation archive used by `quant_evaluate_strategy_candidate`. Use a new
paper session for each trial.

```sh
uv run --project python --locked quant-engine-research candidate-paper-trial \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION" \
  --validation "$VALIDATION_SHA256" --archive "$VALIDATION_ARCHIVE" \
  --observations 12 --interval-seconds 30
uv run --project python --locked quant-engine-research paper-status \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION"
uv run --project python --locked quant-engine-research paper-evidence \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION"
```

For PostgreSQL, use `--postgres-service bybit-quant-research` for each
command and include `--extra postgres` in `uv run`. The Python owner uses
public Testnet observations and local Nautilus matching. The signal cutoff
is the current quote hour minus the archived delay. Start once that cutoff
reaches the validation archive's last close. The native owner uses live
depth and independent risk limits with simulated cash. Each journal sample
records the signal cutoff, its settled funding rate, simulated order and
position evidence.

The completed status includes the original candidate and validation digests,
the publication digest and the paper evidence digest. It reports zero fills
when the completed observations produced no execution. Preserved outcomes
are available for separate review.

## Approve a frozen strategy candidate

Retain the candidate export with `report_sha256`, `created_at_ms` and
`summary`, and the same validation archive used for paper. Run
`quant-engine-research candidate-replay --candidate candidate.json --archive archive.json`
inside the pinned, credential-free research runtime with networking disabled.
Capture its output and record the runtime and replay SHA-256 values in a
local isolation attestation using `runtime_sha256`, `replay_bytes_sha256`,
`network_disabled` and `credential_free`. The approval command verifies
all comparison windows and their native traces against the retained
comparison, then checks positive simulated fills against the paper journal
and durable native decisions.

```sh
uv run --project python --locked quant-engine-research approve-candidate \
  --database "$TESTNET_DB" --session "$TESTNET_SESSION" \
  --account-ref "$TESTNET_ACCOUNT_REF" --profile-ref "$TESTNET_PROFILE_REF" \
  --symbol "$SYMBOL" --strategy-id "$STRATEGY_ID" \
  --research-database "$RESEARCH_DB" --paper-session "$PAPER_SESSION" \
  --archive "$VALIDATION_ARCHIVE" --isolated-replay "$ISOLATED_REPLAY" \
  --isolation-receipt "$ISOLATION_ATTESTATION" --confidence "$REVIEW_CONFIDENCE" \
  --regime "$REVIEW_REGIME" --review-ref "$REVIEW_REF" \
  --expected-revision "$CURRENT_APPROVAL_REVISION"
```

For PostgreSQL, select each migrated database with its corresponding
`--postgres-service` or `--research-postgres-service` and include
`--extra postgres` in `uv run`. Stop the target owner for the approval.
Each candidate roster entry identifies a specific scoped review. The native
owner resolves its settings from the approval ledger. It uses delayed
closed candles and settled funding for the candidate signal, with the
existing live inputs for order risk. The execution grant and the selector's
score and regime checks apply independently. The same rollback command
restores a previous candidate or default strategy.
[Bybit funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [Rollback workflow](#roll-back-a-review)

## Archive and query historical research inputs

Archive a complete closed-candle JSON input as Parquet and inspect the resulting
market data with the locked DuckDB runtime.

```sh
uv run --project python --locked quant-engine-research archive-pack \
  --input "$HISTORICAL_JSON" --output "$HISTORICAL_PARQUET"
uv run --project python --locked quant-engine-research archive-summary \
  --input "$HISTORICAL_PARQUET"
uv run --project python --locked quant-engine-research archive-export \
  --input "$HISTORICAL_PARQUET" > "$RESTORED_JSON"
```

`archive-pack` publishes a complete file at an unused output path. The Parquet
file stores exact decimal OHLCV and settled funding. Its metadata binds those
columns to the original replay input and its SHA-256. `archive-summary` accepts
optional `--start-ms` and `--end-ms` on UTC hour boundaries for a half-open
interval. It reports candle and funding counts, prices, volume and the sum of
the selected funding rates. DuckDB runs a fixed query on the verified data in
memory with external access disabled. The funding-rate sum describes the archive
and actual strategy funding P&L comes from its replay. [DuckDB security settings](https://duckdb.org/docs/1.5/operations_manual/securing_duckdb/overview)

Use either the original JSON input or its verified `.parquet` archive in replay,
model validation, registered-model templates, candidate review and the engine's
`--strategy-dataset` options. Existing receipts use the original JSON SHA-256.
The pack receipt also records the Parquet file's separate SHA-256. For a new
scheduled window, use `model-schedule --input-at` to export its exact input, then
pass that input to `archive-pack`.

## Compare a frozen instrument cohort

Before the first evaluated hour, declare two to eight Testnet USDT
perpetuals and the hourly strategies to compare. Use `cohort-schema`
to inspect the specification. The `costs` and `splits` fields use the
historical replay schema. Freezing records the full observed trading
roster and binds the declaration to the next UTC hour.
[Bybit's public instrument catalogue](https://bybit-exchange.github.io/docs/v5/market/instrument)

```sh
uv run --project python --locked quant-engine-research cohort-freeze \
  --spec "$COHORT_SPEC" --output "$FROZEN_COHORT"
```

The receipt includes `end_ms_exclusive`. After that boundary closes,
collect the exact candle and funding intervals for every member and replay
the archive offline. Collection publishes the archive atomically after all
members validate. Early, dropped, exchanged and shifted inputs refuse the
comparison. For independently retained inputs, repeat `--input` for each
member in place of `--archive`.

```sh
uv run --project python --locked quant-engine-research cohort-collect \
  --cohort "$FROZEN_COHORT" --output "$COHORT_MARKET"
uv run --project python --locked quant-engine-research cohort-replay \
  --cohort "$FROZEN_COHORT" --archive "$COHORT_MARKET" > "$COHORT_REPORT"
```

Review per-instrument Nautilus windows, cost assumptions and input digests
together. The plan applies to the declared prospective interval. For older
cohorts, keep the roster evidence collected when those cohorts were selected.

## Compare parameter sensitivity

Use the same archived input, instrument settings and execution costs for
the entire grid. Prepare a JSON file with scalar axes for one installed
strategy. For SMA crossover, one example is
`{"format_version":1,"axes":{"fast":[6,10,16],"slow":[24,30,48]}}`.
The complete grid includes at most 16 candidates including the installed
defaults. The strategy's parameter validation applies to each combination,
and the configured exposure ceiling stays fixed.

```sh
uv run --project python --locked quant-engine-research sensitivity-schema
uv run --project python --locked quant-engine-research sensitivity \
  --input "$REPLAY_INPUT" --strategy-id sma_cross --grid "$PARAMETER_GRID" \
  > "$SENSITIVITY_REPORT"
```

For a batch screen, provision the locked `vectorbt` extra when building the
credential-free research runtime. For a wheel-based build, export the
dependencies with `uv export --project python --locked --no-dev --extra vectorbt
--no-emit-workspace` and install them with the workspace wheels before
isolating the runtime. Then run the installed command with networking disabled.
[VectorBT source and license](https://github.com/polakowo/vectorbt/blob/16eae937db92ce990db544af5ac9434b1b1f4226/LICENSE.md)

```sh
quant-engine-research sensitivity --input "$REPLAY_INPUT" \
  --strategy-id sma_cross --grid "$PARAMETER_GRID" --vectorbt-shortlist 2 \
  > "$SENSITIVITY_REPORT"
```

The screen ranks all declared candidates and shortlists up to two per
calibration window. The shortlist and default proceed to native calibration
and rolling validation. VectorBT models taker fees and combined spread,
slippage and impact. Nautilus applies the full replay assumptions, including
funding and the contract's size and depth rules. Final holdout selection still
uses the native eligibility checks. This mode accepts closed-bar exposure
strategies such as SMA crossover. DCA uses the native contribution schedule.
The report includes per-candidate VectorBT results and the exact calibration
input digest.

The sensitivity study uses the first replay block for calibration, the
following blocks for rolling validation, and the final block for an
independent holdout. Each calibration ends before the first validation
signal's cutoff. The gap is the modeled signal delay plus one hour. Plan
at least 30 calibration samples after reserving that gap, and at least
30 samples in the last development block after reserving its gap to
the final holdout.

Compare the rolling calibration selections and their subsequent validation
results. The final holdout runs the selected configuration and default
baseline. If every candidate fails the calibration rules, the final holdout
runs only the default baseline. The rules require full signal coverage, a
positive Sharpe ratio, at least one fill and intact equity. Save the grid
and data with the research artifact and its digest. The parameter study is
review evidence and has no deployment authority.
[Rolling-origin validation](https://otexts.com/fpp3/tscv.html)

## Validate a trained factor model

Use an archived historical input with the existing replay schema. Provide a
JSON specification containing the return horizon and ridge penalties, for
example `{"format_version":1,"horizon_hours":4,"penalties":[0.01,0.1,1.0,10.0]}`.
The study fits a five-factor ridge model with training-only standardization.
Labels measure the return from the modeled execution open to the open at
the requested horizon.

```sh
uv run --project python --locked quant-engine-research model-study-schema
uv run --project python --locked quant-engine-research model-study \
  --input "$REPLAY_INPUT" --spec "$MODEL_SPEC" > "$MODEL_REPORT"
```

Each calibration keeps only labels whose last price occurs before the
first validation signal cutoff. The last development block ends early
enough that all of its labels are known before the final holdout cutoff.
Plan at least 30 samples per calibration and validation block after those
cuts. The final holdout loses its last `horizon_hours - 1` entry samples
so every retained forecast has an observed outcome.

Compare the model's prediction error to the mean training return, and its
native holdout replay to the installed deterministic factor strategy.
The final model uses the penalty with the lowest pooled squared error
across the development folds. The trading replay suppresses signals
within a two-sided estimated execution-cost band and updates target
exposure hourly. Keep the spec, inputs,
fit, and report digest for review. This offline artifact does not qualify
a model to trade. [Purging and embargo](https://catalogimages.wiley.com/images/db/pdf/9781119482086.excerpt.pdf)

## Run the Qlib factor and model study

Use the same sealed replay input and model specification as above.
The optional Qlib 0.9.7 runtime uses CPython 3.12 on macOS or Linux x86-64.
Qlib imports LightGBM during model loading, which needs OpenMP. Use
`brew install libomp` on macOS, or provide `libgomp1` on Debian-based
images. [Qlib wheels](https://pypi.org/project/pyqlib/0.9.7/#files)
[LightGBM installation guide](https://lightgbm.readthedocs.io/en/latest/Installation-Guide.html)

```sh
uv run --project python --python 3.12 --locked --extra qlib \
  quant-engine-research qlib-study --input "$REPLAY_INPUT" \
  --spec "$MODEL_SPEC" > "$QLIB_REPORT"
```

Qlib evaluates its five Alpha158 formulas on an hourly local binary
store built from the public archive. Each forecast uses candles closed
before its signal cutoff. The model fits on purged training rows and
predicts through a feature-only Qlib dataset. The penalty is selected on
rolling development folds and then locked for the Nautilus holdout.
The report includes the original formulas, package versions, fit,
data and code digests, held-out error against the training mean, and
both native replay results. Keep the report with the other research
artifacts. Model registration still requires its own verified evidence.
[Qlib source and license](https://github.com/microsoft/qlib/blob/v0.9.7/LICENSE)

## Evaluate a reinforcement learning policy

Use an archived, closed hourly USDT perpetual history with settled funding.
The study spec can contain only `{"format_version":1}` to select the fixed
defaults. Review the schema for the seed, training history, learning rate,
discount and exploration parameters.

```sh
uv run --project python --locked quant-engine-rl-study schema
uv run --project python --locked quant-engine-rl-study study \
  --input "$HOURLY_ARCHIVE" --spec "$RL_SETTINGS" > "$RL_REPORT"
```

Each fit uses lagged closed prices, hourly open-to-open rewards, modeled
turnover costs and settled funding. Training ends before the window's
first signal cutoff. The frozen policy requests cash or a bounded long
exposure. The next held-out window and rollout use native fills, fees
and funding. Compare the policy with the always-flat and constant target
results under the identical replay settings. The report includes both
action-value tables and sample, input and report digests. The study is
offline research and emits no deployment approval.
[Study design](../../sdd/features/DESIGN_OFFLINE_REINFORCEMENT_LEARNING.md)

## Replay a leveraged margin scenario

Capture the closed hourly mark prices for a sealed USDT-perpetual archive and
the current Testnet risk tiers. Replay the same archive at one times leverage
and at the requested leverage with the same strategy, costs and windows.

```sh
uv run --project python --locked quant-engine-margin-replay capture \
  --input "$HOURLY_ARCHIVE" --output "$MARGIN_EVIDENCE"
uv run --project python --locked quant-engine-margin-replay replay \
  --input "$HOURLY_ARCHIVE" --margin-evidence "$MARGIN_EVIDENCE" \
  --strategy-id sma_cross --leverage 5 > "$MARGIN_REPORT"
```

The capture uses public Testnet HTTP GETs. The replay uses the archived inputs
offline and checks the dataset digest, symbol and hourly coverage. The model
uses one USDT-settled position, recorded funding and the captured tier
schedule. The report records the tier snapshot time. A maintenance breach at
an hourly mark triggers native reduce-only IOC orders. Available depth can
leave part of the position open. The report includes the trigger evidence,
native fills and residual position for each replay window. Use it as
research evidence. [Replay design](../../sdd/features/DESIGN_HISTORICAL_MARGIN_REPLAY.md)

## Compare combinatorial development paths

Run combinatorial purged cross-validation (CPCV) on the same archived
input. Declare the ridge penalty and group layout before running the
study. One example spec is
`{"format_version":1,"horizon_hours":4,"penalty":1.0,"groups":6,"test_groups":2,"embargo_hours":2}`.

```sh
uv run --project python --locked quant-engine-research model-cpcv-schema
uv run --project python --locked quant-engine-research model-cpcv \
  --input "$REPLAY_INPUT" --spec "$CPCV_SPEC" > "$CPCV_REPORT"
```

Each fit excludes training intervals that touch a test group's signal or
label interval. It also excludes training signal cutoffs in the embargo
after that group's last label resolves and later rows whose feature
history still overlaps the test interval. The output retains the selected
test groups, retained training entries, purge and embargo counts, and the
assignment of each test block to one continuous Nautilus path. Six
groups with two held out per split yield fifteen fits and five paths.

Each path uses the same development market period. Some fits use
development samples later than the corresponding test group. Compare the
distribution as a development diagnostic and preserve the separate
chronological model study for the final holdout.
[Combinatorial purged cross-validation](https://www.wiley.com/en-in/advances-in-financial-machine-learning-p-9781119482109)

## Retain a trained model version

Stop consumers of the dedicated research database before running
`pnpm db:upgrade "$RESEARCH_DB"`. Keep the backup receipt and confirm
the database is at revision `0012_model_evidence` or newer. Keep the
archived replay input, JSON specs and original report files.

For a migrated PostgreSQL registry, add `--extra postgres` to `uv run` and
use `--postgres-service bybit-quant-models` in place of `--database` for the
model record, attachment, frozen review and lookup commands. To read that
registry from the research Lab, start `quant-engine` with
`--research-model-postgres-service bybit-quant-models`. The Lab uses read-only
transactions for the source and writes evaluation results to its configured
artifact database. [PostgreSQL migration procedure](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

Create an isolation receipt for each actual isolated run. The JSON includes
`runtime_sha256`, `wheels_sha256` (wheel basename to
SHA-256), and `dataset_bytes_sha256`, `spec_bytes_sha256` and
`report_bytes_sha256` for the exact files. Set `network_disabled`,
`credential_free` and `host_bytes_equal` to `true` after verifying each
condition. The receipt is a local attestation. Import checks the file
digests and independently reproduces the study from the input and spec.

```sh
uv run --project python --locked quant-engine-research model-record \
  --database "$RESEARCH_DB" --input "$REPLAY_INPUT" --spec "$MODEL_SPEC" \
  --report "$MODEL_REPORT" --isolation-receipt "$MODEL_ISOLATION_RECEIPT" \
  --hypothesis "$MODEL_HYPOTHESIS"
```

Record the returned `version_sha256` as `MODEL_VERSION`. Set the CPCV
spec's fixed penalty and horizon to match the registered fit. Run CPCV
with the same archived input and prepare its own isolation receipt.

```sh
uv run --project python --locked quant-engine-research model-attach-cpcv \
  --database "$RESEARCH_DB" --version "$MODEL_VERSION" \
  --input "$REPLAY_INPUT" --spec "$CPCV_SPEC" --report "$CPCV_REPORT" \
  --isolation-receipt "$CPCV_ISOLATION_RECEIPT"
uv run --project python --locked quant-engine-research model-versions \
  --database "$RESEARCH_DB" --symbol BTCUSDT --limit 20
uv run --project python --locked quant-engine-research model-version \
  --database "$RESEARCH_DB" --version "$MODEL_VERSION"
uv run --project python --locked quant-engine-research model-evidence \
  --database "$RESEARCH_DB" --evidence "$EVIDENCE_SHA256" > "$EVIDENCE_EXPORT"
```

The export includes `report_text` with the original UTF-8 report and
`report_bytes_sha256` for verification. A version remains `research_only`
even when all artifacts reproduce. Record underperforming experiments
as well, and use the separate operator workflow for strategy approval.

## Review a frozen model on later data

Provide a later, contiguous archive with the same instrument, source and
execution assumptions. It must contain the warm-up history, a complete
review window and all the closing candles needed for its forecast labels.
The first review signal must follow the resolution of the last label in
the original holdout. The review uses the original holdout's sample count
within the supported range of 30–168.

Save a JSON review spec with `format_version: 1`, `end_ms` aligned to a UTC
hour, and positive `forecast_gap_increase_bps` and `native_gap_increase_bps`
thresholds. A periodic job can submit the next complete archive and its
scheduled window end through this command. Use the `purged_model` evidence
digest from `model-record` as `TRAINING_EVIDENCE`.

```sh
uv run --project python --locked quant-engine-research model-review-schema
uv run --project python --locked quant-engine-research model-review \
  --database "$RESEARCH_DB" --version "$MODEL_VERSION" \
  --evidence "$TRAINING_EVIDENCE" --input "$LATER_INPUT" --spec "$REVIEW_SPEC"
```

Use the returned evidence digest with `model-evidence` to read the report.
The review keeps the fitted coefficients fixed and measures the change in
the gap to the forecast and native return baselines. A check triggers when
the model trails the current baseline and the gap has increased by at
least the configured threshold. A degraded or impaired result retains a
candidate experiment with the prior model reference and bounded penalty
grid. That experiment and any promotion follow the existing evidence and
operator approval workflow.

## Schedule public Testnet model reviews

Use a dedicated research database. Stop its consumers before running
`pnpm db:upgrade "$RESEARCH_DB"` and keep its backup receipt. Scheduled
reviews require `0013_model_review_runs` or newer. Keep the exact
`TRAINING_INPUT` bytes originally passed to `model-record`. Those bytes
bind the instrument, partition and replay cost assumptions for later runs.

For PostgreSQL, add `--extra postgres` to `uv run` and replace `--database`
with `--postgres-service bybit-quant-research` for the worker, status and
exports. Service aliases to the same database share ownership for the same
schedule. A worker that loses its lease cannot publish the current window.
A replacement starts from the last committed review. [PostgreSQL migration procedure](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

Prepare a JSON schedule with `format_version: 1`, `model_version_sha256`,
`training_evidence_sha256`, an explicit `first_end_ms` on a UTC hour,
`cadence_hours` from 1 through 168, and positive `forecast_gap_increase_bps`
and `native_gap_increase_bps`. Choose the first window so its first signal
follows the last resolved label in the training report's holdout. Every
window uses the same sample count. Set a cadence shorter than that count
for rolling, overlapping reviews. A window becomes ready when its last
label candle has closed plus a five-second publication allowance.

```sh
uv run --project python --locked quant-engine-research model-schedule-schema
uv run --project python --locked quant-engine-research model-schedule \
  --database "$RESEARCH_DB" --spec "$SCHEDULE_SPEC" --template "$TRAINING_INPUT" --watch
```

With `--watch`, the credential-free worker collects exact, closed public
Bybit Testnet candles and realized funding. It records only a complete
window whose instrument constraints and funding interval match the
template. A transient provider failure emits a retry event and leaves
the same window due. Stop the worker with SIGINT or SIGTERM. Start it
again with the same spec to resume from the last committed window. Omit
`--watch` to process only the earliest outstanding window. An operator can
supervise the same command as a local service.

```sh
uv run --project python --locked quant-engine-research model-schedule \
  --database "$RESEARCH_DB" --spec "$SCHEDULE_SPEC" --status
uv run --project python --locked quant-engine-research model-schedule \
  --database "$RESEARCH_DB" --spec "$SCHEDULE_SPEC" --input-at "$WINDOW_END_MS" > "$REVIEW_INPUT"
uv run --project python --locked quant-engine-research model-schedule \
  --database "$RESEARCH_DB" --spec "$SCHEDULE_SPEC" --review-at "$WINDOW_END_MS"
uv run --project python --locked quant-engine-research model-evidence \
  --database "$RESEARCH_DB" --evidence "$REVIEW_EVIDENCE_SHA256"
```

Status and input export read the selected database without contacting Bybit. Match the
export SHA-256 to the schedule receipt. A degraded review records a study proposal.
To execute it automatically, set `"run_candidate_experiments": true` in the schedule JSON.
This creates a distinct schedule identity and starts from its `first_end_ms`.
The scheduler permits at most one study per degradation episode and one pending
study at a time. It waits for a later holdout whose entire delayed feature window
follows the trigger's last label.
The status includes the trigger and, when ready, both fits' error and net return on
the same holdout. Use `--input-at` for the completion window to export the input.
Use `--review-at` with `completed_end_ms` to obtain its `evidence_sha256`, then
pass that digest to `model-evidence` to retrieve the complete study.
Registering a candidate and approving it for execution still require their own evidence and workflows.
[Bybit candle archive](https://bybit-exchange.github.io/docs/v5/market/kline) ·
[Bybit funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate)

### Include signed Testnet strategy feedback

Add this object to the schedule JSON using the Testnet owner's observation session ID.
The setting creates a distinct schedule identity. Set `first_end_ms` for the first
review of that schedule.

```json
{
  "testnet_feedback": {
    "session_id": "selected-testnet-session",
    "minimum_closed_positions": 5,
    "degradation_bps": 20,
    "opening_lookback_hours": 24
  }
}
```

Start the worker with the running Testnet owner's existing read-only capability
socket. The research database and Testnet owner may use separate databases.
Use the owner's configured loopback URL, which defaults to `http://127.0.0.1:8767`.

```sh
uv run --project python --locked quant-engine-research model-schedule \
  --database "$RESEARCH_DB" --spec "$SCHEDULE_SPEC" --template "$TRAINING_INPUT" \
  --testnet-observation-socket "$TESTNET_OBSERVATION_SOCKET" \
  --testnet-observation-origin http://127.0.0.1:8767 --watch
```

The feedback interval ends at each scheduled cutoff and starts at the preceding
scheduled cutoff. The first starts one cadence earlier. A position counts in
the interval in which it closes. Its verified opening may precede that interval
by up to the configured lookback. The lookup can use zero to 24 hours and
defaults to 24. An observation service interruption leaves the same window due.
The report preserves available observations and coverage when the ledger itself
has gaps. [Testnet position performance](testnet-reconciliation-owner.md#testnet-strategy-position-performance)

### Supervise the scheduled worker

Install the locked Python workspace into a separate environment and use the
installed `quant-engine-research` executable. Give each worker an existing
owner-only status directory such as `install -d -m 700 "$REVIEW_STATUS_DIR"`.
Start `model-schedule --watch` with the same database, spec and training input
from the manual run and add `--status-directory "$REVIEW_STATUS_DIR"`. With
signed feedback, run the worker as the user who owns the Testnet observation
socket and pass its observation arguments from the previous example.

On macOS create a user LaunchAgent with absolute `ProgramArguments` for the
installed command and absolute paths for the files and private logs. Set
`RunAtLoad` to `true`, `KeepAlive` to a dictionary with `SuccessfulExit` set
to `false`, `ThrottleInterval` to 15 seconds, `ExitTimeOut` to 30 seconds,
and `Umask` to decimal 63. For PostgreSQL, configure the job's `PGSERVICEFILE`
with the absolute path of the private libpq service file. Load the job with
`plutil -lint "$REVIEW_PLIST"` and `launchctl bootstrap "gui/$(id -u)" "$REVIEW_PLIST"`.
Use `launchctl print "gui/$(id -u)/$REVIEW_LABEL"` to inspect the supervised
process and `launchctl bootout "gui/$(id -u)/$REVIEW_LABEL"` for a planned stop.
[LaunchAgent operation](desktop-public-market.md#keep-the-local-public-engine-running)

```sh
quant-engine-research model-schedule --database "$RESEARCH_DB" \
  --spec "$SCHEDULE_SPEC" --status-directory "$REVIEW_STATUS_DIR" --status
```

`due_windows` counts the ready, unfinished windows from the durable schedule.
`runtime_compatible` checks the installed feature code, fit code and replay
engine against the retained training version. An incompatible build refuses
the schedule before collecting market data. Use its matching locked runtime
or register the independently reproduced fit for the new runtime through the
existing research version workflow.
`worker` reports its local process ID, phase, observation time, RSS and
cumulative CPU seconds. `running` means that the observed process identity
is present and its recorded progress is recent. The process refreshes its
observation at each phase and at least once a minute while waiting.
`retrying` indicates a temporary failure that leaves the same window due.
`stale` indicates an absent process identity or an observation over three
minutes old. A graceful stop reports `stopped`, and `unavailable` indicates
no valid observation for the schedule. Read the committed receipts for the
completed review and its feedback coverage. The process status file is
separate from database backup and restore.

`--status` summarizes coverage and flags deteriorating cohorts. Read the
recorded `evidence_sha256` with `model-evidence` to see the underlying signed
observations, realized costs, sampled drawdown and forecast errors in one
retained report. Comparisons require complete coverage and the configured
minimum of closed positions in each adjacent interval for the same strategy,
version, evaluation and opening regime. Returns use total executed entry
notional as the denominator. A decline of at least `degradation_bps` flags
the cohort for research into its parameters. Execution approvals continue
through the strategy review workflow.

### Bring scheduled evidence into DSH research

Run the existing market observation service with its private capability
socket and read-only `--research-model-ledger` or
`--research-model-postgres-service` source. Add one
`--review-schedule BTCUSDT "$SCHEDULE_SHA256"` argument for each intended
linear symbol in `--symbols`, up to eight symbols. Use the digest from
`model-schedule --status`. Choose the schedule covering the intended Testnet
account if you want signed performance included. The route projects only the
latest committed review for each pin. It exposes aggregate cohorts, forecast
comparisons and coverage without session or position records.

The Host reads these reviews through its existing market observation
connection. Manually started linear research jobs can include the matching
report with its maturity and evidence reference. To start a research-only
team automatically on each fresh report, enable `aiScheduledReviewEnabled`
in the Testnet Host configuration through the DSH Plugin Manager. It is off
by default and works independently of the background trading decision loop. The
team reviews the forecast and strategy evidence and records a flat proposal.
The **AI Research Team** panel displays the review window and digest for
scheduled jobs and the paired sample count and forecast MAE for both the
model and its training-mean baseline. The strategy specialist submits the
error comparison. The Host checks it against the sealed review before
saving the report. The specialist also selects a follow-up check from the
available evidence and explains the choice. The panel shows its earliest
window end and its success criteria. Forecast checks use the same frozen
model and a non-overlapping set of paired forecasts. Signed checks use
coverage and attribution, and a cohort return check keeps the original
strategy version, evaluation and opening regime. When a subsequent sealed
report meets the observation requirements, the Host appends one result to
the original job with the observed metrics and report digest. Checks that
still need evidence appear as pending. The next specialist review can cite
up to three verified results from the same schedule. Its receipt links to
the original check and records how the outcome informs the next research
check. Restarting the Host preserves an
already claimed job and its verified result. An interrupted claim remains
visible as unsealed, and a new evidence digest can start a new job. [Desktop configuration Bundles](desktop-public-market.md#apply-a-configuration-only-bundle)

## Run a frozen model on the prospective paper book

Stop consumers of a dedicated research database, run
`pnpm db:upgrade "$RESEARCH_DB"`, and retain its backup receipt.
The trial runner requires the paper schema at `0021_paper_equity` or newer. Use the
registered version and its original `purged_model` evidence digest.
`TRAINING_INPUT` is the exact input file used to register that evidence.
Choose a new `PAPER_SESSION` for each trial.

```sh
uv run --project python --locked quant-engine-research model-paper-trial \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION" \
  --version "$MODEL_VERSION" --evidence "$TRAINING_EVIDENCE" \
  --template "$TRAINING_INPUT" --observations 4 --interval-seconds 2
uv run --project python --locked quant-engine-research paper-status \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION"
uv run --project python --locked quant-engine-research paper-evidence \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION" > "$PAPER_JOURNAL"
uv run --project python --locked quant-engine-research model-evidence \
  --database "$RESEARCH_DB" --evidence "$MODEL_PAPER_EVIDENCE"
```

Use `model_evidence_sha256` from the completed status as
`MODEL_PAPER_EVIDENCE`. It identifies a research-only `model_paper`
report. The standalone Nautilus Sandbox uses public Testnet observations,
the training archive's simulated cash and fee assumptions and the existing
paper owner limits. Each journal sample associates the current paper book,
its frozen forecast and any submitted order's durable identity and outcome.
Funding uses the public rate and the preceding closed mark candle.

With PostgreSQL, use `--postgres-service bybit-quant-research` for the
trial and both receipt commands, and add `--extra postgres` to `uv run`.
The native sandbox and research journal share one migrated database and
hold the paper ownership lease through receipt publication. Use the same
selector for `paper-trial` below. [PostgreSQL migration procedure](../../sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

A short trial can exercise the signal, risk and native execution path.
Set 2–60 observations and a 1–600 second interval. If a label uses the
13:00 UTC open as its final price, keep sampling until the 13:00–14:00
UTC candle has closed. The report counts hourly forecasts
and resolved horizons separately. It records the two public opens and the
outcome candle digest for each resolution. A completed trial can have zero
simulated fills. Graceful interruption preserves observed rows and protects
the session. Run a new session for a subsequent attempt.

## Run a prospective internal-paper trial

With services stopped, upgrade a dedicated research database to
`0021_paper_equity` or newer with `pnpm db:upgrade "$RESEARCH_DB"`.
Keep the verified backup receipt. Record the draft from the historical
replay and use its returned `evaluation_sha256` as `DRAFT_SHA256`.

```sh
uv run --project python --locked quant-engine-research record \
  --database "$RESEARCH_DB" --report "$DRAFT_REPORT"
uv run --project python --locked quant-engine-research paper-trial \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION" \
  --evaluation "$DRAFT_SHA256" --observations 30 --interval-seconds 10
uv run --project python --locked quant-engine-research paper-status \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION"
uv run --project python --locked quant-engine-research paper-evidence \
  --database "$RESEARCH_DB" --session "$PAPER_SESSION" > "$PAPER_EVIDENCE"
uv run --project python --locked quant-engine-research evaluation \
  --database "$RESEARCH_DB" --evaluation "$PAPER_EVALUATION_SHA256" > "$EVALUATION_REPORT"
```

Pick a fresh session ID for every run. The trial accepts 2 to 60
observations with 1 to 600 seconds between them. It reads closed hourly
candles, top-of-book quotes and funding information over public Testnet
HTTPS. The paper engine uses bounded simulated limit orders against those
quotes and reconciles any resting remainder before the next sample.
Trial evidence includes the risk policy, each distinct candle window,
quote timestamps, signals, durable command IDs, equity, fees and positions.
The installed paper instrument uses its configured simulated fees.

To cover a funding settlement, schedule observations on both sides of the
instrument's next funding time. Before a post-settlement order, the paper
owner loads the exact published rate and applies the cash flow to the
carried position using the previous one-minute mark candle close as the
settlement mark proxy. The funding event records position, rate, mark,
cash flow and reconciled cash separately from order fees. The trial stops
if the payout evidence is unavailable or the expected schedule changes.
[Funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [Mark price data](https://bybit-exchange.github.io/docs/v5/market/mark-kline)

Stale data, interruption, failure to settle an order and zero fills
prevent publication. Recorded events survive an interruption. If a process
is killed before it writes a terminal event, its last status is
`recording`. Start a new session for the next attempt.

The `complete` status contains a new evaluation digest to use as
`PAPER_EVALUATION_SHA256` and a paper evidence digest. SQLite retains the
input and completed evaluations separately. Review the observed duration and market coverage before
promotion. The internal-paper balance and fills are simulated. To review
and deploy from a different database, retain the research database with
the evidence and record the completed report in the Testnet database.
Use the new evaluation digest in the separate approval flow.

## Prepare an evaluation report

Get the current input schema and the identity of the installed implementation.

```sh
uv run --project python --locked quant-engine-research schema
uv run --project python --locked quant-engine-research identity --strategy-id sma_cross
```

Generate the evaluation draft with `replay --input "$REPLAY_INPUT"` and the
isolation, hypothesis, confidence and regime options described above. Retain that
exact archive. It binds the installed strategy/version, implementation and defaults,
closed one-hour USDT-linear data, capital, execution costs and settled funding.
Keep the individual experiment artifacts available under their SHA-256 references.

Provide `isolated`, `backtest`, `out_of_sample`, `walk_forward`, `native`
and `paper` receipts. Each receipt includes its artifact hash, pass outcome
and completion time in UTC milliseconds. The isolation receipt identifies
the pinned runtime and records network and credential isolation. Window
receipts report start and end times, sample and trade counts, net return
and maximum drawdown. Include at least 30 OOS observations, and supply the
OOS score, confidence, expected cost and eligible regimes used by the selector.
The walk-forward test windows must be disjoint and each training window must
end before its own test window begins. Final historical validation runs in
NautilusTrader and covers the held-out period. Run `paper-trial` afterward and
retain its completed journal, original draft and published evaluation digest.
Executable default approval requires that actual prospective internal-paper journal
and its native simulated fills; writing a receipt into JSON does not establish them.

The generated `economics` evidence compares native strategy, cash and passive-long
replays on the same dates, instrument, initial cash, exposure allowance, costs and
funding. The held-out window must have actual fills, ready signals, defined positive
net Sharpe and positive net return above both controls. At least two subsequent
independent folds must be informative; a strict majority of all declared folds must
win, and mean net excess across all folds must be positive against each control.
With two declared folds, both must win. Flat and undefined folds remain visible and
do not count as evidence of edge. Changed configurations must also beat installed
defaults under the same held-out and fold rules. Drawdown and actual exposure remain
reported risk observations. Confidence does not create an economic return.

`record` validates and retains the report, including incomplete or losing research.
It does not grant eligibility. On executable approval, the CLI independently replays
the exact archive and verifies the prospective journal's sealed digest, source report,
native fills, scope, sample times, net return and drawdown. Receipt measurements and
the economics digest must agree. OOS terminal dates and prospective paper evidence
must satisfy the existing 30-day freshness policy. The reviewer still examines
market coverage and the stated assumptions. Keep secrets out of all artifacts.

## Record and approve

Stop the worker and apply the maintained SQLite migration to the intended
Testnet database. Retain the verified backup receipt. Revision
`0010_strategy_approvals` adds the append-only evaluation and approval
records. Revision `0011_paper_trial_evidence` adds prospective paper events.

```sh
pnpm db:upgrade "$TESTNET_DB"
uv run --project python --locked quant-engine-research record \
  --database "$TESTNET_DB" --report "$EVALUATION_REPORT"
```

The record command returns `evaluation_sha256`. The same canonical report
returns the same hash. Submit a follow-up report with the completed stages
when earlier evidence is incomplete. Each version remains recorded under its
own hash. A recorded evaluation does not change the active review.
Run `status` with the database and scope shown below to inspect the current
approval, or use revision `0` when none exists. Use a new opaque review
reference for each approval decision.

```sh
uv run --project python --locked quant-engine-research approve \
  --database "$TESTNET_DB" --session "$TESTNET_SESSION" \
  --account-ref "$TESTNET_ACCOUNT_REF" --profile-ref "$TESTNET_PROFILE_REF" \
  --symbol BTCUSDT --strategy-id sma_cross \
  --evaluation "$EVALUATION_SHA256" --review-ref "$REVIEW_REF" \
  --archive "$REPLAY_INPUT" --paper-session "$PAPER_SESSION" \
  --paper-database "$RESEARCH_DB" \
  --expected-revision "$CURRENT_APPROVAL_REVISION"
```

`--archive` and `--paper-session` are required for default approval. Use the exact
archive that generated the economics evidence and the completed prospective
session that published this evaluation. For a separate research ledger, pass
`--paper-database "$RESEARCH_DB"` as shown; omit it when the journal is in the
approval database. PostgreSQL supports `--postgres-service` for the approval ledger
and `--paper-postgres-service` for the research journal, with `uv run --extra postgres`.
The two paper-source options are mutually exclusive. Export the completed report
from the research ledger and `record` it in the approval ledger before approval;
its canonical digest must remain unchanged.

Historical v1 reports retain their original canonical bytes and content addresses.
New optional economic fields that were absent in v1 are omitted when null; existing
nullable v1 fields retain their original form. Inspecting, exporting or recording a
legacy report again preserves its digest and audit history. A prior administrative
approval can still appear in `status`, while activation and rollback reject missing,
stale or failing economics. Retest and record a new complete report for a new explicit
approval; old evidence is never silently upgraded or reapproved.

Copy the returned `roster_entry` into the private launcher's `strategies`
list with the existing scope and portfolio limits. The native worker checks
each entry covered by the execution grant against its current stored approval,
including the evaluation digest, installed code, selector values, and review
reference. The existing 30-day evaluation freshness limit also applies at
strategy selection. See the [Testnet owner runbook](testnet-reconciliation-owner.md#testnet-strategy-plans).

## Roll back a review

Stop the worker and replace `approve` with `rollback`, omitting `--evaluation`
and adding `--restore-revision` for the earlier approved revision. Pass the
current `--expected-revision` and a new review reference. Omit the default approval's
`--archive`, `--paper-session` and paper-source options too. The command appends
a new approval event pointing to the older report. The older report must still
qualify against the installed code and evaluation freshness. Use the new
`roster_entry` on the next worker launch. The old strategy and review history
are retained in SQLite backups. [SQLite recovery procedure](../../sdd/reports/ADR_MIGRATION_BACKUP.md#recovery-procedure)
