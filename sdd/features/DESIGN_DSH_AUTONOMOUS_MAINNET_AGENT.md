# DESIGN: DSH Autonomous Mainnet Agent

## Architecture

The DSH Host owns scheduling, Agent context and local Profile coordination.
The Python Mainnet owner owns credentials, private streams, reconciliation,
Nautilus and the durable order ledger. A local capability-scoped API carries a
versioned `MainnetStrategyRequest` from Host to owner.

The request contains only a request ID, session ID, reviewed symbol set,
strategy ID/version, evidence digest, target exposure and cycle metadata. It
contains no credential material. The proposal revision is retained for audit.
The owner derives an order from fresh signed account and market evidence.

The Mainnet owner receives an explicit versioned strategy roster through its
private launcher policy. It binds that roster to each activation digest and
offers an immutable strategy plan over a capability-scoped API. The Agent may
choose an item from that plan or abstain. It cannot introduce strategy code,
versions, symbols, or target exposure outside the plan. The owner checks that
the request references the same plan roster, generation and activation grant.
The submitted plan revision remains an audit input. Intake binds the request to
the latest complete revision under the account write fence. The owner records
the revision used for dispatch and rejects a final revision or transport race.

## Live scheduler contract

`aiBackgroundEnvironment` gains `live`. The scheduler accepts it only when
the Profile is `env: live`, a live owner observation/control binding exists,
and a live automation grant is current. It uses a dedicated prompt and tool
allow-list. The model may read current evidence and submit one bounded
strategy proposal per cycle. The scheduler persists cycle identity before
dispatch and reconciles the request after restart.

## Owner contract

The owner exposes authenticated strategy request and receipt endpoints beside
the existing Mainnet control endpoints. The request handler checks session,
generation, grant, strategy approval, symbol scope and idempotency, then stores
the proposal and intake-bound revisions. The owner loop plans a target transition,
records the dispatch revision, invokes the existing `MainnetNativeExecution`, and
records the final venue state. Uncertain state blocks new entries until signed
order lookup and private events settle it.

Same-direction reductions and flattening map to one reduce-only IOC limit. The
owner caps quantity by the target delta, current signed position, maximum
notional, market depth, contract maximum and quantity step, then rechecks the
position immediately before Nautilus enqueue. Opposite-side targets are refused
until a later cycle observes a flat position.

## Safety and recovery

### Control probe drift on 2026-12-12

The SQLite sandbox recorded a grant at revision 10, an incomplete order
lookup and invalidation at 99, then a filled order at 100. The built-Host
probe expected active authority after the fill. A later receipt must never
restore an invalidated grant. In `apps/dsh-plugin/test/mainnet-control-process.ts`
exercise rejection of a stop while the grant is provably active, before
dispatch. After settlement, check that a rejected stop preserves the observed
authority, including its original expiry or protected state. An approved stop
must still leave entry disabled. Retain the existing durable replay and
single-grant assertions. No runtime timeout, admission or policy change.

The focused retry also timed out waiting for the new interpreter's first
snapshot. In `python/apps/quant-engine/tests/test_bybit_mainnet_control_process.py`
use the suite's existing cold-start timeout for the first status from each
new process, as in the ownership-loss case. Keep the normal interval for
later observations from an already running process.

The live grant is bounded by absolute expiry, maximum duration, maximum order
notional, maximum total exposure, daily loss, drawdown, symbol scope and
strategy version. A stop or emergency action revokes entry and retires the
native runtime. Lease loss, stale evidence, private-stream gaps, policy expiry
and database errors fail closed. Recovery reuses the original request ID and
never invents a replacement order identity.

Operator rollback disables the live scheduler, revokes the current grant,
restores a previously reviewed owner policy containing the last known-good
strategy roster, restarts into a protected generation and requires a fresh
grant before scheduling resumes. The owner policy file is retained outside
the managed DSH Profile and is never overwritten by Bundle upgrades.

