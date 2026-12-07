# Handoff · DSH autonomous Mainnet agent

| Attribute | Value |
| --- | --- |
| Feature | `DSH_AUTONOMOUS_MAINNET_AGENT` |
| Objective | Run reviewed strategies unattended within a bounded Mainnet grant. Verify signed reads and protection before the user submits the first real order locally. |
| Status | Implementation, signed read-only Mainnet admission, protected owner lifecycle, persistent database migration and recovery checks complete. Local financial acceptance remains. |
| Last session | 2026-12-07 |
| Source | `codex/bybit-ai-quant-sdd`, based on `1895331`, with local changes for Bundle 1.8.0 and engine 0.5.0 |
| Records | [Define](../features/DEFINE_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Design](../features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [Build](../reports/BUILD_REPORT_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [OAuth](../reports/BUILD_REPORT_DSH_OAUTH_BRIDGE_2026-12-05.md) |

## Verified on 2026-12-07

- `pnpm run verify` exited 0. The workspace passed build, formatting, lint, source type checks, Bundle metadata, SDK and unit checks.
- The full offline Python suite exited 0 with 1,219 passes and 86 skips. Upstream dependencies emitted deprecation warnings.
- The isolated Python owner/Host process subset exited 0 with 6 passing and 4 PostgreSQL cases skipped. A separate disposable PostgreSQL 17 run covered the migration CLI and the Mainnet proposal process tests. All 20 passed after fixing a stale expected Alembic head in the PostgreSQL test. The SQLite built-Host probe also passes after extending only its synthetic grant lifetime for contended CI startup.
- The packed 1.8.0 candidate passed install, upgrade, reject-and-restore, downgrade and removal through the official DSH 0.2.2-rc.5 Plugin Manager in disposable Profiles. Fixture credentials, OAuth bindings and trading records survived. The desktop Profile was then upgraded to 1.8.0 through the same official Plugin Manager flow.
- `pnpm run security:secrets`, `pnpm run security:deps` and `git diff --check` exited 0. Dependency scanners found no known vulnerabilities in their scan scope. The Python scan skips editable workspace distributions.
- The CI artifact builder produced the candidate Bundle, six engine and workspace wheels, both SBOMs, a manifest and pinned runtime requirements. `shasum -a 256 -c SHA256SUMS` verified all 11 entries.
- The rebuilt engine wheel includes `quant-engine-mainnet-order`. Eleven isolated SQLite/PostgreSQL and built-Host process cases passed. The operator CLI requires typed confirmation for submission and can recover the same filled receipt after owner restart. [Local order and receipt commands](../../docs/runbooks/mainnet-reconciliation-owner.md#verify-the-first-mainnet-order-locally)
- Bilingual README instructions now point to one Mainnet OAuth workflow. OAuth issues the V5 signing pair automatically. The local terminal stores it encrypted for the native owner. The DSH-managed dashboard grant is kept separately.
- The standalone CLI now accepts a valid access token when the response has no refresh token. Eleven OAuth fixture scenarios passed, including protected storage and expiry. The rebuilt archive passed the official Plugin Manager lifecycle and all artifact digests matched.
- Browser consent completed on the Mainnet standalone CLI. The existing AI subaccount was selected and the V5 credentials encrypted in an owner-only local source. After the user-authorized scope update, signed `GET /v5/user/query-api` contained only `ContractTrade.Order`, `ContractTrade.Position` and `Derivatives.DerivativesTrade`. The Mainnet-only owner admission and read-only preflight passed for UID `605616623` and `BTCUSDT` with 24.031 USDT available margin, zero positions and zero orders.
- Credential provenance remains a hard boundary. The prior local source cannot be proven distinct from values exposed earlier in chat, so it is historical evidence only and must not be reused. Before any further Mainnet request, create a fresh post-chat OAuth source through the documented local flow and verify its UID and exact scopes again. Never copy a Key, Secret or token from chat.
- The protected owner completed repeated private-stream reconciliations, exposed a healthy capability-authenticated status, and shut down on SIGTERM with protected state and a removed status socket. No order, control or proposal capability was configured for this observation run.
- The operator database `~/.bybit-quant-mainnet/mainnet-owner.sqlite` was created with mode `0600`, backed up, migrated by `pnpm db:upgrade` to Alembic head `0033_mainnet_revision_audit`, and verified with SQLite integrity checks. No credential or order data was written.

## Acceptance remaining

1. Keep `aiBackgroundLoopEnabled: false` for the first real Mainnet order. The persistent operator database is already backed up and migrated to `0033_mainnet_revision_audit`.
2. The user operates the local order flow, matches its stable request ID to venue acceptance and fill, approves the reduce-only exit, then restarts the owner and verifies receipt and signed-book recovery.
3. The feature is tracked by the existing Draft PR targeting `main`. Corrective CI run `47750806831` passed all blocking jobs, including core Nx/TypeScript/Python/Bundle/security checks, PostgreSQL migration/execution ownership, macOS Keychain, and verified Bundle/native downloads. The separate public Testnet smoke remains a non-blocking failure because the external response check is unavailable. [Draft PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

## Operational details

- Historical `permissions_unknown_or_excessive` responses came from the earlier OAuth grant with wallet scopes. The current signed key admission passes the exact reviewed Unified-account combination. The repaired loopback 403 remains a separate DSH bridge-origin issue covered by regression tests.
- Recovery reconciles the original request in the new generation. A fresh grant is needed to resume trading after a generation change or expiry.
- The DSH desktop upgrade uses `install_bundle` and its documented replacement sequence. Preserve user state and use the supported configuration surface for observation. [Upgrade runbook](../../docs/runbooks/dsh-bundle-upgrade.md)
- The desktop Profile now has 1.8.0. The prior 1.7.8 package was repacked outside temporary storage as a rollback archive and preserves all 537 installed files byte for byte. Retain that rollback archive alongside the 1.8.0 candidate outside the temporary directory. The Build report records their digests.

## Resume

```text
Continue DSH_AUTONOMOUS_MAINNET_AGENT in /Users/litlesnow/Desktop/Project/幻方量化/bybit-quant on codex/bybit-ai-quant-sdd. Read sdd/handoffs/HANDOFF_DSH_AUTONOMOUS_MAINNET_AGENT.md, sdd/features/DEFINE_DSH_AUTONOMOUS_MAINNET_AGENT.md, sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md and the Build Report. Preserve the existing working tree.

1. The operator-controlled persistent database is `~/.bybit-quant-mainnet/mainnet-owner.sqlite`. It is backed up and migrated to Alembic head `0033_mainnet_revision_audit`. Keep credentials outside the repository.
2. Follow `docs/runbooks/mainnet-reconciliation-owner.md` to start the owner with observation only, or with the reviewed control/order sockets for local takeover. Verify `protected: true`, complete reconciliation and `order_submission_allowed: false` before enabling any order capability.
3. Keep `aiBackgroundLoopEnabled: false`. If the user performs the first order, retain the stable request ID, venue receipt, fill evidence, reduce-only exit receipt and post-restart reconciliation evidence. Do not enable the unattended loop until those checks pass.
4. After the corrective branch push, inspect the existing Draft PR's required checks and retain the verified candidate Bundle outside the checkout. Never publish credentials or local OAuth storage.
```
