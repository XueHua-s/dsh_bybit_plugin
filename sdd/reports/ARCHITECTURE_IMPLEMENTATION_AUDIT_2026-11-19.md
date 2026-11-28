# Architecture implementation audit

Original audit date: 2026-11-19 · Current-state refresh: 2026-11-26
Source of truth: the user supplied architecture brief (`pasted-text-1.txt`),
`sdd/features/DEFINE_BYBIT_AI_QUANT.md`, and the current workspace source.

This is an evidence report, not a claim that the complete product is finished.

**Current-state note (2026-11-22):** Later dated receipts in this report
supersede earlier rows that describe the Host-to-Python internal-paper path as
disconnected. The packaged `internal_paper` process now provisions the built-in
credential-free fixture registry and the Host process harness reaches the
Python selector → portfolio planner → independent risk → synthetic OMS path.
Those receipts do not change the separate Testnet/Mainnet execution boundary,
the prompt-evaluation gate, or the scheduler's durable lease/restart status.
The 2026-11-25 scheduler recovery report now records local Profile leases and
restart protection. The dated snapshot below preserves the earlier findings.

## Current acceptance summary

The installed market and research engine now enforces brokered local HTTP authentication. A disposable DSH Web Profile reached the wheel-installed Python service on public Testnet data. The supervised service restarted cleanly and an official Collector received its operational metrics. [Market engine and installed Web evidence](BUILD_REPORT_MARKET_ENGINE_AUTHENTICATION.md)

The shared capability broker now recovers a verified stale socket. A supervised market engine restarted after SIGKILL and the same installed DSH Web session reached the replacement. The brokered paper process recovered its existing synthetic order receipt in protected mode. [Broker crash recovery](BUILD_REPORT_CAPABILITY_BROKER_RECOVERY.md)

The research data plane now accepts verified Parquet input alongside historical JSON. A frozen model used its archived training data to resume a public Testnet review, and local DuckDB verified the new window. Native replay and model study reproduced the original evidence. [Parquet research archive](BUILD_REPORT_PARQUET_RESEARCH_ARCHIVE.md)

The local Compose deployment now supplies PostgreSQL and the OpenTelemetry Collector. The market engine recovered writes after a database outage without a process restart. A verified logical restore and the source database both survived Compose recreation. An officially installed disposable DSH Web Profile observed engine readiness, and the Collector received metrics from the engine and DSH Host. [Local infrastructure deployment](BUILD_REPORT_LOCAL_COMPOSE_INFRASTRUCTURE.md)

The Compose Collector now forwards metrics to local Prometheus. An actual Collector outage fired the missing-telemetry alert and recovery cleared it while the public Testnet engine stayed ready. Container recreation retained historical metrics. A native Sandbox fixture and an installed disposable DSH Web Profile supplied execution and Agent observations. [Compose monitoring](BUILD_REPORT_COMPOSE_OPERATOR_MONITORING.md)

Operators now have a packaged Demo and Testnet owner launcher. It creates a protected local credential record, runs signed read-only preflight, and passes credentials and any separately approved action by distinct inherited pipes. Both mock-backed Nautilus Sandbox owners exercised the launcher and reconciled synthetic fills. [Owner launcher verification](BUILD_REPORT_BYBIT_OWNER_LAUNCHER.md)

| Requirement | Verified evidence | Open acceptance |
|---|---|---|
| Official DSH Bundle declaration, patch, Host and Client | The repository gate checks the packaged entries and accepts an exact deployment archive. Disposable Profiles exercised installation, upgrade, failure restoration, rollback and removal. The actual Desktop Profile moved to the 1.4.6 archive, preserved its state and reached the authenticated public engine before and after a managed restart. [Desktop market connection](BUILD_REPORT_DESKTOP_PUBLIC_MARKET_CONNECTION.md) · [Desktop deployment](BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md) | Integration with the intended signed account owners, which requires separate acceptance. |
| Operational PostgreSQL, Alembic and backups | PostgreSQL services cover market observations, internal paper, the three Bybit owners, strategy approvals, model evidence, scheduled reviews, prospective trials and Lab results. A logical archive restored to a separate PostgreSQL cluster and preserved audit records through a confirmed CLI upgrade. [Migration and recovery](BUILD_REPORT_POSTGRESQL_MIGRATION_COMMAND.md) · [Research runtime](BUILD_REPORT_POSTGRESQL_RESEARCH_RUNTIME.md) | Provisioning, recovery and cutover in the intended deployment. |
| Native execution and reconciliation | Nautilus Sandbox and signed fixtures cover Demo and Testnet orders and cancellations, Testnet strategy execution, and the separate Mainnet entry, reduction and emergency authorization paths. Database lease loss and original receipt recovery were exercised. [Testnet evidence](BUILD_REPORT_POSTGRESQL_TESTNET_OWNER.md) · [Demo evidence](BUILD_REPORT_POSTGRESQL_DEMO_OWNER.md) · [Mainnet evidence](BUILD_REPORT_POSTGRESQL_MAINNET_OWNER.md) | Signed exchange acceptance with a scoped account and credentials. Real Mainnet actions require separate authorization. |
| Runtime monitoring and recovery | Loopback OTLP verified resource and latency metrics, native ownership, reject and risk counts, and the strategy request phase in service fixtures. The opt-in DSH scheduler uses a local Profile lease with a durable dispatch checkpoint. Competing Host processes verified crash takeover, and the built Host resolved a persisted original request through the Python paper service. [Scheduler recovery](BUILD_REPORT_AI_SCHEDULER_RECOVERY.md) · [Operator telemetry](BUILD_REPORT_OPERATOR_TELEMETRY.md) · [Strategy telemetry](BUILD_REPORT_NATIVE_STRATEGY_TELEMETRY.md) | Collector and supervisor acceptance for the intended private owners and research deployment. |
| Isolated research and model validation | The packed operator launcher exercised filesystem and network isolation, time limits, and container cleanup. The DSH research and background suites exercised real model turns. A scoped model froze strategy parameters, measured a disjoint public Testnet archive and preserved a public-quote simulated fill. The pinned offline replay reproduced that evidence. A disposable approval rehearsal retained the exact candidate and abstained on its negative OOS score. The native Testnet Sandbox exercised scoped approval, a granted simulated fill and restoration of the prior version. An opt-in scheduled study recovered its degradation trigger across restarts and compared a candidate with the frozen model on 47 independent public Testnet samples. [Scheduled model evolution](BUILD_REPORT_SCHEDULED_MODEL_EVOLUTION.md) · [Sandbox verification](BUILD_REPORT_ALGORITHM_SANDBOX_LIFECYCLE.md) · [Research model evaluation](BUILD_REPORT_DSH_RESEARCH_MODEL_EVAL.md) · [Background model evaluation](BUILD_REPORT_DSH_BACKGROUND_MODEL_EVAL.md) · [Continuous synthetic paper verification](BUILD_REPORT_CONTINUOUS_SYNTHETIC_PAPER.md) · [Independent candidate validation](BUILD_REPORT_STRATEGY_CANDIDATE_VALIDATION.md) · [Candidate paper verification](BUILD_REPORT_STRATEGY_CANDIDATE_PAPER_TRIAL.md) · [Scoped approval and rollback](BUILD_REPORT_FROZEN_CANDIDATE_APPROVAL.md) | Acceptance on the intended deployed route and continuing strategy evolution under the operator's policy. |
| Workspace verification and publication | The full local gate completed with 841 Python passes and the compiled Host process probes enabled. All 35 opt-in cases in the GitHub Actions PostgreSQL matrix passed in the earlier isolated PostgreSQL 17.12 verification. SBOMs, dependency audits and secret scanning have dated receipts. [Full local gate](BUILD_REPORT_BYBIT_OWNER_LAUNCHER.md) · [PostgreSQL runtime verification](BUILD_REPORT_POSTGRESQL_RESEARCH_RUNTIME.md) | Hosted CI for the current worktree and final release, commit and push. |

## Earlier capability snapshot

| Area | Evidence | Status |
|---|---|---|
| Dashboard boundary | `apps/dsh-plugin/src/client-market-view.ts`, `test/render.ts`, `test/integration.ts` | **Implemented**. Symbol, category and interval controls change the displayed chart request only. They do not enter the AI candidate universe or simulated decision parameters. |
| Dynamic AI universe | `apps/dsh-plugin/src/lib/ai-universe.ts`, `test/ai-universe.ts` | **Implemented for the plugin slice**. Bybit instrument pages and ticker data are joined, filtered by trading status, USDT/category, quantity and price rules, turnover and spread, then bounded and ranked. Discovery failure fails closed. |
| Background AI loop | `apps/dsh-plugin/src/lib/ai-scheduler.ts`, `src/lib/paper-ai-cycle.ts`, `src/host-tools-ai.ts`, process harness | **Implemented as opt-in internal-paper/testnet research with different execution paths**. Each wake-up has one bounded DSH Agent turn. Internal paper calls the authenticated Python fixture/cycle API and records its durable receipt; the packaged process harness verifies a synthetic fill through Host tools. Testnet still records only to the local simulated journal. Host scheduler ownership/leases are in memory, and independent prompt/model evaluation remains open. |
| Native internal paper | `python/apps/quant-engine/src/quant_engine/paper_admission.py`, `paper_cycle_service.py`, `paper_bootstrap.py`, `quant-execution` tests | **Implemented and process-tested for synthetic fixtures**. The service provisions a credential-free fixture registry, runs selector → portfolio planner → independent risk → durable admission → isolated native synthetic OMS, and protects uncertain/restart states. This does not use live exchange prices or prove profitability. |
| Bybit Testnet execution | `python/packages/quant-execution/src/quant_execution/bybit_http_provider.py`, `bybit_preflight.py`, `bybit_account.py` | **Offline boundary only; execution not implemented**. The provider is deliberately GET-only and preflight returns `order_submission_allowed=False`. `bybit_account.py` validates an opaque host profile and builds explicit Testnet + Linear Nautilus config objects from in-memory credential material, but does not create clients or connect. `bybit_trade` returns `execution_authority_unavailable` before any exchange request when `dryRun:false`. No Testnet order was sent. |
| Mainnet OAuth | `apps/dsh-plugin/src/lib/bybit-oauth.ts`, `test/oauth.ts`, README receipt | **Read/account setup only**. Mainnet PKCE endpoints and environment-scoped credential storage are implemented and the recorded account-list request succeeded with an empty list. Mainnet trading remains disabled; no production order was sent. |
| DSH Bundle packaging and lifecycle | `apps/dsh-plugin/package.json`, `cordis.patch.yml`, `tsdown.config.ts`, `scripts/check-bundle.ts`, and `sdd/reports/PLUGIN_MANAGER_LIFECYCLE_2026-11-17.md` | **Packaged and CLI lifecycle-tested with limits**. The current 1.4.5 tarball passes the Bundle check and installs/removes in a disposable profile using DSH CLI 0.2.2-rc.5; synthetic credential/token/state fixture hashes outside the package tree were unchanged. Earlier CLI receipt upgraded 1.4.5→1.4.6 via a loopback registry. Direct Host `plugin_manager.install_bundle`/`updateBundle` activation, rollback, current-source version upgrade, and active Host state preservation remain unverified; no public-registry package is claimed. |
| GitHub strategy frameworks | `docs/research/github-repository-audit.md`, `python/packages/quant-strategies`, `sdd/reports/BUILD_REPORT_STRATEGY_FAMILIES.md` | **Not wholesale integrated**. The repository contains independent, tested research implementations (SMA/EMA cross, Donchian, ADX trend, momentum, Bollinger/Z-score/RSI reversion, ATR breakout, funding carry and a small Alpha158 subset). The audited TradingAgents, RD-Agent, FreqAI, VectorBT, FinRL, ElegantRL and Hummingbot repositories are references only. |
| Full autonomous quant platform | DEFINE AT-010–031 and architecture §§1–26 | **Partial**. The internal-paper Host path now invokes fixture-bound strategy selection, portfolio planning and independent risk, and has a fake-Agent process receipt. This closes neither actual model-quality evaluation nor durable Host scheduler recovery. Bybit Testnet order writes, full exchange/account/order reconciliation, live Nautilus Bybit authority, research/evolution lifecycle and remaining architecture acceptance are open. |

## Verification receipts

The following commands were executed in this workspace on 2026-11-19:

| Command | Exit | Result |
|---|---:|---|
| `pnpm run verify` | 0 | TS build, lint, strict typecheck, tests, bundle check, OpenAPI drift check, SDK tests and tooling checks passed. |
| `pnpm run python:lint` | 0 | Ruff check and format check passed. |
| `pnpm run python:typecheck` | 0 | Pyright reported 0 errors, warnings or informations. |
| `pnpm run python:test` | 0 | 405 tests passed; 11 upstream/deprecation warnings. |
| `pnpm run security:deps` | 0 | npm audit and pip-audit reported no known high/critical vulnerabilities; editable distributions were skipped by pip-audit. |
| `gitleaks dir --redact --no-banner` | 0 | No leaks found across the worktree. |
| `pnpm run sbom` | 0 | CycloneDX SBOM written with 200 npm components; Python SBOM is tracked from the locked workspace. |
| `nx show projects` | 0 | 8 Nx projects discovered, including `quant-engine`, `quant-strategies`, `quant-execution`, `quant-data`, risk, contracts, SDK and DSH plugin. |

## Acceptance boundary at the original audit

The project is not ready to claim unattended Bybit Testnet trading. Internal-paper now has a synthetic Host-to-Python process receipt, but the Bybit provider is still read-only. A safe execution slice must add the architecture-mandated Nautilus Testnet adapter behind engine admission and prove, with Testnet-only credentials and fixtures, account identity, balance, instrument constraints, idempotent command recovery, order/position reconciliation, stale-data protection, emergency stop and restart behavior. The adapter must remain unavailable by default and Mainnet must remain separately locked.

The current implementation is therefore suitable for dashboard observation, dynamic AI market research and internal paper testing. It is not evidence of profitability, exchange execution, or a production autonomous trader.

## 2026-11-20 portfolio boundary update

The workspace now contains `python/packages/quant-portfolio`, a pure target
allocation planner, and `quant_engine.portfolio.selection_to_proposal`, a
selector-to-proposal adapter. They carry strategy confidence and evaluation
evidence into bounded target exposures, preserve omitted positions, record
abstentions, cap gross exposure and turnover, and split sign reversals into
reduce/recheck/increase phases. They do not access credentials, account state,
the exchange or an order API. The long-running AI scheduler does not yet invoke
this adapter, so this update does not change the **Partial** autonomous-trading
status above.