## Observability

Reuse the existing owner status projection and add live scheduler state,
proposal queue, request age, last decision status, strategy version, risk
veto count and reconciliation outcome. The Mainnet owner computes the age of
the matching signed snapshot at status refresh and omits the measurement when
no snapshot belongs to the current generation and revision. The Client renders
the optional field so it can observe an older owner. Metrics must not contain API keys,
secrets, raw OAuth tokens or untrusted model prose.

The 1.8.1 verification found that the DSH Mainnet card displayed private,
market and execution queues, while the durable strategy queue, latest proposal
age and version, and session risk veto total had no display. The Host requests
the optional `strategy_activity` status extension. The owner reads the depth
for its current generation, the latest timestamped proposal and its committed
command state, and the session-wide admission rejection total. The ledger adds
an intake timestamp at the first admission of a request. Existing rows retain
their original receipts and have no inferred timestamp. Replays keep the
original intake time. Older Hosts receive the original status shape through the
unparameterized endpoint, and newer Hosts can still read older owners.

The strategy store owns the read queries and returns a bounded projection.
The owner shares that projection between the dashboard and telemetry. Numeric
OTLP gauges cover the current queue depth and latest proposal age. The existing
order metrics continue to supply the durable risk counter. Strategy identifiers
and versions appear only on the capability-scoped status surface.

The built-Host acceptance intermittently lost its second entry-gate check
while a valid grant was still active. Between the database commit and the
reconciliation coroutine resuming, status combined the new account revision
with the previous in-memory snapshot. Read the account and its snapshot
together from the committed ledger, then check current transport and control
state. The process test holds a fixture poll immediately after commit to
verify that the read stays ready across this interval.

An unattended owner must keep reconciling and close cleanly if its CLI status
pipe fills. A synchronous stdout flush reproduced a loopback HTTP stall. Write
the Mainnet CLI's advisory JSON observations from a dedicated writer with one
replaceable pending observation and a bounded shutdown flush. The capability
endpoint, metrics and durable audit use their existing sources. Test with a
pipe that is full at launch and remains unread through shutdown.

| Path | Purpose |
| --- | --- |
| `python/packages/quant-data/alembic/versions/0035_mainnet_proposal_timing.py`, `python/packages/quant-data/src/quant_data/{mainnet_strategy_store,native_strategy_models}.py` | Preserve intake time and project strategy activity from the existing ledger |
| `python/apps/quant-engine/src/quant_engine/{bybit_mainnet_owner,bybit_mainnet_status,operator_telemetry}.py` | Publish optional strategy activity and numeric metrics through the existing observation boundary |
| `python/apps/quant-engine/src/quant_engine/{native_process_output,telemetry_adapters,bybit_mainnet_owner,bybit_owner_bootstrap,bybit_demo_launcher}.py` and `python/apps/quant-engine/tests/test_bybit_mainnet_{owner,status_output}.py` | Decouple Mainnet CLI status writes from the owner loop and verify progress and shutdown with a saturated pipe. Preserve the Demo and Testnet status writers. |
| `contracts/openapi/quant-mainnet.v1.json`, `packages/ts/quant-api-client/src/{mainnet,generated/mainnet-paths,generated/mainnet-schema}.ts`, `apps/dsh-plugin/src/{client-mainnet,client-assets}.ts` | Read and display validated activity in the DSH status card |

### Mainnet connections through a local proxy

The installed Desktop could load public Mainnet data after inheriting DSH's
official HTTPS proxy settings. The separate native owner still pinned its
WebSockets to a direct connection. On the operator machine, direct Bybit
private, trade and public upgrades timed out. Those same endpoints upgraded
through the system's existing local HTTP proxy without authentication frames.

