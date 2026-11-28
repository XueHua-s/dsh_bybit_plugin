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
are reviewer inputs. Save the `evaluation` object as a report for `record`.
Run the prospective paper stage and obtain a separate approval before using
the strategy for Testnet execution.

## Replay grid and market-making orders

Capture a continuous, single-symbol Testnet session through the public WebSocket.
The archive contains level-50 book changes and individual trade prints in receive
order. If capture fails, capture a fresh session. Use an unused archive path in
a directory you own. The recorder publishes a private file after validating the
session. [Bybit order book](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook) · [Bybit trades](https://bybit-exchange.github.io/docs/v5/websocket/public/trade)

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

Use the reported strategy/version, source, license, implementation and
defaults hashes. Record the hypothesis, model and dataset versions, the hash
of the underlying data, and the hash of the common cost assumptions. Use
closed one-hour USDT-linear observations. Keep the individual experiment
artifacts available to the reviewer under their SHA-256 references.

Provide `isolated`, `backtest`, `out_of_sample`, `walk_forward`, `native`
and `paper` receipts. Each receipt includes its artifact hash, pass outcome
and completion time in UTC milliseconds. The isolation receipt identifies
the pinned runtime and records network and credential isolation. Window
receipts report start and end times, sample and trade counts, net return
and maximum drawdown. Include at least 30 OOS observations, and supply the
OOS score, confidence, expected cost and eligible regimes used by the selector.
The walk-forward test windows must be disjoint and each training window must
end before its own test window begins. Final historical validation runs in
NautilusTrader and covers the held-out period. Paper evidence comes afterward
from Internal Paper or Bybit Demo. Final native and paper receipts require
at least one trade each for this approval path.

The record command checks the supplied report and installed strategy hashes.
The reviewer must examine the underlying files and verify the costs, data,
model and actual execution before approving. Use the replay command to
reproduce a historical artifact from its archived input. Keep secrets out
of reports and experiment artifacts.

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
  --expected-revision "$CURRENT_APPROVAL_REVISION"
```

Copy the returned `roster_entry` into the private launcher's `strategies`
list with the existing scope and portfolio limits. The native worker checks
each entry covered by the execution grant against its current stored approval,
including the evaluation digest, installed code, selector values, and review
reference. The existing 30-day evaluation freshness limit also applies at
strategy selection. See the [Testnet owner runbook](testnet-reconciliation-owner.md#testnet-strategy-plans).

## Roll back a review

Stop the worker and replace `approve` with `rollback`, omitting `--evaluation`
and adding `--restore-revision` for the earlier approved revision. Pass the
current `--expected-revision` and a new review reference. The command appends
a new approval event pointing to the older report. The older report must still
qualify against the installed code and evaluation freshness. Use the new
`roster_entry` on the next worker launch. The old strategy and review history
are retained in SQLite backups. [SQLite recovery procedure](../../sdd/reports/ADR_MIGRATION_BACKUP.md#recovery-procedure)