Fresh verification on 2026-11-20: `pnpm run verify`, `pnpm run python:lint`,
`pnpm run python:typecheck`, `pnpm run python:test` (424 passed, 11 warnings),
`pnpm run security:deps`, `pnpm run sbom`, Python SBOM generation through
`quant-data:sbom`, `gitleaks dir --redact --no-banner`, `pnpm exec nx show
projects`, `pnpm exec nx graph --file=/tmp/bybit-quant-nx-graph.json`, and
`git diff --check` all exited 0. Nx discovers the package and the dependency
graph contains `quant-engine → quant-portfolio`.

## 2026-11-20 continuation verification and workspace hygiene

An independent rerun in the current worktree recorded these receipts:

| Command | Exit | Result |
|---|---:|---|
| `CI=1 NX_DAEMON=false pnpm run verify` | 0 | Workspace build, lint, typechecks, DSH tests, bundle/API checks and tooling checks passed. |
| `pnpm run python:lint` | 0 | Ruff passed; 96 Python files were already formatted. |
| `pnpm run python:typecheck` | 0 | Pyright reported 0 errors, warnings or informations. |
| `pnpm run python:test` | 0 | 424 passed; 11 upstream/deprecation warnings. |
| `pnpm run security:deps` | 0 | No known npm vulnerabilities; pip-audit skipped six local editable distributions. |
| `pnpm run sbom` | 0 | CycloneDX npm SBOM written with 200 components. |
| `pnpm exec nx run quant-data:sbom` | 0 | Python SBOM target succeeded. |
| `gitleaks dir --redact --no-banner` | 0 | No leaks in approximately 31.14 MB scanned. |
| `pnpm exec nx show projects` | 0 | Nine projects discovered. |
| `pnpm exec nx graph --file=/tmp/bybit-quant-nx-graph.json` | 0 | Graph includes `quant-engine` edges to `quant-data`, `quant-risk`, `quant-execution`, `quant-portfolio`, and `quant-strategies`. |
| `git diff --check` | 0 | No whitespace errors in tracked changes. |

The first ad-hoc graph reader looked for `dependencies` at the JSON root and
exited 1; the Nx artifact stores it under `graph.dependencies`. The corrected
read succeeded and confirmed the edges listed above. This was a report-reader
assumption, not a failed Nx graph task.

The worktree also contains untracked root-level `agent.ts` (751 lines) and
`index.ts` (838 lines). They import missing root siblings such as `inbox.ts`,
`runtime-context.ts`, and `constants.ts`, and no active workspace manifest or
Nx project references them. They do not belong to the DSH Bundle paths reviewed
here and exceed the repository's 500-line source limit. They were left intact
because their ownership is unclear; do not include them in a Bundle release
without resolving that provenance and restoring the required project boundary.

## 2026-11-20 Chrome visual check — reconciled

An earlier read-only Chrome pass found Bybit's public AI-agent integration
guide rather than a local dashboard preview. A later read-only inspection of
the active DSH panel is recorded in
`sdd/reports/UX_REVIEW_DSH_BYBIT_UI_2026-11-19.md` and supersedes that earlier
observation: the panel displayed the Testnet/write-unavailable boundary,
unknown account and engine readiness, the default-off scheduler state, and
the AI candidate summary. It also described symbol, market and interval as
chart-only filters and stated that the AI independently chooses eligible
instruments and decision parameters. No trade or account control was activated.

The screenshot's original labels (`交易对`, `市场`, `周期`) were ambiguous. The
current worktree labels them `图表币种`, `图表市场`, and `图表 K 线周期`, under
`行情查看（仅展示）`, and explains that AI independently selects symbols,
direction, size, exits and holding horizon. SSR and integration tests cover
that display/decision boundary and verify dashboard filters do not alter the AI
candidate universe. The manual inspection still does not prove exchange writes,
account/order reconciliation, process recovery, or unattended trading
readiness; those remain unimplemented or unverified as listed above.

Follow-up copy refinement: the chart interval is explicitly labeled
`图表 K 线周期` so it is not confused with the AI decision's holding horizon.
The Chinese display card is titled `行情查看（仅展示）` and names the AI-owned
choices (whether to trade, symbol, direction, size, exits and holding horizon).
`CI=1 NX_DAEMON=false pnpm exec nx run @bybit-quant/dsh-plugin:build`,
`CI=1 NX_DAEMON=false pnpm exec nx run @bybit-quant/dsh-plugin:test:unit`,
`CI=1 NX_DAEMON=false pnpm exec nx run @bybit-quant/dsh-plugin:typecheck:tests`,
and `git diff --check` all exited 0 after this copy change. This source change
is not yet a new Plugin Manager installation receipt.

## 2026-11-20 current-source Bundle and workspace verification

The installed DSH CLI path was rechecked and reported `0.2.2-rc.5`. The current
`@bybit-quant/dsh-plugin@1.4.5` package passed `pnpm exec nx run
@bybit-quant/dsh-plugin:bundle:check` and packed successfully. The packed
tarball contained the Host/Client entries, `cordis.patch.yml`, package metadata,
locales, docs, and bundle scripts. In an isolated `DSH_HOME`, the official CLI
installed and removed both the local source and the packed tarball. A separate
packed install/remove run kept the SHA-256 hashes of synthetic environment-
scoped credential, token, and state/history files unchanged. An initial remove
attempt without the `DSH_HOME` environment was refused because the default
profile had no such dependency; read-only checks showed no default-profile
change, and the corrected command explicitly targeted the disposable profile.

Fresh receipts after adding the lifecycle report:

| Command | Exit | Result |
|---|---:|---|
| `CI=1 NX_DAEMON=false pnpm run verify` | 0 | Workspace build, lint, typechecks, DSH tests, Bundle/API checks and tooling checks passed. |
| `pnpm run python:lint` | 0 | Ruff passed; 96 files already formatted. |
| `pnpm run python:typecheck` | 0 | Pyright reported 0 errors, warnings or informations. |
| `pnpm run python:test` | 0 | 424 passed; 11 upstream/deprecation warnings. |
| `pnpm run security:deps` | 0 | No known npm vulnerabilities; pip-audit skipped six editable local distributions. |
| `pnpm run sbom` | 0 | CycloneDX npm SBOM generated with 200 components. |
| `pnpm exec nx run quant-data:sbom` | 0 | Python SBOM target succeeded. |
| `gitleaks dir --redact --no-banner --ignore-gitleaks-allow .` | 0 | No leaks in approximately 31.42 MB scanned. |
| `pnpm exec nx show projects` | 0 | Nine Nx projects discovered. |
| `git diff --check` | 0 | No whitespace errors. |

## 2026-11-22 offline native order-mapper boundary

Manifest item 7 now has a pure `bybit_order_mapper.py` boundary. It accepts a
`CommandRecord` only when its state is `READY` and its canonical fingerprint
matches the command. It then requires the exact `BYBIT` catalog instrument and
command symbol, uses the ledger-owned deterministic `native_client_order_id`,
and constructs a Nautilus `MarketOrder` or `LimitOrder` with GTC and
reduce-only fields. Quantity and price are checked against instrument
increments and min/max precision before conversion; any value that Nautilus
would round is rejected. UI symbols, caller venue IDs and arbitrary client IDs
are not accepted, and the mapper performs no exchange IO.

This closes only the offline mapping part of item 7. The live Nautilus data / execution
factories, private events, account checks, reconciliation, engine admission and
restart recovery remain absent. No Testnet or Mainnet order was sent.

Latest receipts:

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest python/packages/quant-execution/tests/test_bybit_order_mapper.py -q` | 0 | 10 passed; all fixtures are offline. |
| `uv run --project python --locked ruff check python/packages/quant-execution/src/quant_execution/bybit_order_mapper.py python/packages/quant-execution/tests/test_bybit_order_mapper.py` | 0 | All checks passed. |
| `uv run --project python --locked pyright python/packages/quant-execution/src/quant_execution/bybit_order_mapper.py python/packages/quant-execution/tests/test_bybit_order_mapper.py` | 0 | 0 errors, warnings or informations. |
| `uv run --project python --locked pytest python/packages/quant-execution/tests -q` | 0 | 108 passed; 10 existing Pandas warnings. |
| `CI=1 NX_DAEMON=false pnpm run python:test` | 0 | 536 passed; 11 upstream/deprecation/simulation warnings. |
| `git diff --check` | 0 | No whitespace errors. |

The execution package now declares its workspace dependency on
`bybit-quant-data`; `python/uv.lock` records the edge. This is packaging
metadata and does not enable live execution.

## 2026-11-22 account-config typed API correction and verification

The initial focused typecheck found that Nautilus 1.231.0 publishes the
`BybitEnvironment` and `BybitProductType` type definitions from
`nautilus_trader.core.nautilus_pyo3`; the adapter config module only re-exports
them at runtime. `bybit_account.py` and its tests now import the typed public
location. This is a type-boundary correction only and does not widen the
environment, product category or runtime authority. Non-string profile and UID
inputs are also rejected with stable `ValueError` responses at the module
boundary.

The focused account tests still pass (5), the module and tests pass Ruff and
Pyright, and the full Python suite now passes 528 tests with 11 existing
warnings. Nx package targets `quant-execution:build`, `:test`, `:typecheck`,
and `:lint` each exited 0. These checks verify packaging and static boundaries;
they do not create a Nautilus client, connect to Bybit, or prove exchange
identity/reconciliation. Testnet writes and all Mainnet writes remain disabled.
The root Verify Gate also exited 0 after this addition, and
`gitleaks dir --no-banner --redact .` scanned approximately 40.53 MB with no
leaks found. No SBOM dependency input changed in this typed-import correction.

## 2026-11-22 fixture expiry precision correction

The first remote process harness run exposed a real cross-language boundary
bug: Python keeps Unix nanosecond timestamps as exact integers, while the Host
receives the JSON value as a JavaScript `number`. At current epoch values this
can round `expires_at_ns` upward, so a request copied directly from the fixture
could be rejected as `request_expires_after_fixture` even though both sides
started from the same snapshot.

`apps/dsh-plugin/src/lib/paper-ai-cycle.ts` now derives the request deadline
slightly before the service-owned fixture deadline (with a one-microsecond
margin and an observed-time lower bound). This keeps the request inside the
Python window without changing the fixture's authoritative expiry. The unit
contract asserts that the deadline remains after observation and before fixture
expiry.

Receipts:

| Command | Exit | Result |
|---|---:|---|
| `pnpm --dir apps/dsh-plugin run verify` | 0 | Build, strict typechecks, unit suites and Bundle checks passed; five existing lint warnings remain. |
| `pnpm --dir apps/dsh-plugin run test:paper-process` (three consecutive runs) | 0 | Real Host/Python internal-paper cycle completed with terminal fill, recovery, child cleanup and protected restart on every run. |

No Testnet/Mainnet request was made. Overall product status remains
**INCOMPLETE/PARTIAL** because exchange execution, complete reconciliation,
durable scheduler lease/restart recovery and independent prompt/model
evaluation are still open gates.

Remote CI receipt for commit `174d05f693daf40fb3c32bfb5d91318bacf8ea79`:
workflow run `45000024503` completed successfully. The blocking Nx,
TypeScript, Python, Bundle and security job passed, including the previously
failing native internal-paper process step; the non-blocking Testnet smoke also
passed without exchange mutation.

## 2026-11-22 Bundle upgrade and legacy-paper boundary correction

The checked-in disposable lifecycle smoke now exercises the full local CLI
sequence `install → upgrade → remove`. It packs the current `1.4.5` Bundle,
creates a temporary `1.4.6` archive without changing the tracked package
version, installs both through the official DSH CLI in a temporary `DSH_HOME`,
and verifies the selected Bundle and installed version after each mutation.
Synthetic credential, strategy-config and paper-history sentinel hashes remain
unchanged; no exchange request is made.

Receipt:

```text
pnpm --dir apps/dsh-plugin run bundle:lifecycle  # exit 0
{"ok":true,"dshVersion":"0.2.2-rc.5","package":"@bybit-quant/dsh-plugin",
 "lifecycle":["install","upgrade","remove"],
 "versions":{"installed":"1.4.5","upgraded":"1.4.6"},
 "selectedAfterInstall":true,"selectedAfterUpgrade":true,
 "selectedAfterUninstall":false,"statePreserved":true,
 "exchangeRequests":0,"dshHome":"<temporary>"}