The operator's native CLI binds an optional `--proxy-url` for preflight and
startup. Validate a credential-free loopback HTTP authority at the process
boundary. The selected route is explicit for the Mainnet signed GET transport,
private reconciliation stream and the two Nautilus client configurations. Keep
the venue origins, redirect rejection and TLS verification in their existing
transport layers. The binding and approval digests describe account and order
authority, so they do not incorporate the proxy. DSH uses its own documented
launch environment for OAuth and public reads.

| Path | Purpose |
| --- | --- |
| `python/packages/quant-execution/src/quant_execution/{bybit_proxy,bybit_read_transport,bybit_account,bybit_native_node}.py` | Validate the explicit CONNECT route, use it for pinned Mainnet HTTPS and give it to Nautilus. |
| `python/apps/quant-engine/src/quant_engine/{bybit_mainnet_bootstrap,bybit_mainnet_owner,bybit_mainnet_execution,bybit_private_stream,bybit_websocket}.py` | Forward the operator route across preflight, reconciliation and authorized native startup. |
| `python/apps/quant-engine/tests/test_bybit_mainnet_launcher.py` and proxy tests | Check CLI forwarding, the pinned CONNECT route, the private WebSocket arguments and both Nautilus configurations. |

## File manifest

| Path | Purpose |
|---|---|
| `apps/dsh-plugin/src/lib/host-config.ts` | Add explicit live scheduler configuration and safe defaults |
| `apps/dsh-plugin/src/lib/ai-scheduler-contract.ts` | Extend live state and request receipt contracts |
| `apps/dsh-plugin/src/lib/ai-agent-services.ts` | Live prompt and proposal-only allow-list |
| `apps/dsh-plugin/src/lib/ai-scheduler.ts` | Live eligibility, checkpoint and recovery wiring |
| `apps/dsh-plugin/src/lib/engine-mainnet.ts` | Authenticated live strategy request client |
| `packages/ts/quant-api-client/src/mainnet-control.ts` | Capability-scoped live strategy request and receipt client |
| `contracts/openapi/quant-mainnet.v1.json` | Versioned live request and receipt contract |
| `apps/dsh-plugin/src/prompts/bybit-quant/background-mainnet/LOOP_SPEC.md` | High-risk live loop contract and verifier |
| `apps/dsh-plugin/src/prompts/bybit-quant/background-mainnet-v1.ts` | Versioned live proposal-only prompt |
| `apps/dsh-plugin/src/host-tools-engine.ts` | Live proposal and receipt tools |
| `apps/dsh-plugin/src/host-tools-trading.ts` | Keep the shared Mainnet observation tool as the single status registration |
| `apps/dsh-plugin/src/host-tools-ai.ts` | Prevent Testnet research evidence from entering a live brief |
| `apps/dsh-plugin/src/lib/native-tool-output-schema.ts` | Expose generated Mainnet proposal DTOs through strict DSH tool schemas |
| `packages/ts/quant-api-client/src/native-tool-schema.ts` | Resolve generated Mainnet proposal DTOs for tool contracts |
| `apps/dsh-plugin/src/host-runtime.ts` | Bind live owner and scheduler services |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_control_api.py` | Strategy request/receipt API |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_control.py` | Durable request intake and owner-loop dispatch |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_strategy.py` | Plan validation, bounded target mapping and Mainnet dispatch |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_policy.py` | Bind the reviewed strategy roster to the live owner policy |
| `python/packages/quant-data/src/quant_data/mainnet_strategy_store.py` | Durable strategy request, plan and receipt records |
| `python/packages/quant-data/src/quant_data/models.py` | Mainnet request audit model |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_execution.py` | Reuse final risk/Nautilus dispatch boundary |
| `python/apps/quant-engine/tests/test_bybit_mainnet_autonomous.py` | Proposal process, reduction caps, stale-position refusal and recovery coverage |
| `apps/dsh-plugin/test/ai-mainnet-loop.ts` | Host live eligibility, allow-list, prompt and recovery coverage |
| `python/packages/quant-data/alembic/versions/0032_mainnet_strategy_audit.py` | Mainnet strategy request audit fields and migration |
| `python/packages/quant-data/alembic/versions/0033_mainnet_revision_audit.py` | Preserve proposal, intake-bound and dispatch reconciliation revisions |
| `python/packages/quant-data/src/quant_data/native_strategy_models.py` | Map additive Mainnet revision audit fields |
| `python/packages/quant-data/src/quant_data/mainnet_strategy_store.py` | Atomically bind current evidence and persist dispatch revision |
| `sdd/reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md` | Evidence and remaining real-order acceptance |
| `apps/dsh-plugin/package.json` | Bundle metadata and lifecycle/test entry points |
| `apps/dsh-plugin/cordis.patch.yml` | Managed Host configuration defaults and live opt-in surface |
| `apps/dsh-plugin/src/client-assets.ts` | Client status and dashboard assets for live readiness |
| `apps/dsh-plugin/src/client-mainnet.ts`, `apps/dsh-plugin/test/client-mainnet.ts` | Show the owner-reported reconciliation age and check compatibility with older owners |
| `docs/runbooks/mainnet-reconciliation-owner.md` | Owner migration, proposal capability socket and unattended loop setup |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_order_cli.py` | Preview an operator's first order in a local terminal and query its durable receipt through the existing order capability |
| `python/apps/quant-engine/pyproject.toml` | Publish the local order command in the engine wheel |
| `python/apps/quant-engine/tests/test_bybit_mainnet_control_process.py` | Verify operator confirmation, native handoff, denial after stop and read-only receipt recovery after owner restart |
| `docs/runbooks/dsh-bundle-upgrade.md` | Mainnet owner migration minimum and rollback requirements |
| `apps/dsh-plugin/src/client-readiness.ts` | Client readiness and protected Mainnet state projection |
| `apps/dsh-plugin/src/client-settings-strings.ts` | Localized live settings labels |
| `apps/dsh-plugin/src/client-settings.ts` | Client settings model for live scheduler controls |
| `apps/dsh-plugin/src/client-types.ts` | Client DTO types for live scheduler state |
| `apps/dsh-plugin/src/host-panel.ts` | Host status panel rendering and live state reasons |
| `apps/dsh-plugin/src/host-settings-panel.ts` | Host settings projection for live configuration |
| `apps/dsh-plugin/src/settings-panel-contract.ts` | Settings contract additions for live environment |
| `apps/dsh-plugin/src/host-tools-ai.ts` | Research evidence boundary for live prompts |
| `apps/dsh-plugin/src/host-tools-engine.ts` | Live proposal and receipt tool registration |
| `apps/dsh-plugin/src/lib/ai-scheduler-checkpoint.ts` | Durable live cycle checkpoint metadata |
| `apps/dsh-plugin/src/lib/host-config.ts` | Host configuration parsing and safe live defaults |
| `apps/dsh-plugin/src/lib/native-tool-output-schema.ts` | Strict live proposal output schemas |
| `packages/ts/quant-api-client/src/generated/mainnet-paths.ts` | Generated Mainnet API paths |
| `packages/ts/quant-api-client/src/generated/mainnet-schema.ts` | Generated Mainnet request/receipt schemas |
| `packages/ts/quant-api-client/src/index.ts` | Public API exports for Mainnet control |
| `packages/ts/quant-api-client/src/native-tool-schema.ts` | Generated schema resolution for Host tools |
| `packages/ts/quant-api-client/src/validation.ts` | Runtime validation for live request DTOs |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_bootstrap.py` | Owner bootstrap wiring for strategy store |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_owner.py` | Owner lifecycle integration for live loop |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_status.py` | Owner status projection for live metrics |
| `python/apps/quant-engine/src/quant_engine/paper_config.py` | Shared config defaults kept compatible with live profiles |
| `python/packages/quant-data/src/quant_data/mainnet_dispatch_ledger.py` | Durable Mainnet command correlation |
| `python/packages/quant-data/src/quant_data/native_strategy_store.py` | Backward-compatible Testnet request persistence |
| `python/packages/quant-data/tests/test_command_ledger.py` | Ledger regression coverage |
| `python/packages/quant-data/tests/test_migrations.py` | Migration and legacy schema coverage |
| `python/packages/quant-data/tests/test_postgresql_migrations.py` | Verify the migration CLI reaches the current Alembic head and preserves existing account data |
| `python/packages/quant-data/tests/test_reconciliation_store.py` | Reconciliation compatibility coverage |
| `README.md` | English setup, lifecycle and live acceptance documentation |
| `README.zh-CN.md` | Chinese setup, lifecycle and live acceptance documentation |
| `contracts/openapi/quant-mainnet.v1.json` | Versioned Mainnet strategy request/receipt contract |
| `pnpm-workspace.yaml` | Dependency override for the audited minimatch security fix |
| `pnpm-lock.yaml` | Locked dependency resolution for the audited override |
| `sbom.cdx.json` | Generated TypeScript dependency SBOM |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_target.py` | Keep signed-position target sizing independent of transport |
| `python/packages/quant-data/src/quant_data/{orm_base,native_strategy_models}.py` | Share one Alembic metadata registry and keep the compatibility imports within the source size limit |
| `python/packages/quant-data/src/quant_data/mainnet_authorization_contracts.py` | Bind the reviewed roster to the canonical signed approval, preserving historical digests |
| `apps/dsh-plugin/src/host-tools-trading.ts` | Show the approved strategies in the one-time activation dialog |
| `python/apps/quant-engine/tests/test_bybit_mainnet_{launcher,exit_process,proposal_process}.py` | Exercise the owner launcher, signed position evidence, process restart and native fills |
| `apps/dsh-plugin/test/mainnet-proposal-process.ts` | Drive scheduled proposals through the built Host against the isolated owner |
| `python/apps/quant-engine/tests/test_bybit_mainnet_autonomous.py` | Verify stale plan binding and idempotent retry identity |
| `apps/dsh-plugin/src/lib/ai-scheduler-cycle.ts` | Keep the cycle pending until the original command reaches a terminal state |

