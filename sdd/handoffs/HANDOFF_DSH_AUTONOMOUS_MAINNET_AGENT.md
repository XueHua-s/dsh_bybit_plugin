# Handoff · DSH autonomous Mainnet agent

| Attribute | Value |
| --- | --- |
| Feature | `DSH_AUTONOMOUS_MAINNET_AGENT` |
| Objective | Run reviewed strategies unattended within a bounded Mainnet grant. Verify signed reads and protection before the user submits the first real order locally. |
| Status | Bundle 1.8.2 is running in the desktop Profile. Local workspace and isolated native process checks passed. Current signed preflight requires a replacement OAuth signing credential. The first real order remains for local user acceptance. |
| Last session | 2026-12-08 |
| Source | `codex/bybit-ai-quant-sdd`, Bundle 1.8.2, engine 0.5.2, quant-data 0.2.2 and Alembic `0035_mainnet_proposal_timing`. [Draft PR #1](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1) |
| Records | [Define](../features/DEFINE_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Design](../features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Build](../reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [OAuth](../reports/BUILD_REPORT_DSH_OAUTH_BRIDGE_2026-12-05.md) |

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

- `pnpm run verify` exited 0. The workspace passed build, formatting, lint, source type checks, Bundle metadata, SDK and unit checks.
- The full offline Python suite exited 0 with 1,219 passes and 86 skips. Upstream dependencies emitted deprecation warnings.
- The isolated Python owner/Host process subset exited 0 with 6 passing and 4 PostgreSQL cases skipped. A separate disposable PostgreSQL 17 run covered the migration CLI and the Mainnet proposal process tests. All 20 passed after fixing a stale expected Alembic head in the PostgreSQL test. The SQLite built-Host probe also passes after extending only its synthetic grant lifetime for contended CI startup.
- The packed 1.8.0 candidate passed install, upgrade, reject-and-restore, downgrade and removal through the official DSH 0.2.2-rc.5 Plugin Manager in disposable Profiles. Fixture credentials, OAuth bindings and trading records survived. The desktop Profile was then upgraded to 1.8.0 through the same official Plugin Manager flow.
- `pnpm run security:secrets`, `pnpm run security:deps` and `git diff --check` exited 0. Dependency scanners found no known vulnerabilities in their scan scope. The Python scan skips editable workspace distributions.
- The CI artifact builder produced the candidate Bundle, six engine and workspace wheels, both SBOMs, a manifest and pinned runtime requirements. `shasum -a 256 -c SHA256SUMS` verified all 11 entries.
- The rebuilt engine wheel includes `quant-engine-mainnet-order`. Eleven isolated SQLite/PostgreSQL and built-Host process cases passed. The operator CLI requires typed confirmation for submission and can recover the same filled receipt after owner restart. [Local order and receipt commands](../../docs/runbooks/mainnet-reconciliation-owner.md#verify-the-first-mainnet-order-locally)
- Bilingual README instructions point to the Mainnet OAuth workflow. The local terminal retrieves and encrypts the selected account's V5 signing pair for the native owner. The DSH-managed dashboard grant is kept separately.
- The standalone CLI now accepts a valid access token when the response has no refresh token. Eleven OAuth fixture scenarios passed, including protected storage and expiry. The rebuilt archive passed the official Plugin Manager lifecycle and all artifact digests matched.
- Browser consent completed on the Mainnet standalone CLI. The existing AI subaccount was selected and the V5 credentials encrypted in an owner-only local source. After the user-authorized scope update, signed `GET /v5/user/query-api` contained only `ContractTrade.Order`, `ContractTrade.Position` and `Derivatives.DerivativesTrade`. The historical read-only preflight passed for the operator-bound account and `BTCUSDT` with positive USDT margin, zero positions and zero orders.
- On 2026-12-07, Bybit accepted both the existing OAuth grant and a separate authorization completed through a new browser callback. Both read-only lookups returned the same V5 signing key, which matched an earlier disclosure. The user confirmed that their account workflow is OAuth-only. Bybit's published OAuth guide describes account lookup and token renewal. Reissuance for the same AI subaccount needs confirmation from Bybit. Resume signed preflight when OAuth returns a replacement and verify its UID and exact scopes. [OAuth recovery](../../docs/runbooks/mainnet-reconciliation-owner.md#resume-oauth-after-a-signing-credential-is-disclosed)
- The launcher and preflight pytest targets passed 33 fixture tests, including encrypted OAuth input and mismatch rejection.
- The protected owner completed repeated private-stream reconciliations, exposed a healthy capability-authenticated status, and shut down on SIGTERM with protected state and a removed status socket. No order, control or proposal capability was configured for this observation run.
- The operator database `~/.bybit-quant-mainnet/mainnet-owner.sqlite` was created with mode `0600`, backed up, migrated by `pnpm db:upgrade` to Alembic head `0033_mainnet_revision_audit`, and verified with SQLite integrity checks. No credential or order data was written.

## Acceptance remaining

1. Retrieve a replacement V5 signing credential through the existing AI subaccount's OAuth connection. Keep `aiBackgroundLoopEnabled: false` and complete the signed GET-only preflight and protected owner startup with engine 0.5.2 and Alembic 0035. [OAuth recovery and preflight](../../docs/runbooks/mainnet-reconciliation-owner.md#resume-oauth-after-a-signing-credential-is-disclosed)
2. Verify that the reviewed symbol's minimum executable order fits the signed available margin and policy limits before activation. At the 2026-12-08 public quote, the minimum BTCUSDT quantity was worth 47.405 USDT before the fee buffer under the owner's 1× margin calculation. The user operates the local order flow once the bounds are satisfied, matches its stable request ID to venue acceptance and fill, approves the reduce-only exit, then restarts the owner and verifies receipt and signed-book recovery.
3. The existing draft PR tracks source and the verified candidate download. Blocking CI and the artifact job passed. [Draft PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

## Operational details

- Historical `permissions_unknown_or_excessive` responses came from the earlier OAuth grant with wallet scopes. The earlier signed check accepted the exact reviewed Unified-account combination after the authorized scope update. The repaired loopback 403 remains covered by regression tests.
- Recovery reconciles the original request in the new generation. A fresh grant is needed to resume trading after a generation change or expiry.
- The DSH desktop upgrade uses `install_bundle` and its documented replacement sequence. Preserve user state and use the supported configuration surface for observation. [Upgrade runbook](../../docs/runbooks/dsh-bundle-upgrade.md)
- Keep the 1.8.1 rollback archive and pre-upgrade private desktop Profile snapshot for the rollback window. The Build report records the 1.8.1 and 1.8.2 Bundle digests.

## Resume

```text
Continue DSH_AUTONOMOUS_MAINNET_AGENT in /Users/litlesnow/Desktop/Project/幻方量化/bybit-quant on codex/bybit-ai-quant-sdd. Read sdd/handoffs/HANDOFF_DSH_AUTONOMOUS_MAINNET_AGENT.md, sdd/features/DEFINE_DSH_AUTONOMOUS_MAINNET_AGENT.md, sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md and the Build Report. Preserve the existing working tree.

1. The operator-controlled persistent database is `~/.bybit-quant-mainnet/mainnet-owner.sqlite`. It is at `0035_mainnet_proposal_timing` and has a checksum-verified 0034 backup. Keep credentials outside the repository.
2. When Bybit can reissue the signing credential for the existing AI subaccount, retrieve it through local OAuth and verify it with the signed GET-only preflight in `docs/runbooks/mainnet-reconciliation-owner.md`. Start the owner with observation only and verify `protected: true`, complete reconciliation and `order_submission_allowed: false` before configuring the reviewed control and order sockets for local takeover.
3. Keep `aiBackgroundLoopEnabled: false`. If the user performs the first order, retain the stable request ID, venue receipt, fill evidence, reduce-only exit receipt and post-restart reconciliation evidence. Do not enable the unattended loop until those checks pass.
4. Retain the verified Bundle and rollback archive outside the checkout and use the draft PR's run for versioned source and package evidence.
```