```

This is evidence for the official CLI package-manager path in an isolated
profile. It does not prove the in-process Host `plugin_manager.install_bundle`
or `updateBundle` activation method, rollback after a failed upgrade, or
active-profile preservation. Managed Harness profile files were not edited.

The old `quant_submit_paper_order` tool remains only as a compatibility seam
for a fixed synthetic BTCUSDT LIMIT command. Its description now labels it as
legacy, explicitly separates it from the autonomous AI path, and points the
model to `quant_brief` plus `quant_decide_background` for AI-selected symbols.
The background loop allow-list excludes this tool, so the dashboard and
unattended AI path cannot use a fixed-symbol direct command. The fixed tool is
still synthetic and does not grant Testnet/Mainnet authority.

The focused checks after this correction were `pnpm --dir apps/dsh-plugin run
typecheck:tests` (exit 0), `pnpm --dir apps/dsh-plugin run bundle:lifecycle`
(exit 0), `pnpm --dir apps/dsh-plugin run verify` (exit 0; build, lint,
strict source/test typechecks, unit suites and Bundle scan), and `git diff
--check` (exit 0). Product status remains **INCOMPLETE/PARTIAL** because
Testnet writes, exchange reconciliation, independent prompt evaluation, and
durable unattended recovery are still open.

The current source has a successful CLI package install/remove receipt and
synthetic outside-tree state-preservation smoke. This remains weaker than a
Host `plugin_manager.install_bundle`/`updateBundle` invocation with actual Host
activation, rollback and upgrade-state assertions. Testnet order submission is
still unavailable and no test or Mainnet orders were sent. The entire product
and the architecture brief's autonomous exchange-trading acceptance remain
**PARTIAL**.

## 2026-11-20 AI scheduler lifecycle hardening

The scheduler now uses the v4 lifecycle contract in
`apps/dsh-plugin/src/prompts/bybit-quant/LOOP_SPEC-v4.md`. Its default 120-second
monotonic deadline begins before `agents.create()` and covers creation plus
`whenIdle()`. Timed-out creation is aborted; a late handle is cancelled and
cleaned before backoff resumes. Idle/disposal waits are bounded, and uncertain
cleanup clears the timer and blocks future cycles so Agents cannot overlap.
Unload also has a bounded cleanup wait. The active decision prompt remains v3;
this change adds no exchange or account authority.

Fresh receipts: `pnpm --dir apps/dsh-plugin run verify` exit 0,
`CI=1 NX_DAEMON=false pnpm run verify` exit 0, and `git diff --check` exit 0.
The scheduler source is 500 lines and its test is 356 lines. Fake-Agent tests
cover the shared deadline, timeout cancellation, late-handle cleanup,
no-overlap blocking and bounded unload. A real DSH Host lifecycle test is still
needed to prove that cancellation terminates underlying work; until that and
the independent prompt evaluation are available, the background loop is
**implemented as opt-in simulated research**, and the full autonomous quant
platform remains **PARTIAL/BLOCKED**.

## 2026-11-20 simulated decision journal concurrency guard

`apps/dsh-plugin/src/lib/ai-decision-writer.ts` now performs an optimistic
compare-and-swap check inside the synchronous simulated-store mutation. A
decision evaluated against an older AI track is rejected with
`ai_track_changed_during_decision`; it cannot overwrite the newer track or
commit a cycle receipt. If persistence throws after the in-memory replacement,
rollback is conditional on the store still containing that attempted
replacement, so a concurrent newer state is preserved. Successful persistence
still precedes receipt acknowledgement.

`apps/dsh-plugin/test/ai-decision-writer.ts` covers five checks: failed write
without receipt, failed write with a newer concurrent state, stale decision
rejection, successful write/receipt ordering, and a sequential successful
write followed by a stale write based on the old snapshot. The final
`pnpm --dir apps/dsh-plugin run verify` exited 0 after correcting one lint-only
unused-local failure found during rerun. This is a consistency improvement for
the local simulated journal only. It does not add database transactions,
exchange order idempotency, Nautilus execution, account/order reconciliation,
or unattended Testnet trading authority; the autonomous platform status stays
**PARTIAL/BLOCKED**.

Independent source review found no blocking defect in the concrete `createStore`
implementation and confirmed compare-before-write, conditional rollback and
store-write-before-receipt ordering. It identified the sequential
first-success/second-stale scenario as a low-priority test gap; the fifth test
now closes that gap. Custom Store implementations that clone reads or persist
partially before raising are outside the current concrete store contract and
remain an interface limitation rather than an observed production defect.

Final workspace gate after this change: `pnpm --dir apps/dsh-plugin run verify`
and `CI=1 NX_DAEMON=false pnpm run verify` both exited 0 on 2026-11-20;
the latter reran the changed DSH unit-test target rather than relying on its
Nx cache. `git diff --check` exited 0, and a trailing-whitespace scan across
the new concurrency source, test and report files found no matches.

## 2026-11-20 view-only chart suggestion correction

The dashboard follow-up now derives chart symbol suggestions exclusively from
the current AI-discovered candidate pool. A `fresh` pool is shown as a
convenience for inspecting current market data; stale, absent, empty, or failed
discovery produces no suggestions. The previous fixed starter symbols were
removed, and the panel copy states that chart symbol, market, and interval
controls affect presentation only. Render tests cover fresh and stale pools and
assert that no static starter symbol is reintroduced. The plugin Verify Gate
exited 0 after this change. This remains a UI/decision-boundary receipt and
does not establish strategy selection in the background loop or any exchange
execution capability.

## 2026-11-20 AI decision and Python research integration boundary

The dashboard's chart symbol, market, and interval controls remain display-only.
The DSH AI loop reads the fresh eligible universe, chooses whether to abstain
and which eligible symbol(s) to assess, then writes only a simulated decision
through the local journal. A detailed brief can request bounded,
read-only `strategyEvidence` from the Python engine for a symbol the AI has
already selected. That evidence is labeled `research_only` and
`deployment_eligible=false`; it is context for the AI, not a strategy choice,
portfolio target, risk approval, or order instruction.

The Python `strategy_selector` and portfolio planner are implemented and
unit-tested, but the DSH background loop does not call either one. The
Nautilus internal-paper session is another separate capability; it is not
driven by the AI journal or selector. Therefore the product does not yet have a
single AI-to-strategy-to-risk-to-Nautilus pipeline. Bybit exchange submission,
full reconciliation and restart recovery remain unavailable, and no order was
sent in this verification.

For the reviewed DSH/Python decision boundary, the software-design quick check
is **7.5/10** (6 of 8 diagnostics pass). Two diagnostics remain open:

- **Can the implementation change without affecting callers?** This has not
  been proven for strategy selection and portfolio allocation because the DSH
  background loop has no consumer for those APIs. Close this with a typed
  integration boundary and process-level compatibility tests.
- **Does each module own a clear design decision?** No component currently owns
  the AI-to-strategy-to-allocation lifecycle; AI symbol choice, research
  evidence, portfolio planning and native simulation are separate capabilities.
  Define one orchestrator contract without moving long-running work into a DSH
  Tool invocation, then verify its failure and recovery behavior.

Reaching 10/10 requires process-level tests for fresh/stale evidence,
abstention, allocation, risk rejection and recovery. This is a future SDD
design/build slice, not an inference from the currently passing unit tests.

Fresh verification on 2026-11-20:

| Command | Exit | Result |
|---|---:|---|
| `CI=1 NX_DAEMON=false pnpm run verify` | 0 | DSH build, lint, source/test typechecks, unit tests, Bundle check, SDK generation/API tests and tooling tests passed; the changed DSH unit-test target ran uncached. |
| `pnpm run python:lint` | 0 | Ruff passed; 98 Python files already formatted. |
| `pnpm run python:typecheck` | 0 | Pyright reported 0 errors, warnings or informations. |
| `pnpm run python:test` | 0 | 438 passed; 11 upstream/deprecation warnings. |
| `pnpm run security:deps` | 0 | No known npm vulnerabilities; `pip-audit` skipped six editable workspace distributions. |
| `pnpm run sbom` | 0 | CycloneDX SBOM generated with 200 npm components. |
| `pnpm exec nx run quant-data:sbom` | 0 | Python SBOM target succeeded. |
| `gitleaks dir --redact --no-banner --ignore-gitleaks-allow .` | 0 | Scanned approximately 32.86 MB; no leaks found. |
| `pnpm exec nx show projects` | 0 | Nine Nx projects discovered. |
| `pnpm exec nx graph --file=/tmp/bybit-quant-nx-graph-current.json` | 0 | Current project graph generated. |
| `git diff --check` | 0 | No whitespace errors. |

These receipts establish workspace checks and local simulation/research
boundaries only. Full autonomous quant trading against either Testnet or
Mainnet remains **PARTIAL/BLOCKED**.

## 2026-11-21 AI-to-synthetic-paper follow-up audit

The offline Python `internal_paper` path now has integration-test evidence for
fixture-backed strategy selection, portfolio planning, independent risk
evaluation, durable receipt/admission, and routing into the matching isolated
native synthetic OMS. The current Build report records the Python Verify Gate
(`pnpm run python:test`, exit 0, 499 passed) and focused cycle/API/admission
coverage. This is synthetic-paper evidence only.

The DSH unattended path remains disconnected: the active
`background-loop-v4.ts` writes decisions to the local simulated journal;
`apps/dsh-plugin/src/lib/engine.ts` does not call
`POST /api/v1/trading/ai-cycles`; and the Python fixture registry is injected
for tests/service assembly rather than configured for unattended deployment.
Therefore DSH end-to-end unattended trading remains **PARTIAL**. The audited
GitHub algorithm repositories are references; only a research subset of
algorithm families is implemented locally, and this is not wholesale
integration of those repositories.

No Testnet or Mainnet execution readiness is claimed. The Bybit execution
provider/preflight remains GET-only with `order_submission_allowed=False`;
no real order was submitted during this audit or its cited synthetic-paper
verification.

Fresh evidence recorded in `sdd/reports/BUILD_REPORT_AI_TO_SYNTHETIC_PAPER.md`:

| Command / evidence | Result | Scope |
|---|---|---|
| `pnpm run python:test` | Exit 0; 499 passed, 11 deprecation warnings | Offline Python tests including the synthetic-paper integration; no exchange order. |
| `CI=1 NX_DAEMON=false pnpm run verify` | Exit 0 | Workspace and DSH checks; does not connect the DSH journal to the Python cycle endpoint. |
| Source boundary review: `background-loop-v4.ts`, `engine.ts`, Python fixture registry provisioning | DSH journal write remains local; no AI-cycle POST; no unattended registry provisioning found | DSH end-to-end path remains partial. |
| Testnet/Mainnet order activity | Not run; no real order submitted | No execution-readiness claim. |

## 2026-11-21 analysis-first UI and scheduler-scope drift

The supplied screenshot placed engine, native-paper and run-boundary cards
ahead of the chart and profit analysis. The DSH panel source now puts market,
chart, paper/backtest and AI PnL views first, with operational diagnostics in a
default-collapsed “System and runtime status” disclosure. The environment,
API-key-presence and unavailable-write badges stay visible at the top. This is
a presentation-order change only; AI candidate selection and decision inputs
are unchanged. `pnpm --dir apps/dsh-plugin run verify` exited 0, including the
SSR assertion that market view precedes readiness diagnostics. The active
Bundle was not reinstalled for this change, so live discovery and accessibility
of the collapsed section remain unverified.

The parent product Define permits guarded unattended Testnet testing; the
separate synthetic-paper Define limits its own integrated cycle to literal
`internal_paper`. The general DSH scheduler accepts both environments, but its
Testnet branch is only a market-backed simulated-journal path: `engine.ts` is
read-only, the DSH loop does not call `POST /api/v1/trading/ai-cycles`, and the
Python fixture registry is not provisioned for an unattended service. This is
a scoped synthetic-paper design/implementation mismatch, not a contradiction
in the parent Testnet requirement and not evidence that the internal-paper
Host-to-Python cycle is complete. Keep the product status **PARTIAL**; the
internal-paper adapter/provisioning and the separate Testnet execution path
still require their own integration and safety acceptance.

### 2026-11-21 active Harness layout follow-up

The read-only active-Harness accessibility-tree/screenshot review found the
installed panel still places engine, native-paper and runtime-boundary
diagnostics before market and analysis content. The analysis-first,
default-collapsed layout is present in the workspace source and passed the
plugin Verify Gate, but that layout change has not been activated in the
current Bundle. No scheduler was started and no account or order action was
performed. See the matching UX receipt in
`sdd/reports/UX_REVIEW_DSH_BYBIT_UI_2026-11-19.md`.

The fresh plugin Verify Gate on 2026-11-21 exited 0. It covers the changed UI
ordering and existing plugin checks only; no exchange order, account action or
live scheduler cycle was executed.

## 2026-11-21 continuation verification and active-path boundary

The current workspace removes the fixed starter-symbol suggestions from the
chart controls. Suggestions now come only from a fresh AI-discovered candidate
pool; stale, empty, absent or failed discovery shows no candidates. The chart
symbol/market/interval remain view-only and do not enter the AI decision
request. This improves the dashboard's information boundary, but the DSH
background loop still has no call to the Python paper-cycle API.

The runtime-path review confirmed that `create_paper_app` enables fixture and
AI-cycle routes only when a `SyntheticFixtureRegistry` is explicitly injected.
`paper_bootstrap.py` still builds `synthetic_config` without a registry. The
DSH's `engine.ts` remains read-only for health, market and strategy evidence;
the separate `engine-paper.ts` facade now has typed fixture, AI-cycle and
same-request receipt methods, but `host-tools-ai.ts` does not call them. The
tested Python selector → portfolio → risk → synthetic OMS behavior and DSH
local simulated-decision journal therefore remain separate. Runtime fixture
provisioning and the Host AI-cycle caller are still open SDD drift; do not
describe the current DSH loop as end-to-end autonomous paper trading.

Fresh continuation receipts on 2026-11-21:

| Command | Exit | Result |
|---|---:|---|
| `CI=1 NX_DAEMON=false pnpm run verify` | 0 | DSH unit tests, Bundle check, API generation check and tooling checks passed; five Nx tasks were cache hits. This gate does not make an exchange request. |
| `pnpm run python:test` | 0 | 499 passed; 11 Starlette/Pandas deprecation warnings. |
| `pnpm run python:lint` | 0 | Ruff check/format passed; 110 files already formatted. |
| `pnpm run python:typecheck` | 0 | Pyright reported 0 errors, warnings or informations. |
| `gitleaks dir --redact --no-banner --ignore-gitleaks-allow .` | 0 | Scanned approximately 35.73 MB; no leaks found. |
| `git diff --check` | 0 | No whitespace errors. |

The active Harness observation remains the earlier read-only receipt: its
installed panel still had diagnostics ahead of analysis, while the
analysis-first layout and fresh-pool chart suggestions are verified in the
worktree only. No Bundle update, account action, scheduler cycle or order was
performed in this continuation. GitHub framework repositories remain research
references; the implemented strategies are a local research subset, not those
repositories integrated as a whole. Testnet exchange writes are unavailable
and Mainnet remains disabled. Product status remains **PARTIAL**.

## 2026-11-21 active Bundle restart receipt

According to the handoff receipt, the DSH plugin was re-enabled through the
official Harness Plugin Manager and Harness was restarted. A fresh
accessibility-tree inspection of the active window now confirms the workspace
layout change is active: market data, paper ledger, backtest and AI simulated
PnL appear before the default-collapsed system/runtime diagnostics. The active
panel labels chart symbol, market and candle interval as display-only and
states that AI independently chooses whether to trade, symbol, direction,
size, exits and holding horizon. The header continues to show Testnet,
exchange writes unavailable and API-key presence; no exchange order or
unattended-live control is exposed.

This receipt supersedes the preceding active-path note that the installed
Bundle still used diagnostic-first ordering. It is limited to installation and
accessibility evidence. No scheduler cycle, account mutation, exchange request,
order, reconciliation or restart-recovery test was run. DSH-to-Python cycle
wiring, Testnet execution authority, and the full unattended quant platform
remain **PARTIAL/BLOCKED**.

## 2026-11-21 Host paper facade verification follow-up

The Host facade now has methods for reading a Python fixture snapshot,
submitting an `internal_paper` AI-cycle request, and querying its receipt by
the same request ID after an uncertain result. A test-only result narrowing
error in `apps/dsh-plugin/test/paper.ts` was fixed by checking the discriminant
before reading the failure code. `pnpm --dir apps/dsh-plugin run verify`
exited 0 on 2026-11-21, including build, lint, source/test typechecks, unit
tests, and the packed Bundle boundary scan; five existing non-blocking lint
warnings remain.

This does not close AT-014: the active AI decision tool still persists to the
local simulated journal and never calls the facade, and the packaged
`paper_bootstrap.py` still does not inject a fixture registry. Prompt/loop
evaluation, Testnet execution authority, order/account reconciliation,
restart recovery, and Mainnet trading remain incomplete. No exchange order
was sent. Overall autonomous quant-trading status remains **PARTIAL**.

## 2026-11-22 deployment provisioning drift and process receipt

The packaged paper entry point now creates a single `builtin-synthetic`
`SyntheticFixtureRegistry` in memory from the canonical `synthetic_config`
fixture and injects it into `create_paper_app` for both capability transport
modes. The helper verifies the internal-paper environment and canonical
BTCUSDT instrument, emits 32 bounded synthetic bars plus approved fixture-only
SMA evidence, and performs no file/network/credential discovery. This closes
the prior deployment gap where fixture and AI-cycle routes returned `503`.

The Design document's earlier “`paper_bootstrap.py` remains unchanged” rule is
therefore a recorded implementation drift, justified by the requirement for a
real process-level unattended-paper boundary. `test_paper_process.py` now
starts the actual CLI, authenticates the fixture snapshot, submits an abstain
AI-cycle request and retrieves the same durable receipt by request ID; an
unauthenticated snapshot remains denied. This is internal-paper evidence only.

Exchange execution authority, Testnet writes, Mainnet access, prompt gate,
scheduler persistence, lease/restart recovery and the DSH background caller
remain incomplete; overall product status stays **PARTIAL**.

## 2026-11-22 internal-paper Host boundary follow-up

The workspace now contains a guarded `internal_paper` decision path in
`host-tools-ai.ts`: `quant_brief` reads the authenticated fixture snapshot,
candidate selection is limited to that snapshot, and the scheduled decision
binds strategy ID/version, evidence digest, signed target exposure, fixture
digest and cycle identity before calling the paper facade. An ambiguous cycle
transport result is resolved only with `cycleRequest` for the original request
ID; no new request is generated. Testnet continues to use the separate local
simulated journal path.

This is a boundary implementation, not proof of unattended service operation.
`paper_bootstrap.py` still constructs `synthetic_config` without injecting a
`SyntheticFixtureRegistry`, so a deployed bootstrap process cannot serve the
fixture/cycle routes. No Host-to-Python process E2E, bundle A/B scheduler run,
restart recovery, or model prompt evaluation was performed. The scheduler
remains default-off; Testnet/Mainnet order authority, reconciliation and
production execution remain unavailable.

Receipts for this follow-up: DSH source/test typechecks and the paper facade
test exited 0; the Python suite exited 0 with 499 passed and 11 deprecation
warnings; `git diff --check` exited 0. Product status remains **PARTIAL**.

## 2026-11-22 uncertain paper receipt boundary

`host-tools-ai.ts` now treats `partially_filled` as uncertain alongside
admitted/accepted/protected/unknown/claimed/selected. The scheduler receipt
status is `uncertain`, which blocks automatic rescheduling and keeps the raw
Python receipt available for same-request reconciliation. This prevents a
possible partial or protected synthetic position from being mistaken for a
simple risk rejection. The panel labels the outcome as uncertain and paused.

The plugin Verify Gate passed after this change. It does not close the larger
gaps: `paper_bootstrap.py` still lacks unattended fixture-registry provisioning,
the DSH→Python process E2E is absent, prompt evaluation and restart/lease
recovery remain open, and Testnet/Mainnet writes remain unavailable.

## 2026-11-22 final verification rerun

| Command | Exit | Result |
|---|---:|---|
| `pnpm --dir apps/dsh-plugin run verify` | 0 | Build, lint, source/test typechecks, unit suites and packed Bundle checks passed; five existing non-blocking lint warnings remain. |
| `pnpm run python:test` | 0 | 499 tests passed; 11 upstream deprecation warnings. |
| `git diff --check` | 0 | No whitespace errors. |

These are offline/local verification receipts. They do not close the missing
fixture-registry bootstrap, Host-to-Python process E2E, prompt evaluation,
restart/lease recovery, Testnet write authority or Mainnet execution gates.
The GitHub strategy repositories remain references; the implementation is a
local research subset.

The same rerun includes a Host guard for non-ambiguous `paper.cycle` failures:
typed local or HTTP denials release the reservation and are not mislabeled as
an uncertain outcome; transport ambiguity still requires same-request recovery
and blocks automatic scheduling. This is a local boundary fix, not process
 E2E evidence.

## 2026-11-22 correction: bootstrap and process receipt are now current

The historical notes above that say `paper_bootstrap.py` does not inject a
fixture registry describe the state before the deployment-provisioning change.
The current source injects the built-in credential-free registry in both
capability-FD and private-broker startup paths. `test_paper_process.py` now
exercises the actual CLI, authenticated fixture retrieval, a bounded long
synthetic cycle and same-request durable receipt recovery; the unauthenticated
fixture request remains denied. Treat the 2026-11-22 deployment-provisioning
receipt as the current state and the earlier notes as historical receipts.

Latest local Verify Gate receipts:

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest python/apps/quant-engine/tests python/packages/quant-data/tests python/packages/quant-execution/tests` | 0 | 396 passed; 11 upstream/deprecation warnings. |
| `pnpm run python:lint` | 0 | Ruff check and format check passed. |
| `pnpm run python:typecheck` | 0 | Pyright reported 0 errors, warnings or informations. |
| `pnpm --dir apps/dsh-plugin run verify` | 0 | Build, lint, source/test typechecks, unit suites and packed Bundle checks passed; five existing non-blocking lint warnings remain. |
| `git diff --check` | 0 | No whitespace errors. |