The standalone OAuth `connect` command in `apps/dsh-plugin/scripts/bybit-oauth.ts` and
`src/lib/bybit-oauth.ts` exchanges the current in-memory PKCE callback immediately.
The standalone encrypted record supports an access-only grant, as the DSH-managed
flow does. A grant without a refresh token needs new browser consent after expiry.
If Bybit renews only the access token, the existing refresh token keeps its original expiry.
Account selection encrypts the V5 signing pair issued by Bybit in a local `live`
credential file. The Mainnet launcher checks the selected UID before it passes
the pair to the owner via a private FIFO. The signed permission gate applies
equally to OAuth and other sources. `apps/dsh-plugin/test/oauth.ts` checks callback
isolation, token storage and expiry. The Mainnet launcher tests cover the encrypted
credential source and refusal of a mismatched OAuth UID.

### Unified account signed key admission

Bybit accepted the operator-approved removal of wallets and other permissions
and still reported `Derivatives.DerivativesTrade` alongside `Order` and
`Position`. The operator approved recognition of this exact signed combination.
Keep its interpretation in the existing Mainnet key-review function so startup,
private-stream authentication, reconciliation and risk reads share the same
rule. Check group names and values before translating the combination to the
existing contract permission projection. Empty groups are allowed and any
additional active group, unfamiliar value or duplicate scope fails this rule.
The normal projection and the existing identity, expiry, account mode,
instrument and live authorization checks apply. [Bybit Unified account scope](https://bybit-exchange.github.io/docs/v5/user/modify-sub-apikey)

| File | Purpose | Verification |
|---|---|---|
| `python/packages/quant-execution/src/quant_execution/bybit_mainnet_preflight.py` | Recognize the signed Mainnet combination at the common key-review boundary | Signed preflight and private-stream identity tests |
| `python/apps/quant-engine/tests/test_bybit_mainnet_preflight.py` | Cover the accepted combination, excess scopes, malformed lists, and repeat checks | Offline pytest with signed fixtures |
| `docs/runbooks/mainnet-reconciliation-owner.md` | Document the admitted Bybit permission shapes | Readback against the signed V5 response |

## Design constraints

All handwritten code remains TypeScript or strict Python, under 500 lines per
file. No raw credential crosses the DSH Agent boundary. No direct exchange
write is added to TypeScript. Existing Mainnet default-off behavior remains in
place until a live Profile explicitly configures the owner and grant.

## LLM Prompts

The live prompt is a high-risk loop. The model selects at most one target from
the immutable owner plan per cycle. The owner, independent risk evaluator and
venue reconciliation verify every proposal. The prompt never receives
credentials, raw private-stream data or an order transport capability.

## Owner polling and receipt recovery

Each successful poll commits a new reconciliation revision. A proposal carries
the plan revision as an audit input, but the owner accepts an older revision
when the request generation and active grant still match. The proposal store
locks the account row, verifies the latest complete snapshot and records that
latest revision as `entry_revision` in the same transaction. A future revision,
generation mismatch or missing complete snapshot is refused. Before dispatch,
the owner evaluates the target against a fresh complete revision in the same
generation and records that revision. The final Nautilus handoff requires the
same evaluated revision, active grant, private stream health and valid risk
reservation. A replay observes the original ledger identity even after expiry. DSH retains a
pending proposal until refusal or a terminal command state and resumes
scheduling after settlement.

### Recovery before proposal admission

The Host persists the request ID before it sends the proposal. A crash in
that interval leaves a checkpoint whose receipt lookup returns `404`. The
same lookup can race with delayed intake. The owner uses the existing Mainnet
account write fence for proposal intake and for abandoning a missing request.
If no request exists under that fence, it writes an audit record for the
session and original request ID. All later intake for that ID conflicts. If
intake wins the fence, the Host waits for the original receipt to settle.

The Host uses the proposal capability for both calls and validates the
session and request ID on the abandonment receipt. A missing route on an
older owner or an unconfirmed abandonment leaves the checkpoint pending.
The recovery call can run with the owner protected because it only closes an
unused ID. Alembic adds a separate table for that durable decision and leaves
existing proposal and order records intact. Downgrade guards preserve the
audit trail. The Host retains compatibility with existing checkpoints and
the read-only receipt API.

| Path | Purpose |
|---|---|
| `apps/dsh-plugin/src/lib/engine-mainnet.ts`, `apps/dsh-plugin/src/host-runtime.ts` | Resolve a saved request through the Mainnet owner before scheduling again |
| `packages/ts/quant-api-client/src/{mainnet-control,validation}.ts` and generated Mainnet contracts | Verify the owner response over the existing proposal capability |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_{control,control_api,owner}.py` | Provide scoped recovery and require the supporting schema |
| `python/packages/quant-data/src/quant_data/{mainnet_strategy_store,native_strategy_models}.py` | Serialize abandonment and admission on the account row |
| `python/packages/quant-data/alembic/versions/0034_mainnet_proposal_abandoned.py` | Add durable abandonment records |
| `python/packages/quant-data/alembic/versions/0035_mainnet_proposal_timing.py` | Add durable first-admission timestamps and refusal-to-drop downgrade protection |
| `apps/dsh-plugin/test/mainnet-proposal-process.ts`, `python/apps/quant-engine/tests/test_bybit_mainnet_proposal_process.py` | Kill the built Host before POST, recover the checkpoint, and test delayed intake under the same grant |
| Package manifests, `python/uv.lock`, both README pairs, release runbooks and SBOMs | Publish the paired Host, engine and schema versions with their dependency metadata |
