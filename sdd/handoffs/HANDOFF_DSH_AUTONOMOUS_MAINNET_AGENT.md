# Handoff · DSH autonomous Mainnet agent

| Attribute | Value |
| --- | --- |
| Feature | `DSH_AUTONOMOUS_MAINNET_AGENT` |
| Objective | Run reviewed strategies unattended within a bounded Mainnet grant. Verify signed reads and protection before the user submits the first real order locally. |
| Status | Bundle 1.8.3 remains installed. Current signed preflight, protected private reconciliation and the first user-submitted order remain pending. Keep scheduling disabled. |
| Last session | 2026-12-12 |
| Source | Local work on `codex/bybit-ai-quant-sdd` at `85a2dbe`, Bundle 1.8.3, engine 0.5.4, execution 0.1.1, quant-data 0.2.2 and Alembic `0035_mainnet_proposal_timing`. [Draft PR #1](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1) |
| Records | [Define](../features/DEFINE_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Design](../features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Build](../reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [OAuth](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md) |

## Local distribution and remaining acceptance on 2026-12-12

- Local ZIP SHA-256 is `779b8d3e107c14dbe009ccf63310308f399fefac61707aaa5d889bed305a241c`. DSH 0.2.2-rc.5 passed the complete disposable-Profile lifecycle. The workspace gate passed with 1,249 Python tests and 83 skips. All 81 opt-in cases passed together on a fresh retry. The remaining two SQLite parameters explicitly skip PostgreSQL ownership checks.
- Use the [verified download](../reports/ACCEPTANCE_1_8_3_2026-12-12.md) and [wheel-only instructions](../../docs/runbooks/mainnet-reconciliation-owner.md#run-from-the-verified-download). Install all six wheels together. An older execution 0.1.0 could leave the launcher unable to import its proxy even when the operator used a direct connection. The current Desktop Profile and rollback archive were left in place.
- No fresh local OAuth selection was detected. Confirm replacement of the retired signing key for the existing subaccount before linking. Follow the [local comparison and signed preflight](../../docs/runbooks/mainnet-reconciliation-owner.md#resume-oauth-after-a-signing-credential-is-disclosed). Browser consent alone cannot demonstrate key replacement. Keep secrets out of chat and logs.
- At 22:47 Singapore time, the BTCUSDT minimum at the public mark was about 48.07 USDT before fees at 1×. This exceeded the acceptance budget. Recheck contract rules, signed available margin, fees, risk limits and the reviewed symbol before any user-operated first order. No symbol, leverage or grant changed. These observations were made before the Git push.

## Runtime and network evidence on 2026-12-09

- Connect in the open Desktop Bybit Settings panel. The Host now uses DSH's documented HTTPS proxy configuration and displays public quotes and 180 candles. Settings still offers **Connect with Bybit OAuth**. The older OAuth records are expired and no usable refresh token was found. The operator has yet to select the replacement account credential locally. [Runtime and network results](../reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md#mainnet-runtime-and-network-checks-on-2026-12-09)
- Use `--proxy-url` with the existing local HTTP CONNECT endpoint for both native commands. The new route reached the pinned Bybit HTTPS endpoint, private WebSocket upgrade and Nautilus public clients without authentication. The native owner also reconciles and shuts down with a saturated log pipe in the isolated test. [Run the signed preflight](../../docs/runbooks/mainnet-reconciliation-owner.md#run-the-signed-preflight)

## Desktop 1.8.3 and signed acceptance on 2026-12-09

- The official DSH CLI replaced the product while the Desktop Host was stopped. After restart DSH reported Bundle 1.8.3 enabled and running and the dashboard opened in Mainnet. The installed manifest, patch and both entries matched the verified archive. The prior archive, credential vault, managed patch, non-product package sources and 11 Bybit state files passed preservation checks. [Desktop and OAuth checks](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-12-09-桌面发行与主网验收)
- A new attempt from the Desktop Settings button reached the masked access-token fallback. It was canceled locally before opening the provider page. The UI lacked a completed managed OAuth account and no fresh signed credential was found in the local sources. Browser consent still needs local UID selection and native-owner linking. [OAuth runbook](../../docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)
- The 45 focused SQLite and PostgreSQL process checks passed with the built DSH Host and Nautilus sandbox. Dependency and secret scans passed. Local commit `85a2dbe` and the workspace's Desktop relay correction are ahead of the draft's `71e3341`. [Commands and release status](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-12-09-桌面发行与主网验收)
- The local engine launcher accepts `--replaces-credentials-file` on preflight and protected start when the owner retains an archived record. If OAuth returned the same signing key, the launcher exits locally before the signing process can start. The current workspace passed the credential and preflight regression and built the engine wheel. [Replacement key checks](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#主网签名-key-在本机核验更换)
- Public Mainnet checks at 19:15 UTC on 2026-12-08 put the BTCUSDT minimum executable size at about 47.64 USDT before fees under the 1× risk calculation. Any alternate contract needs separate review of size and fees against signed available margin. This price check granted no authority. The SQLite ledger passed integrity and has zero commands, command events and strategy requests.

## Mainnet OAuth handoff on 2026-12-09

- Local DSH Settings can accept a short-lived Bybit access token when the browser does not return to the PKCE callback. The operator selects the already verified UID. The separate Mainnet launcher accepts a one-use link in Settings and writes a new encrypted local credential source for GET-only preflight. Workspace, DSH Plugin Manager lifecycle and cross-language checks passed. [OAuth verification](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-12-09-本机-oauth-与主网交接)
- Public Bybit APIs reported BTCUSDT as trading and requiring at least 0.001 BTC. At the observed quote this was 47.53420 USDT before fees under the owner's 1× margin calculation. The protected ledger passed integrity at Alembic revision 0035 with no command or proposal rows.

## Release and verification on 2026-12-08

- The Demo process CI correction fixes an order projection assertion across independently refreshed snapshots. The uncached Demo suite and isolated built-Host Mainnet proposal suite passed locally. Check the CI run for the current PR head before using its download. [Verification commands](../reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md#demo-process-ci-correction-on-2026-12-08) · [PR checks](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1/checks)
- CI run `48048873134` passed all blocking jobs for PR head `4f86d81`. The merge checkout and manifest were clean, `SHA256SUMS` matched all 10 payloads, and the official Plugin Manager lifecycle passed for the downloaded Bundle 1.8.2. The public Testnet probe remains the workflow's non-blocking failure. [CI and artifact evidence](../reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md#remote-ci-and-artifact-verification-on-2026-12-08)
- The Mainnet dashboard shows durable proposal queue depth, age, strategy version, risk vetoes and reconciliation age. The owner reads the committed account and matching snapshot together. A built-Host process test verifies that a just-committed revision does not interrupt a valid cycle.
- `pnpm run verify` exited 0. The full locked offline Python suite passed 1,226 cases and skipped 83. SQLite and PostgreSQL 17 process tests passed all 36 schema, order, partial-fill, exit, stop and recovery cases using the built Host and Nautilus sandbox.
- DSH 0.2.2-rc.5 exercised installation, upgrade, rollback and removal for the 1.8.2 candidate in disposable Profiles. The official DSH CLI updated the stopped desktop Profile and Electron confirmed 1.8.2 running. The previously enabled configuration layer and all 11 existing state files were preserved. [Upgrade and rollback](../../docs/runbooks/dsh-bundle-upgrade.md)
- The local operator ledger is at Alembic 0035 with an independently restored 0034 backup. Public Mainnet time and BTCUSDT instrument requests returned Bybit code 0, and the local order and proposal tables remain empty. [Verification and backup evidence](../reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md)

## Recovery verification on 2026-12-07

- The built Host recovered after a process kill between checkpoint persistence and proposal transmission. The owner closed the unused ID and refused a delayed POST under the still-active fixture grant. An admitted request kept its original receipt through owner restart. The separate SQLite and PostgreSQL proposal and schema run passed 21 cases.
- The official DSH 0.2.2-rc.5 Plugin Manager installed Bundle 1.8.1 and exercised upgrade, rollback and removal in disposable Profiles. Managed OAuth and private state fixtures were preserved.
- The local Mainnet SQLite ledger was backed up and migrated from 0033 to 0034 after the same upgrade passed on an independent copy. Its checksum-verified backup restored at 0033 in isolation, and the upgrade preserved all existing rows.
- The desktop Plugins panel installed and enabled the verified 1.8.1 archive and restored the previous market configuration layer. The managed patch and all 11 Bybit state files matched the pre-upgrade snapshot. The scheduler is off and the Profile has no Mainnet owner binding. The 1.8.0 archive remains available for rollback. [Upgrade runbook](../../docs/runbooks/dsh-bundle-upgrade.md)
- The final Verify Gate exited 0. The locked offline Python suite passed 1,220 cases and skipped 86. The separate process and migration suite passed 21 SQLite and PostgreSQL cases. Bybit Mainnet's public clock and instrument endpoints returned code 0 and reported BTCUSDT as a trading USDT perpetual.

## Earlier 1.8.0 verification on 2026-12-07

- Workspace, offline Python, security, Bundle lifecycle and installed operator CLI checks passed. The operator command requires typed confirmation and recovers the original filled receipt in sandbox. [Prior command evidence](../reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Operator handoff](../../docs/runbooks/mainnet-reconciliation-owner.md#verify-the-first-mainnet-order-locally)
- The earlier signed preflight accepted exactly `ContractTrade.Order`, `ContractTrade.Position` and `Derivatives.DerivativesTrade` after the user-authorized scope update. The account had positive USDT margin and zero positions and orders. With observation authority only, the protected owner reconciled over its private stream and shut down on SIGTERM.
- A new browser callback retrieved the same retired V5 signing key. Resume signed verification after Bybit reissues the V5 pair for the existing AI subaccount. [OAuth recovery](../../docs/runbooks/mainnet-reconciliation-owner.md#resume-oauth-after-a-signing-credential-is-disclosed)

## Acceptance remaining

1. Retrieve a replacement V5 signing credential through the existing AI subaccount's OAuth connection. Use local DSH Settings and `pnpm mainnet:owner link-dsh` to provision the native owner. Keep `aiBackgroundLoopEnabled: false` during signed GET-only preflight and protected startup. [OAuth recovery and preflight](../../docs/runbooks/mainnet-reconciliation-owner.md#resume-oauth-after-a-signing-credential-is-disclosed)
2. Verify that the reviewed symbol's minimum executable order fits the signed available margin and policy limits before activation. The local operator matches the first order's stable request ID to venue acceptance and fill, approves the reduce-only exit, then restarts the owner and verifies receipt and signed-book recovery.
3. The draft PR currently tracks the prior verified Bundle 1.8.2 download. Blocking CI and the artifact job passed for that version. The 1.8.3 Desktop candidate is built locally. Refresh the draft's CI and artifact evidence when the requested acceptance is complete and the branch is pushed. [Draft PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

## Operational details

- Historical `permissions_unknown_or_excessive` responses came from the earlier OAuth grant with wallet scopes. The earlier signed check accepted the exact reviewed Unified-account combination after the authorized scope update. The repaired loopback 403 remains covered by regression tests.
- Recovery reconciles the original request in the new generation. A fresh grant is needed to resume trading after a generation change or expiry.
- Use `install_bundle` while the desktop Plugin Manager is available. The stopped desktop Host can also be upgraded with the official DSH CLI. Preserve user state and use the supported configuration surface for observation. [Upgrade runbook](../../docs/runbooks/dsh-bundle-upgrade.md)
- Keep the 1.8.2 rollback archive and pre-upgrade private desktop Profile snapshot for the rollback window. The Build reports record the 1.8.2 and 1.8.3 Bundle digests.

## Resume

```text
Continue DSH_AUTONOMOUS_MAINNET_AGENT in /Users/litlesnow/Desktop/Project/幻方量化/bybit-quant on codex/bybit-ai-quant-sdd. Read sdd/handoffs/HANDOFF_DSH_AUTONOMOUS_MAINNET_AGENT.md, sdd/features/DEFINE_DSH_AUTONOMOUS_MAINNET_AGENT.md, sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md and the Build Report. Preserve the existing working tree.

1. The operator-controlled persistent database is `~/.bybit-quant-mainnet/mainnet-owner.sqlite`. It is at `0035_mainnet_proposal_timing` and has a checksum-verified 0034 backup. Keep credentials outside the repository.
2. When Bybit can reissue the signing credential for the existing AI subaccount, retrieve it through local OAuth and verify it with the signed GET-only preflight in `docs/runbooks/mainnet-reconciliation-owner.md`. Start the owner with observation only and verify `protected: true`, complete reconciliation and `order_submission_allowed: false` before configuring the reviewed control and order sockets for local takeover.
3. Keep `aiBackgroundLoopEnabled: false`. If the user performs the first order, retain the stable request ID, venue receipt, fill evidence, reduce-only exit receipt and post-restart reconciliation evidence. Do not enable the unattended loop until those checks pass.
4. Retain the verified Bundle and rollback archive outside the checkout and use the draft PR's run for versioned source and package evidence.
```