This correction does not change the product boundary: Testnet/Mainnet order
authority, scheduler prompt evaluation, durable lease/restart recovery and
full unattended DSH execution remain **PARTIAL/BLOCKED**. GitHub strategy
repositories remain references; the implementation is a local research
subset. No exchange order was sent.

## 2026-11-22 final cleanup verification

The scheduler's optional Agent service boundary is isolated in
`ai-agent-services.ts`; the scheduler is 448 handwritten lines and
`paper_admission.py` is 498 lines. The cleanup removed an unused scheduler
import and did not change execution policy. Current gates are green:

- `pnpm --dir apps/dsh-plugin run verify` — exit 0; five existing lint warnings.
- `CI=1 NX_DAEMON=false pnpm run verify` — exit 0; workspace build, lint,
  typechecks, DSH tests, Bundle/API checks and tooling safety checks passed.
- `pnpm run python:test` — exit 0; 500 passed, 11 existing warnings.
- `pnpm run python:typecheck` — exit 0; no errors, warnings or informations.
- `pnpm run python:lint` — exit 0.
- `git diff --check` — exit 0.

These receipts remain offline/local. They do not close prompt evaluation,
background deployment, durable lease/restart recovery, Testnet exchange
writes, reconciliation, or Mainnet execution; product status remains
**PARTIAL/BLOCKED**.

The repository-wide Python gate subsequently covered all workspace packages
and apps: `pnpm run python:test` exited 0 with 500 passed and 11 upstream/
deprecation warnings. `pnpm run security:deps`, `pnpm run sbom`,
`pnpm exec nx run quant-data:sbom`, and
`gitleaks dir --redact --no-banner --ignore-gitleaks-allow .` all exited 0;
the latest secret scan covered approximately 37.01 MB with no leaks. The
root `CI=1 NX_DAEMON=false pnpm run verify` gate also exited 0, including SDK
generation checks, API-client tests and tooling safety checks.

As a complexity-boundary correction, the optional DSH Agent service contract
and runtime validation now live in `apps/dsh-plugin/src/lib/ai-agent-services.ts`;
`ai-scheduler.ts` owns scheduling, receipt and lifecycle policy. This keeps
the scheduler below the repository's 500-line handwritten-source limit while
encapsulating the untrusted service boundary. The plugin Verify Gate passed
after the split.

## 2026-11-22 paper-cycle contract-test completion

The Design manifest's TypeScript contract test is now present at
`apps/dsh-plugin/test/ai-paper-cycle.ts` and is included in the plugin unit
script. It exercises the pure Host helper boundary without network access:
fixture-owned candidate lookup, selector-evidence identity binding, internal-
paper/session and bundle-digest propagation, signed target-exposure/action
consistency, canonical payload hashing, and fail-closed rejection of unknown
symbols, mismatched evidence, invalid direction/exposure pairs and non-finite
values. It does not start the scheduler, contact Python, Bybit, Testnet or
Mainnet, and it does not replace the missing DSH Host-to-Python process E2E.

Receipt: `pnpm --dir apps/dsh-plugin run verify` exited 0 on 2026-11-22. The
new test printed `ai paper cycle: fixture identity, evidence binding, digest,
and fail-closed checks passed`; the existing five non-blocking lint warnings
remain. The background prompt-evaluation gate, durable scheduler lease/restart
recovery, Testnet execution authority and Mainnet writes remain incomplete.

## 2026-11-22 DSH paper process harness rerun

The packaged DSH paper-process harness was rerun after the fixture-registry
bootstrap correction:

```text
pnpm --dir apps/dsh-plugin run test:paper-process  # exit 0
{"result":"ok","environment":"internal_paper","synthetic":true,
 "commands":4,"native_filled":3,"risk_rejected":1,
 "injected_postdispatch_503":true,"actual_fault_submit_posts":1,
 "host_close_survived":true,"native_reaped":true,"listeners_closed":true,
 "restart":"protected","capability_disclosed":false}
```

This proves the isolated DSH Host paper command process boundary, private
capability handling, idempotent request identity, uncertain-result recovery,
native child reaping and protected restart behavior. It remains an
`internal_paper` harness receipt: it does not grant Bybit Testnet/Mainnet
execution authority and does not replace the separate prompt-evaluation,
durable scheduler lease/restart, or full Host-tool-to-Python AI-cycle gate.
## 2026-11-22 reproducible Bundle lifecycle smoke

`apps/dsh-plugin/scripts/plugin-manager-smoke.ts` is now the checked-in,
disposable lifecycle harness. `pnpm --dir apps/dsh-plugin run
bundle:lifecycle` exited 0 with DSH CLI `0.2.2-rc.5`: the packed `1.4.5`
Bundle was installed into a temporary `DSH_HOME`, the disposable profile
selected it, it was removed through the official CLI, and the profile no
longer selected it. Synthetic credential, strategy-config and paper-history
sentinel hashes were unchanged; the receipt reports zero exchange requests.
The script fails with an explicit external blocker when no official CLI is
available and never reads or prints credential contents.

This strengthens reproducibility for CLI install/remove only. It does not
prove Host `plugin_manager` activation, version-to-version upgrade/rollback,
or active-profile state preservation; those remain separate Bundle gaps.

The Nx `test:unit` target was also synchronized with the package script on
2026-11-22 so the root Verify Gate executes the dynamic-universe, market-brief,
paper-cycle and scheduler contract tests. A forced run of
`pnpm exec nx run @bybit-quant/dsh-plugin:test:unit --output-style=static`
exited 0; `CI=1 NX_DAEMON=false pnpm run verify` and `git diff --check` also
exited 0 after the target update.

## 2026-11-22 Host AI-cycle process receipt (current)

The current packaged process harness drives the opt-in `internal_paper`
background Agent through the real Host tools. A fake Agent executes candidate
discovery, fixture-owned selector-evidence selection and
`quant_decide_background`; Host code reads the authenticated Python fixture,
posts one bounded cycle, then performs a same-request receipt lookup. The
Python receipt was terminal `filled` and the Host scheduler receipt was
`open`. No local AI journal write, Bybit Testnet request or Mainnet request was
made. Existing command/risk-veto, post-dispatch 503, child reaping and
protected-restart assertions also passed.

Receipt:

```text
pnpm --dir apps/dsh-plugin run test:paper-process  # exit 0
{"result":"ok","environment":"internal_paper","synthetic":true,
 "commands":4,"native_filled":3,"risk_rejected":1,
 "injected_postdispatch_503":true,"actual_fault_submit_posts":1,
 "host_close_survived":true,"native_reaped":true,"listeners_closed":true,
 "restart":"protected","capability_disclosed":false}
```

The SDK boundary regression also passed:
`pnpm --filter @bybit-quant/quant-api-client test` — exit 0, 25 tests. Only
bounded integer keys ending in `_ns` may exceed the safe-integer fence; the
fixture regression confirms an oversized ordinary confidence number is still
rejected. This closes the previously missing **internal-paper process
receipt**, while prompt evaluation, durable scheduler lease/restart recovery,
Testnet execution authority/reconciliation and Mainnet writes remain
incomplete. Overall status stays **INCOMPLETE/PARTIAL**; no exchange order was
sent.

## 2026-11-22 current answer to the UI and algorithm-scope review

The dashboard controls are now presentation controls only. `client-market-view.ts`
receives suggestions exclusively from a fresh AI-discovered candidate pool;
there is no fixed BTC/ETH/SOL/XRP/DOGE/BNB starter list. Changing the chart
symbol, market type or candle interval changes only the read-only market query.
The AI loop owns candidate selection, abstention, direction, target exposure,
risk parameters and holding horizon. The internal-paper panel and route expose
status, PnL and analysis; they do not expose a user order form or exchange-write
control.

The architecture brief's algorithm repositories are **not** wholesale runtime
dependencies. The project has a local, independently tested research subset:
SMA/EMA cross, Donchian, ADX trend, time-series momentum, Bollinger/Z-score/RSI
reversion, ATR breakout, funding carry and five independently rewritten
Alpha158 factors. The audited TradingAgents, RD-Agent, FreqAI, VectorBT, FinRL,
ElegantRL and Hummingbot repositories remain reference-only. In the
`internal_paper` path, the AI-selected symbol is bound to fixture-owned
strategy evidence; Python then executes the registered selector and portfolio
planner before independent risk and the isolated synthetic OMS. This is a
verified research/paper path, not a profitability or live-trading claim.

The general Testnet mode still uses a separate simulated journal and the Bybit
provider remains GET-only with `order_submission_allowed=false`; no Testnet or
Mainnet order was sent. Prompt/model evaluation, durable Host scheduler
lease/restart recovery, complete exchange reconciliation and Nautilus-backed
Testnet execution remain open gates.

Latest local receipts for this review:

| Command | Exit | Result |
|---|---:|---|
| `pnpm --dir apps/dsh-plugin run verify` | 0 | Plugin build, lint, strict source/test typechecks, unit suites and packed Bundle boundary checks passed; eight existing non-blocking lint warnings remain. |
| `pnpm run python:test` | 0 | 510 tests passed; 11 upstream/deprecation/simulation warnings. |
| `git diff --check` | 0 | No whitespace errors. |

## 2026-11-22 native Testnet design handoff

The next execution slice is specified in
`sdd/features/DESIGN_NATIVE_TESTNET_EXECUTION.md`. It is a future Build
contract, not an execution receipt. The design keeps the current GET-only
provider and simulation paths unchanged while defining the missing native
Testnet boundary: trusted profile/account binding, complete private-state
reconciliation, durable `ClientOrderId`, one account writer, protected
uncertain outcomes, and dedicated freeze/cancel/reduce-only/close commands.
It intentionally starts with Testnet Linear and keeps Mainnet factories and
endpoints rejected before construction. No order was sent while producing the
design.

The design also records that the dashboard remains read-only and that the AI
is the proposer of eligible symbols and target exposure; deterministic server
admission, risk and Nautilus own execution. The implementation is still
blocked on the 36-entry Build manifest, independent verification, and a
separately authorized capped Testnet smoke gate.

The follow-up Build receipt is
`sdd/reports/BUILD_REPORT_NATIVE_TESTNET_EXECUTION.md`. The 2026-11-22
continuation expanded the manifest to 36 entries and completed the persistence
plus local admission foundation: additive migration
`0007_native_execution_state`, account-generation fencing, redacted
reconciliation snapshots, explicit activation, and generation/revision-bound
admission/reservation/dispatch claims. It records 11/36 entries complete, with
the emergency enum partial; no native Testnet order, Mainnet order, private
event projector, or restart recovery was exercised. At the time of that
receipt, the full Python suite was 523 passed; the later workspace-wide
receipt below supersedes that count. The product-level Verify Gate remains
**BLOCKED/INCONCLUSIVE**.

## 2026-11-22 native admission/claim continuation

The persistence slice now includes a separate `native_ledger.py` boundary.
`CommandLedger.admit_native` accepts only Testnet commands, binds the command
to an account generation and current complete reconciliation revision, stores
the typed risk result and policy/context fingerprints, and creates a server
owned notional reservation only for an approved decision. An explicit
`ReconciliationStore.activate` call is required to clear the initial
protected fence after a complete snapshot; it also installs a `running`
emergency fence. `claim_native_dispatch` rechecks account identity, generation,
current revision, complete snapshot, emergency state and risk expiry before one
optimistic READY→DISPATCHING transition. It does not call Bybit or any other
exchange.

The new isolated SQLite tests cover protected/incomplete admission rejection,
generation and revision drift, risk expiry, non-running emergency fence,
risk-rejected commands without reservations, same-request replay and payload
conflict, and six-way concurrent claim with one winner. Targeted quant-data
tests pass (`70 passed`), Ruff and Pyright pass, and the product remains
**PARTIAL/BLOCKED**: the independent risk evaluator, engine admission/runtime,
Nautilus execution client, private event reconciliation, restart recovery and
Testnet/Mainnet exchange writes are still absent. No order or credential was
used.

## 2026-11-22 fail-closed freshness and emergency projection correction

The native persistence boundary now rejects activation and dispatch when the
complete reconciliation snapshot is older than 30 seconds or more than five
seconds ahead of the caller clock. The check is generation- and revision-bound,
so a complete snapshot from an earlier account generation cannot authorize a
new dispatch. `ReconciliationStore.protect` also updates the durable
`emergency_states` projection, and native dispatch fails closed when that
projection is missing rather than trusting the account row alone.

New regression cases cover stale and future-dated snapshots, emergency-state
synchronization and deletion of the emergency projection. They run against
isolated SQLite only; the store still does not fetch venue state or submit an
order.

Latest receipts for this correction:

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest python/packages/quant-data/tests/test_reconciliation_store.py python/packages/quant-data/tests/test_command_ledger.py -q` | 0 | 42 tests passed. |
| `CI=1 NX_DAEMON=false pnpm run python:test` | 0 | 523 tests passed; 11 upstream/deprecation/simulation warnings. |
| `CI=1 NX_DAEMON=false pnpm run python:lint` | 0 | Ruff check and format check passed; 114 files already formatted. |
| `CI=1 NX_DAEMON=false pnpm run python:typecheck` | 0 | Pyright reported 0 errors, warnings or informations. |
| `CI=1 NX_DAEMON=false pnpm run verify` | 0 | Nx/TypeScript/plugin/unit/Bundle/SDK/tooling Verify Gate passed for local scope. |
| `CI=1 NX_DAEMON=false pnpm run security:deps` | 0 | No known npm or pip vulnerabilities; editable workspace distributions skipped by pip-audit. |
| `CI=1 NX_DAEMON=false pnpm run sbom` | 0 | CycloneDX npm SBOM regenerated with 200 components. |
| `CI=1 NX_DAEMON=false pnpm exec nx run quant-data:sbom` | 0 | Python SBOM target succeeded. |
| `gitleaks dir --no-banner --redact .` | 0 | Scanned approximately 40.03 MB; no leaks found. |
| `git diff --check` | 0 | No whitespace errors. |

These receipts strengthen only the local Testnet admission foundation. They do
not change the product status: the Bybit provider remains GET-only,
Nautilus-backed private execution and exchange reconciliation are absent, the
engine does not invoke this native ledger, and Mainnet remains disabled.

## 2026-11-22 offline Nautilus account-config boundary

Manifest item 6 now has a deliberately narrow module at
`python/packages/quant-execution/src/quant_execution/bybit_account.py`.
`BybitAccountBinding` owns validation of an opaque profile reference and
expected UID/subaccount facts. `resolve_testnet_credentials` accepts secret
material only through a host-owned resolver, and
`build_testnet_linear_configs` constructs the two explicit Nautilus config
objects with `BybitEnvironment.TESTNET` and `BybitProductType.LINEAR`.
The module does not read ambient environment variables, persist or log secret
values, create a live client, open a socket, or submit an order. Five isolated
tests use fixture strings and verify malformed identity/material rejection,
fixed environment/category, missing-profile fail-closed behavior, and a
redacted wrapper `repr`. The underlying Nautilus configs remain credential-
bearing in memory and their own `repr` exposes those fields; they must only be
passed to a trusted future factory and never be logged, formatted or
serialized.

This is an offline configuration boundary, not an account verifier. The
Nautilus live factories, private event lifecycle, permission/balance/precision
checks, reconciliation projector and engine integration remain absent. The
provider still rejects writes, no Testnet or Mainnet order was sent, and the
overall unattended-trading status remains **PARTIAL/BLOCKED**.

Design-quality receipt: the module keeps the venue environment/category and
credential lookup knowledge behind a small interface, so callers receive
explicit inert configs without knowing Nautilus transport details. The
remaining design diagnostic gap is intentional: a production Host/OS secret
store and one authoritative readiness contract are still future work, as
recorded in `DESIGN_NATIVE_TESTNET_EXECUTION.md`.

Latest focused receipts:

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest python/packages/quant-execution/tests/test_bybit_account.py -q` | 0 | 5 tests passed; no exchange IO. |
| `uv run --project python --locked ruff check python/packages/quant-execution/src/quant_execution/bybit_account.py python/packages/quant-execution/tests/test_bybit_account.py` | 0 | All checks passed. |
| `uv run --project python --locked pyright python/packages/quant-execution/src/quant_execution/bybit_account.py python/packages/quant-execution/tests/test_bybit_account.py` | 0 | 0 errors, warnings or informations after importing enums from Nautilus' typed public module. |
| `git diff --check` | 0 | No whitespace errors. |

## 2026-11-22 mapper packaging and current verification receipt

The native order mapper remains an offline-only boundary: it accepts only a
READY, fingerprint-verified Testnet ledger record, an exact Bybit catalog
instrument and a ledger-owned client ID, and rejects any quantity or price
that would be rounded. Its `quant-execution` workspace dependency on
`bybit-quant-data` is now explicit in both `pyproject.toml` and `python/uv.lock`;
this changes package discovery only and does not enable exchange IO. The
design manifest therefore contains 36 entries, with the two packaging paths
recorded as entries 35–36.

Latest local receipts:

| Command | Exit | Result |
|---|---:|---|
| `uv run --project python --locked pytest python/packages/quant-execution/tests/test_bybit_order_mapper.py python/packages/quant-execution/tests/test_bybit_account.py -q` | 0 | 15 tests passed; all fixtures are local and offline. |
| `uv run --project python --locked pytest python/packages/quant-data/tests/test_reconciliation_store.py python/packages/quant-data/tests/test_command_ledger.py python/packages/quant-data/tests/test_migrations.py -q` | 0 | 53 tests passed; isolated SQLite only. |
| `uv run --project python --locked ruff check python/packages/quant-data/src/quant_data/ledger.py python/packages/quant-data/src/quant_data/native_ledger.py python/packages/quant-data/src/quant_data/reconciliation_store.py python/packages/quant-execution/src/quant_execution/bybit_account.py python/packages/quant-execution/src/quant_execution/bybit_order_mapper.py` | 0 | Targeted changed Python modules passed Ruff. |
| `uv run --project python --locked pyright python/packages/quant-data/src/quant_data/ledger.py python/packages/quant-data/src/quant_data/native_ledger.py python/packages/quant-data/src/quant_data/reconciliation_store.py python/packages/quant-execution/src/quant_execution/bybit_account.py python/packages/quant-execution/src/quant_execution/bybit_order_mapper.py` | 0 | 0 errors, warnings or informations for targeted changed Python modules. |
| `git diff --check` | 0 | No whitespace errors. |

The current product status remains **PARTIAL/BLOCKED**. The engine still does
not invoke this ledger, the provider remains GET-only, private exchange
reconciliation and restart recovery are absent, and no Testnet or Mainnet
order was sent.

## 2026-11-23 official Bundle lifecycle smoke

`pnpm --dir apps/dsh-plugin run bundle:lifecycle` passed with the locally
installed official DSH CLI `0.2.2-rc.5`. The script used a temporary
`DSH_HOME` and the official Plugin Manager to install `@bybit-quant/dsh-plugin`
1.4.5, upgrade a locally packed artifact to 1.4.6, and remove it. It verified
selection after install/upgrade, absence after removal, and unchanged hashes
for synthetic credential/config/history sentinel files; it observed zero
exchange requests and cleaned the temporary profile. No managed user profile
was edited.

This is evidence for the isolated CLI package lifecycle only. Host activation,
resource cleanup in a live Harness process, rollback, and preservation in an
active profile remain unverified; the broader AT-003 lifecycle acceptance is
therefore **PARTIAL**. It does not change the product status: no live Bybit
execution or full unattended trading is available.

| Command | Exit | Evidence |
|---|---:|---|
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH CLI `0.2.2-rc.5`; install 1.4.5 → upgrade 1.4.6 → remove; sentinel state preserved; 0 exchange requests. |
| `git diff --check` | 0 | No whitespace errors after receipt update. |

## 2026-11-23 native owner-process lifecycle boundary

The future item-9 boundary now exists as
`python/packages/quant-execution/src/quant_execution/bybit_runtime.py`.
Inspection of the pinned Nautilus 1.231.0 live-node lifecycle showed that
construction registers process signal handlers and that `TradingNode.stop()`
is not a thread-safe cross-loop bridge. The implementation therefore follows
the existing paper-runtime pattern: a spawned child process owns the future
Nautilus node in its main thread, while the parent exposes bounded IPC and a
sanitized `RuntimeHealth` DTO. Owner loss, queue overflow, timeout, invalid
commands and node failures fail closed; no retry or new order identity is
created. The module has no default live factory and did not create a Bybit
client or access an exchange.

| Command | Exit | Evidence |
|---|---:|---|
| `uv run --project python --locked pytest python/packages/quant-execution/tests/test_bybit_runtime.py -q` | 0 | 4 fake-node lifecycle tests passed; no exchange IO. |
| `uv run --project python --locked ruff check python/packages/quant-execution/src/quant_execution/bybit_runtime.py python/packages/quant-execution/tests/test_bybit_runtime.py` | 0 | All checks passed. |
| `uv run --project python --locked pyright python/packages/quant-execution/src/quant_execution/bybit_runtime.py python/packages/quant-execution/tests/test_bybit_runtime.py` | 0 | 0 errors, warnings or informations. |

This is a local process/lifecycle foundation, not native execution readiness;
the live factory, private stream, engine integration, reconnect/recovery and
Testnet write gate remain blocked.

The subsequent verification refresh passed the complete execution package
(119 tests) and the full Python workspace (555 tests); Ruff formatting/checks
also passed. These counts include only local or fake-node tests and do not
change the blocked native execution conclusion.

The same refresh reran the official disposable Bundle smoke, npm/Python SBOM
generation, dependency audit and secret scan. Bundle lifecycle passed with DSH
CLI `0.2.2-rc.5` and 0 exchange requests; npm SBOM contains 200 components;
dependency audits reported no known vulnerabilities (editable workspace
packages were skipped by pip-audit); Gitleaks scanned about 42.41 MB with no
leaks. No credential value was added to the repository or reports.

`CI=1 NX_DAEMON=false pnpm run verify` also passed (root Nx/TypeScript,
plugin, SDK, tooling and Bundle checks). This remains a local Verify Gate; it
does not close the live execution or full unattended-trading blockers.

The owner facade was exported from the `quant_execution` package and its
multiprocessing queues now close and join after the owner exits. The focused
runtime suite was rerun without the earlier semaphore-leak warning; this is a
resource-cleanup improvement, not a live execution claim.

## 2026-11-22 final workspace verification

The current workspace was rechecked after the offline account and mapper
boundaries were added. Local code and isolated fixtures passed the following
commands; no Bybit endpoint was accessed and no order was submitted.

| Command | Exit | Result |
|---|---:|---|
| `pnpm --dir apps/dsh-plugin run verify` | 0 | Plugin build, lint, typecheck, unit tests and bundle checks passed; 8 pre-existing lint warnings remain. |
| `CI=1 NX_DAEMON=false pnpm run python:test` | 0 | 538 tests passed; 11 upstream/deprecation/simulation warnings. |
| `CI=1 NX_DAEMON=false pnpm run python:lint` | 0 | Ruff checks passed; 118 files already formatted. |
| `CI=1 NX_DAEMON=false pnpm run python:typecheck` | 0 | Pyright reported 0 errors, warnings or informations. |
| `CI=1 NX_DAEMON=false pnpm run verify` | 0 | Nx/TypeScript/plugin/unit/Bundle/SDK/tooling checks passed for local scope. |
| `pnpm exec nx show projects` | 0 | Nx discovered 9 projects. |
| `pnpm run sbom` | 0 | CycloneDX npm SBOM regenerated with 200 components. |
| `pnpm exec nx run quant-data:sbom` | 0 | Python SBOM target passed. |
| `pnpm run security:deps` | 0 | No known npm or pip vulnerabilities; editable workspace packages were skipped by pip-audit. |
| `gitleaks dir --no-banner --redact .` | 0 | Scanned approximately 41.10 MB; no leaks found. |
| `git diff --check` | 0 | No whitespace errors. |

This is a verification refresh, not a capability change. The DSH dashboard is
observation-only and the AI simulation path can choose from a fresh dynamic
candidate pool. The engine now has an offline native-ledger admission boundary;
the Bybit provider remains GET-only, private reconciliation/cancel/restart
recovery are absent, the named GitHub algorithm projects remain research
references rather than production integrations, and Testnet/Mainnet orders
remain disabled.

## 2026-11-23 engine admission boundary receipt

Added `quant_engine.bybit_session.BybitSession` and
`quant_engine.admission.NativeAdmission`. The session binds an opaque Testnet
Linear account to a generation and contiguous redacted reconciliation revision;
it starts protected and only becomes ready after explicit complete-snapshot
activation. The admission boundary accepts a typed AI proposal, derives the
Testnet/account scope server-side, invokes the deterministic risk evaluator,
persists the generation/revision-bound decision and reservation, and produces
one durable dispatch claim without venue IO.

Focused validation passed: quant-engine test suite 257 tests, Ruff, and Pyright.
This is an offline integration slice only. There is still no live Nautilus
Bybit factory, private WebSocket/order reconciliation, emergency state machine,
engine API/DSH Host bridge, restart recovery, or Testnet order E2E. The provider
remains GET-only and Testnet/Mainnet order submission remains disabled.

## 2026-11-23 disposable Host lifecycle

The installed DSH 0.2.2-rc.5 SDK profile now has runtime evidence for
`plugin_manager` installation and removal, official service upgrade,
automatic restoration after an invalid archive is rejected, and tool
registration and cleanup. Six synthetic user-state files kept their hashes.
This updates the historical CLI-only finding. Installed desktop browser
authentication and active-profile testing remain open.
[Exact operations and receipts](PLUGIN_MANAGER_LIFECYCLE_2026-11-17.md#official-host-activation-upgrade-and-failed-update-recovery-2026-11-23).

## 2026-11-23 SQLite recovery

The Alembic backup can now be restored into a new SQLite filename with
`pnpm db:restore`. Tests validate the published SHA-256, preserve
strategy configuration, trade and audit records, and successfully migrate
a recovered copy. PostgreSQL recovery and active-service cutover remain open.
[Recovery receipt](BUILD_REPORT_SQLITE_RECOVERY.md).

## 2026-11-23 Testnet order report settlement

Complete normalized reports can now settle the original durable native
command and adjust its reservation in the reconciliation transaction.
Conflicts protect the account and roll back the revision's settlement effects.
This extends the restart fence with an offline path for resolving the original
order. The authenticated venue producer and Testnet runtime still require
validation. [Settlement build receipt](BUILD_REPORT_TESTNET_REPORT_SETTLEMENT.md).

## 2026-11-23 signed Testnet reconciliation reads

The Testnet session can now construct and settle a reconciliation revision
through the GET-only signed provider. Fixtures covered original order lookup
after restart, account identity verification, authentic payload shape, and
preservation of protection on incomplete evidence. The production private
WebSocket owner and live account verification remain open.
[Read-side reconciliation receipt](BUILD_REPORT_TESTNET_READ_RECONCILIATION.md).

## 2026-11-23 private Testnet WebSocket owner

The engine now has a private Testnet reader with verified-profile
authentication, bounded linear order/execution events, generation fencing
and a coherent signed REST join. Offline tests covered reconnect and
protection after stream failures. Deploying the owner and running the live
Testnet order lifecycle remain open.
[Private stream receipt](BUILD_REPORT_TESTNET_PRIVATE_STREAM.md).

## 2026-11-23 independent Testnet reconciliation process

The packaged `quant-engine-testnet` worker now owns the private reader and
periodic signed reconciliation. Isolated process tests verified inherited
credential provisioning, exclusive database ownership, reconnect and
protected SIGTERM shutdown. Live Testnet credentials and the separate order
entry service remain unverified.
[Owner build receipt](BUILD_REPORT_TESTNET_PRIVATE_OWNER.md).

## 2026-11-23 durable native order handoff

A second one-shot ledger gate now hands the persisted Testnet order identity
to an owner-loop Nautilus Strategy. The pinned Bybit node builds without
connecting, and native sandbox execution produces an acceptance latency
sample. The deployed execution owner, cancel commands and live Testnet
venue receipt remain open.
[Nautilus handoff receipt](BUILD_REPORT_NAUTILUS_TESTNET_HANDOFF.md).

## 2026-11-23 independent native Testnet node lifecycle

The owner can start the pinned Nautilus node with scoped instruments after
the signed Testnet account identity check. It reports native socket and queue
health, CPU, peak RSS and reconciliation timing under the existing database
lock. A real sandbox worker test covers protected SIGTERM, startup timeout,
transport loss and replacement. Venue credentials, activation, order entry and
cancellation still require acceptance.
[Native owner receipt](BUILD_REPORT_TESTNET_NATIVE_OWNER.md).

## 2026-11-23 native market and wallet evidence

Native preparation now requires fresh scoped quote and funding evidence and
validates the limit against visible liquidity and the venue minimum. Preflight
binds funded evidence to the same symbol and account generation. Native
reservations use the evaluator's more conservative price. Signed wallet reports
keep their account totals in USD and add separate USDT risk capital only when
priced collateral evidence supports it. The complete production risk context
and authenticated order lifecycle remain open.
[Native market and wallet receipt](BUILD_REPORT_TESTNET_NATIVE_MARKET_EVIDENCE.md).

## 2026-11-23 signed Testnet risk book

Native admission now fences the reconciliation and pending reservations under
the account write lock. Tests prove that one concurrent approval wins and that
a second review includes the first reservation. The evaluator consumes signed
USDT balances, gross position valuations and complete pending-order coverage.
Production loss and portfolio estimates, activation and authenticated venue
acceptance remain open.
[Risk book build receipt](BUILD_REPORT_TESTNET_NATIVE_RISK_BOOK.md).

## 2026-11-23 verified Testnet equity history

Native admission now requires a recorded transfer-adjusted loss checkpoint.
The provider validates signed Unified transaction windows against wallet cash
and rechecks preceding coverage. The SQLite restore test confirms that loss
history survives a generation change. The series covers observed wallet
marks from the first verified sample. Production liquidation and correlation
inputs and the authenticated Testnet lifecycle still require acceptance.
[Equity history build receipt](BUILD_REPORT_TESTNET_EQUITY_HISTORY.md).

## 2026-11-23 native Testnet risk estimates

An engine-owned estimate source now combines signed margin and leverage
evidence, Nautilus marks and executable quotes, Bybit maintenance tiers,
and aligned closed mark-price histories. The SQLite test exercises native
admission with these estimates. Public Testnet data was read for BTCUSDT and
ETHUSDT. Protected worker activation and authenticated venue acceptance remain
open.
[Native risk estimates receipt](BUILD_REPORT_TESTNET_RISK_ESTIMATES.md).

## 2026-11-23 operator-authorized Testnet order

The packaged worker now opens one protected, expiring Testnet order
authorization from a trusted inherited descriptor. The Nautilus sandbox
produced a fill through the full admission and dispatch path. Signed read
fixtures then settled its original durable order ID across worker runs.
Authenticated venue acceptance, explicit cancel, dedicated reductions and
position closings, and the autonomous Host pathway remain open.
[Operator order build receipt](BUILD_REPORT_TESTNET_OPERATOR_ORDER.md).

## 2026-11-23 operator-authorized Testnet cancel

The worker accepts a separate expiring cancellation for one existing
Testnet command. It freezes exposure and journals the claim before native
dispatch, matches the signed target with the Nautilus cache, and waits for
the original order's terminal reconciliation. A restarted worker observes
the existing claim. The sandbox and signed fixture tests cover cancellation,
partial fill preservation and the pending cancel activation fence.
Authenticated venue acceptance, broader emergency controls, position
reductions and autonomous DSH activation remain open.
[Operator cancel build receipt](BUILD_REPORT_TESTNET_OPERATOR_CANCEL.md).

## 2026-11-23 operator-authorized Testnet position exits

The independent worker now accepts separate exact-position approvals for
partial reduction and full close. The account stays protected, and IOC
reduce-only commands reconcile by their original IDs. The isolated Nautilus
fixtures verified an actual position reduction, flat-after-close, receipt
replay and wrong-position rejection. The ledger independently refuses a
hedged position and requires signed reduce-only confirmation before
settlement. Global freeze and autonomous Host execution remain open, along
with authenticated venue acceptance.
[Position exit build receipt](BUILD_REPORT_TESTNET_OPERATOR_EXIT.md).

## 2026-11-23 Testnet emergency freeze and managed-order stop

The standalone credential-free operator command can freeze new entries or
request a stop while the native worker runs or is offline. The persistent
latch survives restart. An explicit resume checks the current revision
and does not carry forward any earlier opening authorization. The native
worker drains verified managed orders through per-order durable cancellation,
and already authorized reductions remain independently controlled.
Authenticated Testnet acceptance and the DSH scheduler integration remain
open. [Emergency stop build receipt](BUILD_REPORT_TESTNET_EMERGENCY_STOP.md).

## 2026-11-23 DSH Testnet observation and scheduling gate

The built DSH Host can retrieve the native Testnet owner's redacted status
and an original command receipt over a scoped same-user capability. The
read-only dashboard exposes the observed entry control and reconciliation.
The configured Testnet scheduler checks the same durable entry revision
before starting a simulated research cycle and before writing its decision.
The packed Bundle passed an installed Web-profile run with a Nautilus
sandbox owner, including authentication, rejection of a foreign Origin and
the frozen-state update in the browser. The profile was disposable.
Execution proposal ingress, engine authorization for automated orders and
authenticated venue acceptance remain open.
[DSH Testnet bridge build receipt](BUILD_REPORT_DSH_TESTNET_STATUS_BRIDGE.md).

## 2026-11-23 native Testnet strategy plan

The DSH Host can request a plan for markets in a private operator-reviewed
roster. The native owner joins publicly fetched closed-hour Testnet candles,
current native funding, and signed USDT portfolio evidence, then runs the
version-bound selector and deterministic portfolio planner. A Testnet entry
revision change or stale or incomplete evidence interrupts planning.
The plan is advisory and is independent of the simulated decision ledger.
[Testnet strategy plan build receipt](BUILD_REPORT_TESTNET_STRATEGY_PLAN.md).

## 2026-11-23 native Testnet strategy requests

An optional trusted launcher grant arms bounded native entry requests for
reviewed Testnet symbols. The DSH Host uses a distinct submission principal.
The Python owner persists the original request, validates the current plan,
and routes one eligible IOC increase through independent risk and Nautilus.
The integrated sandbox verified a real native fill and recovery of its
original receipt after owner restart. The tested grant is separate from
manual cancellation, reduction and closure. Authenticated venue operation,
longer-lived production-model evidence and automated portfolio exits remain
open. [Testnet strategy execution build receipt](BUILD_REPORT_TESTNET_STRATEGY_EXECUTION.md).

## 2026-11-23 native Testnet strategy position transitions

The owner supports explicitly granted single-order rebalancing and two-leg
reversals. The sandbox filled the close and opposite entry as distinct
commands after signed and native flatness and the risk cooldown. A freeze or
owner restart between legs prevented the opposite entry. Migration `0009`
retains both order identities and the refreshed plan, and the TypeScript SDK
decodes each leg separately. Authenticated venue execution and the research
and promotion lifecycle remain open.
[Testnet strategy transition build receipt](BUILD_REPORT_TESTNET_STRATEGY_TRANSITIONS.md).

## 2026-11-23 protected automatic native Testnet recovery

The owner retains its database lock across a bounded replacement of the
Nautilus node. A replacement passes signed identity verification, advances
the account generation and restores observation without the original launch
grant. A Nautilus Sandbox process with an unresolved order recovered the
same order identity through signed fixture reports. The built DSH Host read
the restart count and separate strategy-grant status. Authenticated venue
recovery remains open.
[Testnet native recovery build receipt](BUILD_REPORT_TESTNET_NATIVE_RECOVERY.md).

## 2026-11-23 research evidence and Testnet approval

The local research CLI retains canonical evaluation evidence, appends scoped
approval and rollback decisions, and supplies the exact strategy roster
entry for the current approval. The Testnet owner rejects an unrecorded or
superseded evaluation before it starts a strategy execution launch. Tests
cover invalid time windows, incomplete results, code mismatch, lock and
scope checks, history retention and backup recovery. The evidence fixtures
are synthetic, and independent reproduction of real strategy results and
the autonomous research loop remain open.
[Research approval build receipt](BUILD_REPORT_STRATEGY_APPROVAL_LEDGER.md).

## 2026-11-23 offline research replay on public Testnet data

The engine CLI now derives chronological strategy evidence from archived
one-hour candles and funding. It applies a positive signal delay, bounded
modeled depth and explicit execution costs, and obtains event-driven IOC
fills in Nautilus. The archived Testnet snapshot reproduced results byte
for byte for two installed strategies under the same costs. Separate paper
evidence and explicit review remain required for strategy deployment.
Full-fidelity market microstructure, model evaluation and automated paper
evidence collection remain open.
[Historical research replay build receipt](BUILD_REPORT_HISTORICAL_RESEARCH_REPLAY.md).

## 2026-11-23 prospective paper evidence

The research CLI now carries a recorded historical result into a fresh
Nautilus paper session driven by public Testnet quotes. It seals an
append-only observation journal and a new, linked evaluation after
reconciling the paper ledger and stopping the worker. SOLUSDT completed
five observations with three simulated fills and two vetoes. A BTCUSDT
rehearsal retained its funding-risk veto and produced no completed
evaluation. The SOLUSDT experiment spans about eleven seconds. Longer
observations, funding settlement, external Demo and authenticated Testnet
execution remain open.
[Prospective paper build receipt](BUILD_REPORT_PROSPECTIVE_PAPER_EVIDENCE.md).

## 2026-11-23 paper funding settlement

After a scheduled rollover, the paper owner obtains the exact public
historical rate and the preceding closed mark candle. The native Sandbox
wallet accounts for the funding separately from trading P&L. The owner
reconciles the native and durable positions and balances before advancing
the next order. The append-only evidence supports trials with and without
settlements under the existing schema. The independent real-clock SOLUSDT
trial completed 24 observations with two simulated fills and one actual
public settlement applied to 5.1 simulated SOL. The native and SQLite
cash debit, journal seal and evaluation digests were independently
verified. The journal also reproduced from a verified backup and a
migrated copy. [Paper funding build receipt](BUILD_REPORT_PAPER_FUNDING_SETTLEMENT.md).

## 2026-11-23 historical trade performance

The replay accounts for closed and still-open exposure episodes from
native fills and carried-position funding. Every validation window now
reports net episode performance, hourly tail risk, and modeled slippage
alongside execution shortfall. Two BTCUSDT candidates on common public
data and costs reproduced identical outputs in the host and isolated
runtime, and retained their earlier native execution digests.
[Historical performance build receipt](BUILD_REPORT_HISTORICAL_PERFORMANCE.md).

## 2026-11-23 historical parameter sensitivity

The research CLI now validates declared legal parameter grids under common
execution assumptions. A rolling calibration selects each candidate using
only prior data. The final block evaluates the locked candidate and
baseline. The nine-variant public BTCUSDT study reproduced in an isolated
runtime and its selected 16 / 48 SMA variant underperformed the default on
the final block. The artifact remains in research.
[Parameter sensitivity build receipt](BUILD_REPORT_RESEARCH_PARAMETER_SENSITIVITY.md).

## 2026-11-23 supervised purged model study

The offline research CLI now fits a ridge model on the existing five
Alpha158 factors and purges candidate training labels using their actual
end times. The BTCUSDT study retained an independent forecast and native
execution holdout and reproduced in the isolated runtime. The selected
model underperformed the forecast and native trading baselines on that
sample. [Purged model build receipt](BUILD_REPORT_RESEARCH_PURGED_MODEL.md).

## 2026-11-23 combinatorial purged development paths

The offline research CLI now fits all declared combinations of tested
development groups, purges overlapping label intervals, applies a
post-test embargo and assembles continuous native forecast paths. The
six-group BTCUSDT exercise produced 15 fits and five paths and reproduced
in the credential-free isolated runtime. The final chronological
holdout stayed independent. [CPCV build receipt](BUILD_REPORT_RESEARCH_CPCV.md).

## 2026-11-23 durable trained-model evidence

The offline research database retains immutable model versions and the
original reports for byte-verified, independently reproduced runs. A
trained BTCUSDT version and matching CPCV report were recorded and
recovered from a verified backup on separate SQLite copies. The rejected
penalty mismatch and zero approval rows were verified. Periodic
review evidence can now be collected by the scheduled worker below.
The frozen model's prospective native Sandbox smoke is recorded separately.
[Registry build receipt](BUILD_REPORT_TRAINED_MODEL_EVIDENCE_REGISTRY.md).

## 2026-11-23 frozen model performance review

A locally scheduled invocation can now compare a registered fit and
its original baselines with later, disjoint outcomes. A 47-hour public
BTCUSDT replay reproduced its evidence digest in the isolated runtime.
Its native replay exceeded the configured degradation threshold. The
registry retained an experiment proposal and the original model reference
without creating a trading approval. The scheduled worker below collects
public Bybit archives. The prospective Sandbox now reads the registry fit.
[Frozen review build receipt](BUILD_REPORT_FROZEN_MODEL_REVIEW.md).

## 2026-11-23 scheduled public model reviews

The research worker fetches exact closed Bybit Testnet candles and funding
for each due window, checks the registered template and commits the
evidence with its input bytes. Two due BTCUSDT windows ran through the
watch entry point and the later window triggered a candidate proposal.
The second run reproduced from an isolated wheel install. A restart
resumed from the third window. A competing worker was rejected while the
owner lease was held. Both completed input exports matched their restored
SQLite copy. This supports scheduled candidate detection and lineage under
AT-030. Forward validation, unattended exchange execution and production
operator deployment still require evidence.
[Scheduled review build receipt](BUILD_REPORT_SCHEDULED_MODEL_REVIEW.md).

## 2026-11-23 prospective model-driven paper

The frozen ridge fit now generates delayed hourly targets for the existing
independent paper owner. BTCUSDT public Testnet quotes produced four native
Sandbox fills and an immutable model evidence document. An independent
factor calculation matched the archived prediction. The journal and model
report also matched their restored SQLite copy. The short smoke left one
forecast horizon open. A separate longer public run was observed recording
and is intended to exercise mature labels and the funding boundary.
[Frozen model paper build receipt](BUILD_REPORT_FROZEN_MODEL_PAPER_TRIAL.md).

## 2026-11-23 Python workspace dependency graph

The `quant-execution` project now declares its existing `quant-data`
dependency to Nx. `pnpm exec nx show projects --json`, `pnpm exec nx graph
--file=/tmp/bybit-quant-current-graph.json`, and `pnpm exec nx run
quant-execution:typecheck --graph=/tmp/bybit-quant-execution-task-graph.json`
all exited 0 with `NX_DAEMON=false NX_ISOLATE_PLUGINS=false`. A
`python3 -` comparison found nine projects and exact agreement between the
six Python project edges and the package manifests. Early assertions used
the wrong task JSON key and object shape and each exited 1. The corrected
comparison exited 0 and found the `quant-data:typecheck` prerequisite.
The uncached `pnpm exec nx run quant-execution:typecheck --skip-nx-cache
--output-style=static` ran both tasks, exited 0 and reported zero errors.
[Design](../features/DESIGN_NX_PYTHON_DEPENDENCY_GRAPH.md).

## 2026-11-23 market ingress and native order monitoring

The current public market CLI read and persisted BTCUSDT and SOLUSDT
updates from the direct Bybit Testnet WebSocket. It reported readiness,
queue depth, exchange lag, process RSS and CPU time, and closed cleanly
on SIGTERM. The native Testnet observation contract and DSH dashboard
now expose the existing monotonic acceptance latency. The real process
sandbox verified a measured value and the null value on a recovered node
through the built Host. [Monitoring build receipt](BUILD_REPORT_ENGINE_MONITORING.md).

## 2026-11-23 DSH multi-role research

The Bundle provides an explicit eight-role research job for an eligible
Testnet instrument. The Host owns role access, proposal limits, provenance,
expiry, and checksummed record storage. The packed tools registered through
the official Host manager, and the built Host accepted public Testnet
market and real local engine evidence with deterministic Agent handles.
This advances AT-023 and AT-027. A production model run, external news,
social and repository evidence, and research quality evaluation remain open.
[DSH research team build receipt](BUILD_REPORT_DSH_RESEARCH_TEAM.md).

## 2026-11-23 DSH sentiment sources and Python verification

The compiled Host read real Cointelegraph and Hacker News samples together
with unsigned Testnet funding and open interest via `quant_analyze_sentiment`.
The research team gives raw external excerpts only to the sentiment role.
The official manager activated and restored the tool in a disposable Profile.
The lower-load full Python gate passed all 719 tests. Live model quality and
external repository research remain open. The previous protected model
paper session was preserved, and a separate public retry was observed
recording. [Sentiment build receipt](BUILD_REPORT_DSH_SENTIMENT_EVIDENCE.md) ·
[Forward trial receipt](BUILD_REPORT_FROZEN_MODEL_PAPER_TRIAL.md)

## 2026-11-23 DSH repository evidence

The §6.2 follow-up verified the current defaults, exact commits, core source,
manifests, licenses and test paths for TradingAgents, RD-Agent and Qlib.
The built DSH reference tool verified three files from pinned GitHub commits.
Its Strategy Researcher receives only the review notes and provenance. Bundled
regression verified that external notes cannot substitute for a ready local
strategy when the engine is unavailable. The official manager activated and
unloaded the tool in a disposable Profile. Other repository reviews, open
discovery and actual model evaluation remain open.
[Repository evidence build receipt](BUILD_REPORT_DSH_REPOSITORY_EVIDENCE.md)

## 2026-11-23 packaged DSH product Skills

All six §17 Skills install under the Bundle's packaged provider. The real
SDK Profile listed them and loaded their bodies with the official `skill`
tool. A changed upgrade body took effect, recovery from a rejected update
retained that version, and removal cleared the entries. Synthetic user
state survived all steps. This satisfies the six Skill delivery and
lifecycle checks under AT-027. The separate named tool inventory and
production-model behavior remain open.
[Product Skills build receipt](BUILD_REPORT_DSH_PRODUCT_SKILLS.md)

### 2026-11-23 DSH Bybit read tools

The six named §17 Bybit tools are now registered alongside the general reads. They provide closed input and output schemas, fixed public and signed routing, and retained pagination. All public variants passed an actual credential-free Testnet run. Signed requests were verified using mocks. The official DSH disposable Profile verified registration during install, upgrade, restore, and unload. See [build evidence](BUILD_REPORT_DSH_BYBIT_READ_TOOLS.md) and [design](../features/DESIGN_DSH_BYBIT_READ_TOOLS.md).

### 2026-11-23 DSH market analysis and regime observations

The Market Analysis group now has all four named §17 entries. The two added tools classify an explicit Bybit symbol using contiguous closed candles and a bounded order-book read. They report unavailable data and restrict results to research observations. Four credential-free Testnet cases verified coverage across spot and linear intervals. The official disposable Profile verified registration and removal. See [build evidence](BUILD_REPORT_DSH_MARKET_ANALYSIS_TOOLS.md) and [design](../features/DESIGN_DSH_MARKET_ANALYSIS_TOOLS.md).

### 2026-11-23 Strategy catalogue, native replay tools, and prospective recovery

The six named Strategy entry points expose the Python registry, offline native backtests and comparable windows, process-local performance results and the protected Testnet selector. The real public archive was reproduced through the built Host. The protected selector and its freeze fence were checked against a simulated native owner. See [strategy verification](BUILD_REPORT_DSH_STRATEGY_TOOLS.md).

The second long BTCUSDT trial sealed after five observations. New bounded recovery retains strict market validation and records the final sanitized diagnostic on protection. A new independent session began using the same frozen fit and a verified SQLite copy. See [market recovery verification](BUILD_REPORT_PAPER_MARKET_RECOVERY.md).

### 2026-11-23 AI Research lab tools

Four named DSH entry points now measure archived factors, retain structured candidate configurations, evaluate registered frozen models on later archives, and retrieve retained reports. Alembic 0015 provides a separate append-only research ledger. The built Host reproduced 47 predictions and both execution traces from a real Testnet archive. The model stayed degraded and no approval was recorded. Official Bundle and installed-wheel verification passed. [Build evidence](BUILD_REPORT_DSH_AI_RESEARCH_TOOLS.md)

### 2026-11-23 DSH trading ledger and protective controls

Verified six named §17 entries in the official disposable Bundle lifecycle. The three ledger views read the configured paper or reconciled Testnet owner. Approved paper controls target the synthetic session. Approved Testnet stop freezes entries and emergency stop starts the durable tracked-order drain through a separate owner capability. The native sandbox exercised cancellation by original order identity and retained protection across restart. Mainnet execution and the enable tool remain open, and the prospective paper trial continues independently. [Build evidence](BUILD_REPORT_DSH_TRADING_TOOLS.md)

### 2026-11-23 Mainnet account preflight

The independently installed operator CLI verifies the bound Mainnet subaccount, credential permissions, UTA cross margin, eligible USDT capital, positions, working orders and instrument rules with bounded signed GET requests. It emits a redacted preflight receipt with no order authority. The installed-wheel fixture confirms the Mainnet route and reused transport without dialing the exchange. Mainnet native ownership, private reconciliation, activation and dispatch stay open. [Build evidence](BUILD_REPORT_MAINNET_PREFLIGHT.md)

### 2026-11-23 Protected Mainnet owner and reconciliation

The Mainnet owner holds one account and database, reuses the signed private read boundary, and persists each generation's events and reconciliation evidence. The process fixture exercised an authenticated private-stream disconnect, a protected restart, and refusal of a second database for the same UID. Temporary migration fixtures preserved prior Testnet evidence across the new account-scope constraint. In a configured DSH live Profile, the three ledger tools read the separate loopback book and expose reconciliation completeness. Activation records, native Mainnet order dispatch, the DSH enable tool, and Mainnet dashboard presentation remain open. [Build evidence](BUILD_REPORT_MAINNET_OWNER.md)

### 2026-11-23 Mainnet authorization transactions

Alembic 0017 retains stable Mainnet approval facts and append-only prepare, confirm, revoke and protection events. Fixture approval remains valid across unchanged reconciliation heartbeats. Changing and restoring the account facts, stale evidence, approval reuse, revocation, and generation changes cannot reopen it. The independent Mainnet owner process retained audit receipts after shutdown and restart with zero execution commands. Nautilus dispatch, final native risk and approval enforcement, DSH activation, and dashboard presentation remain open. [Build evidence](BUILD_REPORT_MAINNET_AUTHORITY.md)

### 2026-11-23 Mainnet native IOC handoff

Alembic 0018 binds a Mainnet entry to the grant used by the independent risk evaluator. The protected handoff rechecks that grant and the current reconciliation while holding the account lock through a synchronous Nautilus enqueue. The isolated Nautilus sandbox verified one fill under the original client order ID, no enqueue after refusal, and reconciliation of an uncertain submission without another order. The production Mainnet CLI and DSH expose read-only observation. Operator control, native lifecycle wiring, Mainnet emergency cancellation, and dashboard presentation remain open. [Build evidence](BUILD_REPORT_MAINNET_DISPATCH.md)

### 2026-11-24 Mainnet owner control and DSH authorization

The Mainnet owner accepts a separately supplied operator policy. The DSH Host previews the limits, requests approval for its actual tool call, and confirms the exact prepared digest. The owner supervises a native node while entry is authorized and revokes admission before retirement. A separate operator socket provides IOC entry and read-only receipts by request identity. A signed venue fixture, built Host approval adapter, and native sandbox exercised activation, rejection, fill, revocation, and restart. The official temporary DSH Profile verified registration and Bundle lifecycle. Mainnet emergency cancellation, reduce-only dispatch, dashboard presentation, and actual exchange acceptance remain open. [Build evidence](BUILD_REPORT_MAINNET_CONTROL.md)

### 2026-11-24 Mainnet emergency stop

Alembic 0019 binds single-action emergency authorization to the same transaction that revokes Mainnet entry. The owner reconciles and cancels verified tracked working orders by original identity through Nautilus. A signed foreign order keeps entry protected and stays visible for operator action. The built DSH Host and isolated sandbox exercised refusal, one cancellation, delayed confirmation, replay, and a protected restart. Mainnet reduce-only dispatch, independently authorized external-order handling, dashboard presentation, and actual exchange acceptance remain open. The BTCUSDT paper trial recorded its first funding settlement at 16:00 UTC. [Emergency build evidence](BUILD_REPORT_MAINNET_EMERGENCY.md) · [Paper recovery evidence](BUILD_REPORT_PAPER_MARKET_RECOVERY.md)

### 2026-11-24 Mainnet position reduction

Alembic 0020 retains a separate one-time DSH approval for a single reduce-only IOC order. Confirmation revokes entry, and the owner checks signed position continuity and native state before enqueue by original order identity. The built Host and Nautilus sandbox verified partial reduction and full close with signed fixture settlement. A depleted book produced a partial fill, and the signed fixture reported cancellation of the remainder. The built Client presents Mainnet readiness, protection, and the latest reduction through the read-only status card. Disposable DSH management and installed-wheel migration and recovery passed. The remaining §18 dashboard views, independently authorized external-order handling, and exchange acceptance remain open. [Position reduction evidence](BUILD_REPORT_MAINNET_POSITION_EXIT.md)

### 2026-11-24 DSH account and trading book

The installed Web Bundle reads its Profile's signed reconciliation book. It shows Unified account equity, exact USDT wallet and P&L values, working orders, position exit prices, and a bounded history of reconciled managed fills. A real temporary DSH browser session showed the signed Testnet fixture wallet and a sandbox fill. Scoped process checks exercised both owners and retained fill history. Broader venue order history, other §18 views and authenticated exchange acceptance remain open. [Exchange book evidence](BUILD_REPORT_DSH_EXCHANGE_BOOK.md)

### 2026-11-24 DSH instruments and watchlist

The installed Web Bundle browses complete spot and USDT perpetual catalogues, searches across venue pages, and shows exact trading rules. The authenticated dashboard can save up to 24 selections across markets in its environment-specific display preference. A disposable DSH Web Profile and Chrome verified real public Testnet catalogue data, pagination, a mixed watchlist save with the chart unavailable, and retention after the Host restarted. The AI allow-list and exchange state retain separate storage. Other §18 views remain open. [Instruments evidence](BUILD_REPORT_DSH_INSTRUMENTS_PANEL.md)

### 2026-11-24 DSH research team dashboard

The Testnet dashboard shows role progress, job model provenance, market and strategy reports, bull and bear cases, and the portfolio manager's research rationale and expiry. A restricted eight-role Host fixture and the real installed DSH Web Client verified status, latest and archived receipts, bounded text rendering, and readback after the disposable Host restarted. The official Bundle lifecycle preserved the latest-job index and immutable receipts. Actual model quality and remaining Strategy Center, Risk Management and Settings views are still open. [Research dashboard evidence](BUILD_REPORT_DSH_RESEARCH_TEAM_PANEL.md)

### 2026-11-24 DSH Strategy Center and sealed forward trial

The Strategy Center reads exact installed versions, completed Nautilus archive results and retained research candidates. The local Testnet observation capability supplies authorized versions and recent recorded strategy transitions with their planned weights and order receipts. The installed DSH Web Client displayed an actual archive-backed report and correctly marked a different version unmeasured. The native process checks verified authorized versions, planned weights, a fill and readback after restart. Risk Management and Settings remain open. [Strategy center evidence](BUILD_REPORT_DSH_STRATEGY_CENTER.md)

The BTCUSDT prospective simulation completed all 45 observations. Independent verification reproduced three resolved labels, three native sandbox fills and a public Testnet funding charge. Five forecasts were unresolved at shutdown. The frozen model's MAE exceeded the training-mean baseline on the three resolved labels, and the approval ledger remained empty. [Sealed trial evidence](BUILD_REPORT_PAPER_MARKET_RECOVERY.md)

### 2026-11-24 DSH Risk Management

The risk panel shows configured Testnet and Mainnet limits, signed account exposure and recent scoped ledger events. Freshness fences withhold expired account and mark evidence. AI simulation limits have a separate source. The installed DSH Web Client prepared an unsent Testnet emergency draft through the official Workspace API. Settings, a native internal-paper risk view and authenticated venue acceptance remain open. [Risk management evidence](BUILD_REPORT_DSH_RISK_DASHBOARD.md)

### 2026-11-24 DSH Settings

The installed Web Client showed the active Testnet configuration and linked to the dedicated strategy and risk views. Opening Settings does not request signed exchange data. An explicit permission check uses the configured credential boundary. The mock exchange case projected only a verified access mode and supported permission flags. The temporary Web Profile exercised the missing-credential result and the link to Risk Management. The full local Python suite with built Host probes passed 789 tests. Hosted CI, authenticated venue acceptance and the other open original-scope items remain pending. [Settings evidence](BUILD_REPORT_DSH_SETTINGS_DASHBOARD.md) · [Python acceptance](BUILD_REPORT_DSH_RISK_DASHBOARD.md)

### 2026-11-24 DSH venue history

The Testnet and Mainnet native owners provide closed USDT perpetual orders and executions through read-only, account-bound signed requests. Each continuation is scoped to its original range and kind. The installed DSH Web Client browsed a signed Testnet fixture, loaded a deduplicated second page, and switched to fills. The full Python suite with built Host probes passed 791 tests. Authenticated Testnet exchange acceptance and the native internal-paper risk view remain pending. [Venue history evidence](BUILD_REPORT_DSH_VENUE_HISTORY.md)

### 2026-11-24 DSH internal paper risk

The paper owner persists its UTC day reference and session equity peak in the separate Alembic-managed paper book. Order admission and the observe-only bridge use one conservative valuation of positions and reservations. The protected restart retains available references and preserves legacy history with a missing-reference state. A disposable official Web Profile rendered a synthetic fill, equity references and a recorded risk rejection. The full Python suite with built Host probes passed 795 tests. Authenticated Testnet order acceptance remains pending. [Paper risk evidence](BUILD_REPORT_DSH_PAPER_RISK.md)

### 2026-11-24 authenticated Testnet reads

The built Host client authenticated to Testnet and read key metadata, the Unified wallet, USDT linear positions and USDT linear open orders. The observed key included wallet transfer permission, the wallet evidence showed no positive available margin, and the operator's expected UID was missing. Authenticated order, cancellation and recovery acceptance remain pending. [Signed read receipt](BUILD_REPORT_TESTNET_READONLY_PREFLIGHT_2026-11-19.md)

### 2026-11-24 OpenTelemetry runtime metrics

The public market process, internal paper process and two isolated exchange owners provide numeric runtime and latency metrics to an explicitly configured loopback OTLP receiver. Protobuf receipts exercise private-stream recovery, reconciliation and native paper order latency with fixtures. An official Collector accepted periodic and final shutdown data from the real public Testnet feed. The full Python suite with built Host probes passed 799 tests. Durable rejection and risk-event rates, DSH Agent metrics and authenticated exchange order acceptance remain pending. [OpenTelemetry evidence](BUILD_REPORT_OPERATOR_TELEMETRY.md)

### 2026-11-24 Durable order outcomes and Agent telemetry

SQLite projects each order's first verified response and categorized risk events into session totals that survive owner restarts. The migration restored a versioned backup and verified that historical rows were preserved. The official OpenTelemetry Collector decoded the native order and risk series plus the DSH background and research state, including shutdown. The official Plugin Manager preserved fixture state through Bundle lifecycle checks. The full Python suite with built Host probes passed 801 tests. Separate native strategy lifecycle metrics, authenticated exchange order acceptance and hosted CI remain pending. [Metrics evidence](BUILD_REPORT_DURABLE_ORDER_METRICS.md)

## 2026-11-25 PostgreSQL migration verification

PostgreSQL 17.12 ran the full Alembic chain from a fresh schema and from a pre-Demo-counting revision with synthetic historical orders. Tests verified retained audit rows, transactional rollback of a refused downgrade, and one-time approval claims across transactions with overlapping snapshots. Wheel-installed migrations passed against the same isolated server. An offline cluster archive restored all three sample orders and six audit events into a new PostgreSQL directory. Production ownership and recovery on the deployment environment remain open, and GitHub Actions has yet to run the new service job. [Migration evidence](BUILD_REPORT_POSTGRESQL_SCHEMA.md)

The public market CLI opened PostgreSQL through libpq. The actual HTTP process reported degraded persistence during a database stop, then returned to ready after restart and another fixture tick. Concurrent admission and dispatch claims used a real PostgreSQL ledger. The 17.12 client tools also restored a logical archive to a different isolated cluster with original order, audit and sequence evidence. The complete workspace check and repeat dependency audit passed. [Runtime and logical recovery evidence](BUILD_REPORT_POSTGRESQL_RUNTIME.md)

The synthetic-paper CLI and its private capability broker now run on PostgreSQL. Separate processes using different service aliases competed for the same database lock. Terminating the lock backend protected the first runtime and left one original filled receipt available to its successor. Restarting an entire isolated PostgreSQL cluster produced the same protection. The actual paper broker exported committed order and risk counts to a loopback OTLP receiver. [Paper ownership and recovery evidence](BUILD_REPORT_POSTGRESQL_PAPER_OWNER.md)

The Testnet owner, protective control CLI, and strategy approvals now share a PostgreSQL ledger and retain their prior SQLite launch options. Sandbox tests verified mutual exclusion, native fills, cancellation, reductions, full close, freeze and replay. Terminating the owner after native preparation but before send preserved the order identity for reconciliation. The built DSH Host completed a PostgreSQL-backed strategy run through the existing capability path. A logical restore upgraded a distinct cluster to revision 0025. [Testnet ownership and recovery evidence](BUILD_REPORT_POSTGRESQL_TESTNET_OWNER.md)

Demo and Mainnet owners now also select PostgreSQL through libpq and keep exclusive leases across database aliases. Nautilus Sandbox process tests verified protected teardown after losing the lease during order preparation, recovery with the original identity, Demo order and cancellation, and Mainnet authorization, reduction and emergency cancellation. The built DSH Host participated in the PostgreSQL acceptance matrix. Production database cutover, remaining SQLite research launch paths, authenticated venue acceptance and hosted CI are open. [Demo evidence](BUILD_REPORT_POSTGRESQL_DEMO_OWNER.md) · [Mainnet evidence](BUILD_REPORT_POSTGRESQL_MAINNET_OWNER.md)

The PostgreSQL migration CLI now confirms the database, schema and starting revision and checks the new revision inside the Alembic transaction. A checksum-verified logical archive was restored to a distinct PostgreSQL 17.12 cluster and upgraded with the new CLI. Orders, audit events, sequences and append-only guards survived. [Migration and restore evidence](BUILD_REPORT_POSTGRESQL_MIGRATION_COMMAND.md)

The model registry CLI and the Lab's read-only model source now accept a PostgreSQL service. Concurrent registration returned one version and one evidence receipt, and the Lab's source connection rejected writes. Scheduled research, prospective trial launchers and the Lab's result artifact store retain SQLite. [Model registry evidence](BUILD_REPORT_POSTGRESQL_MODEL_REGISTRY.md)

Scheduled reviews, prospective strategy and model trials, and the Lab result store now support PostgreSQL. The research acceptance checked publication against an active database lease, resumed the original review window after a terminated lease, retained native paper receipts and funding, and rejected a result destination alias that pointed to the market database. [Research runtime evidence](BUILD_REPORT_POSTGRESQL_RESEARCH_RUNTIME.md)

### 2026-11-24 Native strategy runtime telemetry

The Testnet owner exposes sampled strategy readiness and the current generation's durable request phase. The official Collector decoded an actively evaluating sandbox request, the recovered observe-only state, and shutdown. The fixture recovered the original fill and rejected new requests under the previous grant. The full Python suite with built Host probes passed 802 tests. The Bybit Demo native execution and recovery path, authenticated exchange acceptance, the Oxfmt gate, and hosted CI remain open. [Strategy telemetry evidence](BUILD_REPORT_NATIVE_STRATEGY_TELEMETRY.md) · [Demo design](../features/DESIGN_NATIVE_BYBIT_DEMO.md)

### 2026-11-25 Bybit Demo reconciliation and DSH account book

The Demo owner verifies a separate signed identity, fences reconciliation by generation and serves its book through a dedicated loopback broker. The built DSH Host reads fixture wallet, position and order evidence through the generated SDK and denies Demo reads from another Profile. The migration backup restored the previous Testnet and Mainnet rows unchanged. The full Python suite passed 806 tests, and the final Demo fixture with the built Host passed 4 focused checks. Official Bundle lifecycle preserved disposable Profile state. Native Demo orders, installed Web Demo observation, venue-authenticated acceptance, the Oxfmt gate and hosted CI remain open. [Demo evidence](BUILD_REPORT_NATIVE_BYBIT_DEMO.md)

### 2026-11-25 Authorized Demo IOC entry and recovery

The Demo owner accepts one independently framed IOC limit order and uses the shared risk and dispatch ledger. The Nautilus sandbox lost the native transport after handoff and recovered the original order from later fixture reports. The built DSH Host read the original receipt, and replay did not rearm the runtime. A separate signed fixture with transfer scope could not start the native node. The Demo metrics migration recovered the audit ledger and rebuilt the bounded session counts. The full Python regression passed 810 tests. Independently authorized Demo cancellation, installed Web Demo observation, authenticated exchange acceptance, formatting and hosted CI remain open. [Native Demo order evidence](BUILD_REPORT_NATIVE_BYBIT_DEMO_ORDER.md)

### 2026-11-25 Separately authorized Demo cancellation

The protected Demo owner can journal and hand off one cancellation of an existing managed order. Signed scope and the Nautilus cache must agree on the venue order and its outstanding quantity. After a sandbox transport failure, a new observation capability read the same order and recovered its terminal cancellation report. Replay and request ID conflict checks kept the original journal and avoided another native launch. The official Bundle lifecycle verified registration and cleanup of the two Demo receipt tools. The full Python regression passed 812 tests. Venue-authenticated acceptance and installed Web Profile interaction remain open. [Cancellation evidence](BUILD_REPORT_NATIVE_BYBIT_DEMO_CANCEL.md)

### 2026-11-25 Oxfmt gate and installed Demo Web Profile

The frozen workspace runs Oxfmt over 205 handwritten sources, and a disposable formatting regression exercised its failure path. CI runs the same Verify Gate, an Nx affected build and the built Host to Demo integration. Local gates passed including the 812-test Python regression, the nine-test Demo target and the 23-test Testnet target. The official CLI installed the Bundle into an isolated Web Profile, where the browser displayed the reconciled Demo fixture book, then removed the Bundle. Venue-authenticated execution and hosted CI for the current worktree remain open. [Formatting and Web Profile evidence](BUILD_REPORT_WORKSPACE_FORMAT_GATE.md)

### 2026-11-25 Workspace developer commands and PostgreSQL baseline

The four root developer commands are wired to the workspace build and verification paths. An isolated Git repository and stock Lefthook exercised sensitive-path and format rejection before accepting a clean fixture commit. The Nx graph contains nine projects, and the full local check ran 812 Python tests. A disposable PostgreSQL 17.12 cluster reproduced the first migration incompatibility at revision 0006 and verified transaction rollback. PostgreSQL production runtime and backup recovery, venue-authenticated execution, and hosted CI for the current worktree remain open. [Command, hook and database evidence](BUILD_REPORT_WORKSPACE_COMMANDS_AND_HOOKS.md)
