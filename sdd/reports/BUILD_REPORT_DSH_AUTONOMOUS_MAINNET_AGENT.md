# BUILD REPORT: DSH Autonomous Mainnet Agent

> Implementation report for the bounded, unattended Mainnet strategy loop.

## Metadata

| Attribute | Value |
|---|---|
| **Feature** | DSH Autonomous Mainnet Agent |
| **Date** | 2026-12-12 |
| **Author** | Codex |
| **BRAINSTORM** | `sdd/features/BRAINSTORM_DSH_AUTONOMOUS_MAINNET_AGENT.md` |
| **DEFINE** | `sdd/features/DEFINE_DSH_AUTONOMOUS_MAINNET_AGENT.md` |
| **DESIGN** | `sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md` |
| **Status** | Desktop retains Bundle 1.8.3. The separate native download pairs engine 0.5.4 with execution 0.1.1. Current signed preflight and private reconciliation await a replacement signing key selected locally. Real order, fill, restart and unattended operation remain pending. [Local package and acceptance evidence](ACCEPTANCE_1_8_3_2026-12-12.md) |

---

## Mode Selection

| Signal | Observation |
|---|---|
| Manifest files | 50+ paths across DSH Host/Client, TS API, Python owner/data, prompt, tests, bundle and docs |
| Cross-file coupling | High. Scheduler requests flow through capability-authenticated API, durable DB state, independent risk and Nautilus dispatch |
| Security surface | Mainnet credentials, user authorization, order dispatch, ledger, recovery and untrusted Agent proposals |
| LLM prompt items | Dedicated bounded Mainnet loop prompt and independent verifier contract |
| Independent volume | Several subsystems existed and could be checked in sequence |
| Context-rot risk | Medium to high due to broad existing code and production-like state boundaries |
| Runtime capabilities | Default sequential execution available |

**Recommendation:** Default sequential execution, due to cross-layer state and security coupling.

**User decision:** Default sequential execution selected by the user.

**Pre-build review:** No independent formal review receipt was available in this turn.

---

## Summary

| Metric | Value |
|---|---|
| **Tasks Completed** | Implementation, full workspace regression, simulated Nautilus order and recovery checks, official Bundle lifecycle, desktop upgrade and ledger recovery |
| **Files Created** | 19 task artifacts/source files, excluding locally installed skill files under `.agents/` |
| **Files Modified** | See the final reviewed worktree manifest below; repository-local skill copies are excluded |
| **Files Deleted** | 0 |
| **Verification Commands Run** | 25+ |
| **Verify Gate** | The 1.8.2 workspace, full offline Python, SQLite/PostgreSQL native process, security, SBOM, Nx graph and Bundle checks passed. The earlier signed acceptance remains historical. Current signed reads and the first real order have separate outstanding gates. |
| **Execution Mode** | default |

---

## Task Execution

| # | Manifest ID | Task | Executor | Status | Verification | Evidence |
|---:|---|---|---|---|---|---|
| 1 | M-01–M-18 | Add live scheduler eligibility, prompt, proposal allow-list, bounded cycle and recovery | direct | Complete | `pnpm run verify` | Exit 0; tests include opt-in gates, tool allow-list, single proposal and receipt replay |
| 2 | M-19–M-36 | Add authenticated owner request/receipt, policy checks, strategy planning, durable audit and Nautilus dispatch | direct | Complete | Offline Python full suite and focused owner tests | Latest full suite recorded below. PostgreSQL and built-Host proposal/migration subset: 22 passed |
| 3 | M-37–M-50 | Add reduction/flatten caps, migration, UI projection, API schema, bundle and bilingual docs | direct | Complete | `pnpm run verify`, Alembic tests, Plugin Manager lifecycle | Local checks passed; lifecycle install/upgrade/downgrade/uninstall preserved fixture state |
| 4 | Follow-up | Repair DSH loopback-to-internal OAuth origin fence causing local 403 | direct | Complete | `node test/dashboard-origin.ts`, full Verify Gate | Local relay passes and external-origin cases are rejected |
| 5 | Acceptance | Perform the signed read-only Mainnet owner preflight and verify protected startup | operator and Codex | Complete | Signed Mainnet preflight, actual CLI owner startup, capability-authenticated status read and SIGTERM shutdown | Bybit returned the approved exact Unified scope. The owner completed repeated private-stream reconciliation with `protected: true`, `order_submission_allowed: false`, zero open orders and positions. SIGTERM left the owner protected and removed the published socket. |
| 6 | Security follow-up | Keep the Unified-account permission interpretation Mainnet-only | direct | Complete | `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/packages/quant-execution/tests/test_bybit_preflight.py python/apps/quant-engine/tests/test_bybit_mainnet_preflight.py` | Exit 0; 54 passed. `Derivatives.DerivativesTrade` is removed from the shared permission projection and accepted only after the Mainnet exact-scope validator has checked every group. |
| 7 | CI follow-up | Tighten the DSH loopback bridge origin fence after CI found a cross-port Host mismatch | direct | Complete | `pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache`; `pnpm --dir apps/dsh-plugin run test:unit` | Both exited 0 after requiring the loopback bridge origin to match the `dsh.internal` Host case or the exact local Host authority. |
| 8 | Release follow-up | Install the verified 1.8.0 Bundle into the managed desktop Profile through the official Plugin Manager | direct | Complete | Official `dsh plugin --profile desktop add` plus DSH panel inspection | Installed package reports 1.8.0. The DSH panel loaded, the managed patch stayed unchanged, Mainnet status remained unchecked and the background scheduler remained disabled. |
| 9 | CI timing follow-up | Keep the built-Host Mainnet proposal process grant valid during slow CI startup | direct | Complete | Focused SQLite entry case, full proposal process suite and Verify Gate | The synthetic SQLite fixture now grants 600 seconds with a 900-second policy horizon. The focused case and full process suite pass, while production defaults remain unchanged. |

---

## Files Changed

| Area | Action | Verified | Notes |
|---|---|---|---|
| `apps/dsh-plugin/src/lib/ai-scheduler*`, `ai-agent-services.ts`, `host-config.ts`, `engine-mainnet.ts` | Modify | Yes | Mainnet opt-in, proposal-only loop and owner binding |
| `apps/dsh-plugin/src/prompts/bybit-quant/background-mainnet*` | Create | Yes | Versioned loop prompt and verifier contract |
| `apps/dsh-plugin/src/host-tools-engine.ts`, settings and status modules | Modify | Yes | Proposal/receipt tools and status projection |
| `apps/dsh-plugin/src/lib/dashboard-origin.ts` | Modify | Yes | Permit only the DSH local loopback bridge case |
| `apps/dsh-plugin/test/*mainnet*`, `test/dashboard-origin.ts`, `test/oauth.ts` | Create/modify | Yes | Local fixtures and regression tests only |
| `contracts/openapi/quant-mainnet.v1.json`, `packages/ts/quant-api-client/**` | Modify | Yes | Versioned API contract, generated types and validation |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_*` | Create/modify | Yes | Owner request, risk, Nautilus execution and lifecycle |
| `python/packages/quant-execution/src/quant_execution/bybit_mainnet_preflight.py`, `bybit_http_provider.py`, `python/packages/quant-execution/tests/test_bybit_preflight.py` | Modify | Yes | Mainnet-only Unified permission admission and Testnet scope regression |
| `python/packages/quant-data/**` | Create/modify | Yes | Durable strategy audit and Alembic migration |
| `python/**/tests/test_bybit_mainnet*`, migration and ledger tests | Create/modify | Yes | Isolated SQLite/Mock/process tests |
| Root and packaged English and Chinese README files, runbooks, CycloneDX SBOMs and workspace lockfiles | Modify | Yes | User documentation, dependency metadata and release support |
| `sdd/features/BRAINSTORM_DSH_AUTONOMOUS_MAINNET_AGENT.md` | Create | Yes | Intent and acceptance boundary |
| `sdd/features/DEFINE_DSH_AUTONOMOUS_MAINNET_AGENT.md` | Create | Yes | Requirements, acceptance tests and Verify Gate |
| `sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md` | Create | Yes | Architecture, manifest and prompt inventory |

The separate OAuth bridge evidence is in `sdd/reports/BUILD_REPORT_DSH_OAUTH_BRIDGE_2026-12-05.md`.

The desktop Profile was upgraded only through the DSH Plugin Manager. Its managed dependency now points to the owner-only local archive `~/.dsh/local-bundles/bybit-quant-dsh-plugin/bybit-quant-dsh-plugin-1.8.0.tgz`. The Profile patch was not edited directly.

---

## Migrations aplicadas

| Arquivo | Projeto (nome · ref) | Aplicada em | Prova por leitura |
|---|---|---|---|
| `python/packages/quant-data/alembic/versions/0032_mainnet_strategy_audit.py`, `0033_mainnet_revision_audit.py` | Local operator Mainnet owner database `~/.bybit-quant-mainnet/mainnet-owner.sqlite` | 2026-12-07 | `pnpm db:upgrade "$HOME/.bybit-quant-mainnet/mainnet-owner.sqlite"` completed to `0033_mainnet_revision_audit`; database and backup integrity checks passed with owner-only mode `0600` |
| `python/packages/quant-data/alembic/versions/0034_mainnet_proposal_abandoned.py` | Independent copy of the operator SQLite ledger and disposable PostgreSQL 17 schemas | 2026-12-07 | `upgrade_sqlite` and the PostgreSQL migration process checks exited 0. Readback matched revision `0034_mainnet_proposal_abandoned`. `restore_sqlite` verified the pre-migration backup and reproduced its rows and revision. |
| `0034_mainnet_proposal_abandoned.py` | Local operator Mainnet SQLite ledger `~/.bybit-quant-mainnet/mainnet-owner.sqlite` | 2026-12-07 | Confirmed schema 0033, owner-only modes and no open file handles. `upgrade_sqlite` and `restore_sqlite` exited 0. The upgraded database passed `integrity_check` at 0034. Existing rows matched the original, and its mode-`0600` backup restored at 0033 in isolation. |
| `0035_mainnet_proposal_timing.py` | Local operator Mainnet SQLite ledger `~/.bybit-quant-mainnet/mainnet-owner.sqlite` and disposable PostgreSQL 17 schemas | 2026-12-08 | `upgrade_sqlite` exited 0. `pnpm db:restore` verified the owner-only pre-migration backup and recovered revision 0034 into a separate SQLite file. The restored and upgraded copies passed `integrity_check`, with matching counts across 46 application tables and zero order or strategy proposal records. The PostgreSQL test suite applied and verified the migration in disposable schemas. |

The local operator database was created empty, backed up, migrated and integrity-checked before any owner launch. No credential or order data was written.

---

## Prompts Generated / Refactored

| Prompt | Change | Evidence |
|---|---|---|
| `bybit-quant:background-mainnet-v1` | Added a bounded strategy-plan selection loop. It receives no credentials or raw order transport and submits at most one proposal per cycle. | Design prompt inventory, `test/ai-mainnet-loop.ts`, and full TypeScript unit gate |
| `apps/dsh-plugin/src/prompts/bybit-quant/background-mainnet/LOOP_SPEC.md` | Added independent verification and recovery rules for proposal receipts. | Prompt contract is versioned with the runtime prompt |

---

## Drift Detected

| # | Task / Path | Drift | Decision | Action |
|---:|---|---|---|---|
| 1 | `apps/dsh-plugin/src/lib/dashboard-origin.ts` | DSH bridge rewrites the target to `dsh.internal` while the local browser request may carry a loopback Origin and `Sec-Fetch-Site: cross-site`; the prior fence rejected the valid local authorization request with 403. | Approved implementation repair consistent with the existing local bridge boundary | Allow only loopback/`dsh.internal` origins and local/`dsh.internal` host authority for the internal route; retain external-origin rejection and add regression coverage |
| 2 | Mainnet proposal and ledger | Polling can advance the revision during model generation, so requiring exact equality at proposal intake prevents ordinary cycles from reaching owner review. | User approved binding the latest complete reconciliation under the same valid grant and generation. | Keep the three revision values in the receipt and audit. Recheck signed evidence, transport and revision before Nautilus dispatch. |
| 3 | Mainnet Host crash recovery | Host persists the original ID before the POST. A restart in that interval polls a missing receipt indefinitely. A delayed POST can also race the receipt lookup. | Close a missing ID durably under the same account write fence as intake. The operator selected sequential execution and authorized autonomous development. | Persist the original ID and timestamp with Alembic 0034. Preserve the existing receipt whenever admission wins. |
| 3 | Mainnet OAuth setup and bilingual READMEs | The user reported `Subaccount does not support authorization` on the Bybit consent page. The documentation omitted which account must sign in. | Use the parent Bybit main account to authorize the existing AI subaccount, then select the independently verified subaccount UID. | Updated the workspace and packaged READMEs and the Mainnet owner runbook. |
| 4 | Permission projection boundary | Mapping `Derivatives.DerivativesTrade` in the shared account projection could widen Testnet/Demo trade admission. | Keep shared projections conservative and interpret the exact Unified combination only in the Mainnet admission validator. | Removed the shared mapping, added a Testnet regression, and reran the workspace and Python verification. |
| 5 | Mainnet proposal monitoring and status | The dashboard lacked the proposal queue, latest timestamped proposal and durable risk vetoes. A status read immediately after reconciliation committed could mix revisions and skip a cycle. | Extend the existing observation contract and read the committed account and snapshot together. | Added migration 0035, the opt-in API extension, dashboard and telemetry projections, and a process test that holds reconciliation immediately after commit. |

---

## Verification Results

### Incremental Verification

| Task | Command / Method | Result | Evidence |
|---|---|---|---|
| OAuth origin regression | `pnpm --filter @bybit-quant/dsh-plugin exec node test/dashboard-origin.ts` | Pass | Local bridge cases pass; foreign origin, absent cross-site Origin and external Host are refused |
| OAuth lifecycle | `pnpm --filter @bybit-quant/dsh-plugin exec node test/oauth.ts` | Pass | 10 mocked scenarios passed; no external fetch performed |
| Autonomous loop | `pnpm --filter @bybit-quant/dsh-plugin exec node test/ai-mainnet-loop.ts` | Pass | Default-off, allow-list, single proposal and idempotent receipt checks pass |
| Mainnet owner/migration subset | `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_autonomous.py python/apps/quant-engine/tests/test_bybit_mainnet_proposal_process.py python/apps/quant-engine/tests/test_bybit_mainnet_owner.py python/apps/quant-engine/tests/test_bybit_mainnet_exit_process.py python/apps/quant-engine/tests/test_bybit_mainnet_launcher.py python/packages/quant-data/tests/test_migrations.py python/packages/quant-data/tests/test_reconciliation_store.py` | Pass | 59 passed, 7 skipped |
| Built DSH Host → isolated Mainnet proposal owner | `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked --offline pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_proposal_process.py -k entry` | Pass | 1 passed, 1 skipped, 8 deselected; built Host submitted a bounded proposal through the authenticated owner fixture |
| Alembic registry | `uv run --project python --locked alembic -c python/packages/quant-data/alembic.ini heads` | Pass | `0033_mainnet_revision_audit (head)` |
| Plugin Manager lifecycle | `DSH_BUNDLE_ARCHIVE=<retained 1.8.0 tarball> pnpm --filter @bybit-quant/dsh-plugin run bundle:lifecycle` | Pass | Exit 0. Official DSH 0.2.2-rc.5 installed 1.8.0, upgraded to a synthetic 1.8.1, downgraded and removed it in temporary profiles. Invalid 1.8.2 was refused and fixture state and managed OAuth were preserved. Zero exchange requests. Retained archive SHA-256 `6e6019f10a803fce71a9ccbd8f4bf75df0f1c1293dca13b22039f95ea8b183a8` |
| Actual DSH desktop install | `dsh plugin --profile desktop add <verified local 1.8.0 archive>` and installed package version check | Pass for 1.8.0 | The official Plugin Manager upgraded the desktop Profile from 1.7.8 to 1.8.0. The package dependency points to a durable owner-only local archive. The managed Profile patch was unchanged. |
| OAuth route after desktop install | DSH Settings → Use Bybit OAuth connection | Pass | Chrome OAuth completed and the DSH panel shows a verified read/write connection. The signed permission lookup reports `AccountTransfer` and `SubMemberTransferList` among the permissions. This exceeds the Mainnet owner policy. The desktop reports no Mainnet observation binding, an inactive scheduler and unknown account readiness. No native-owner preflight was run against this connection. |
| PostgreSQL and built Host | `BYBIT_QUANT_TESTNET_HOST_PROBE=1` with temporary loopback PostgreSQL, Mainnet proposal process tests and Alembic migration tests | Pass | Exit 0; 22 passed. Exchange reads and execution used local fixtures. |
| PostgreSQL migration CLI and proposal process rerun | With `BYBIT_TEST_POSTGRES_URL` set to disposable loopback PostgreSQL 17 and `BYBIT_QUANT_TESTNET_HOST_PROBE=1`, `UV_OFFLINE=1 uv run --project python --locked --offline --extra postgres pytest -q --tb=short python/packages/quant-data/tests/test_postgresql_migrations.py python/apps/quant-engine/tests/test_bybit_mainnet_proposal_process.py` | Pass | Exit 0; all 20 tests passed after changing the PostgreSQL CLI assertion to use the current Alembic registry head. The migration preserved the existing account record. |
| Candidate release artifacts | `shasum -a 256 -c SHA256SUMS` in the CI-builder output directory | Pass | Exit 0; all 11 entries matched, including the 1.8.0 Bundle, six wheels, both SBOMs, the manifest and pinned runtime requirements. |
| Fresh local Mainnet OAuth | `pnpm --filter @bybit-quant/dsh-plugin oauth -- --env=live connect` in a new private OAuth home | Incomplete | Exit 1, `Bybit OAuth callback cancelled`. No OAuth record or selected-account source was created. Signed owner preflight awaits a new user-authorized callback. |
| Mainnet OAuth retry after the consent page stalled | `node --use-env-proxy --import <callback-arrival diagnostic> apps/dsh-plugin/dist/cli/bybit-oauth.js --env=live connect`, using the Mac's existing HTTPS proxy for the local process | Incomplete | The user reported the subaccount authorization rejection. The listener timed out with exit 1 without a callback arrival or token file. A fresh grant from the parent Bybit main account is required. |
| Parent account consent callback | `node --use-env-proxy --import <callback-arrival diagnostic> apps/dsh-plugin/dist/cli/bybit-oauth.js --env=live connect` | Incomplete | The verified callback arrived over loopback. The standalone CLI exited 1 with `Bybit live OAuth returned no complete token pair` and saved no token. The diagnostic did not identify which field was absent. |
| Standalone OAuth record compatibility | `pnpm --filter @bybit-quant/dsh-plugin exec node test/oauth.ts`; `pnpm run verify`; `pnpm run typecheck:tests` | Pass | All commands exited 0 after creating the live fixture directory in the new refresh test. Eleven mocked scenarios passed, including access-only selection and protection, expiration, and refresh without rotation. No Bybit request was made by the tests. |
| Fresh consent attempts with the revised CLI | `node --use-env-proxy apps/dsh-plugin/dist/cli/bybit-oauth.js --env=live connect` in three separate private OAuth homes | Incomplete | All three attempts exited 1 with `Bybit OAuth callback cancelled`. No matching callback or stored authorization was observed within the consent windows. The third attempt was restarted at the user's request and its loopback listener was verified on `127.0.0.1:9876`. Chrome was running but its browser surface was unavailable to the chat. The revised credential path still needs a successful live callback. |
| Successful Mainnet callback and selection | `node --use-env-proxy apps/dsh-plugin/dist/cli/bybit-oauth.js --env=live connect`; built `BybitOAuth.accounts()` and `selectAccount()` in the same private home | Pass | Exit 0 for both stages. The callback stored the OAuth record and the matching existing AI subaccount yielded an owner-only encrypted V5 signing record. Credential values and account nicknames were suppressed. |
| Fresh signed Mainnet permission check | `uv run --project python --locked --offline --no-sync python -I -` with the launcher credential parser, `BybitSignedReader` and the owner's `_key_review` | Historical denial, superseded by the later scope change and successful preflight | Diagnostic exit 1. At that point the signed response included `Wallet.AccountTransfer` and `Wallet.SubMemberTransferList`. Only signed `GET /v5/user/query-api` was issued. No order was submitted. |
| Signed permission check after transfer controls were disabled | `uv run --project python --locked --offline --no-sync python -I -` with the same OAuth-issued key and owner admission rule | Historical denial, superseded by the later scope change and successful preflight | Diagnostic exit 1. At that point the signed response still included the two wallet transfer scopes. Only signed `GET /v5/user/query-api` was issued. No order was submitted. |
| Direct signed Mainnet account read | `UV_OFFLINE=1 uv run --project python --locked --offline --no-sync python -I -` with the private launcher credential parser, `BybitSignedReader` and `report_rows` | Pass | Exit 0 on December 7, 2026. The signed GETs to `api.bybit.com` matched the operator-bound subaccount, returned a positive USDT wallet balance and available margin, and found zero nonzero USDT linear positions and zero open USDT linear orders across all returned pages. The key still reported both wallet transfer scopes. Only GETs were issued. |
| Direct owner launcher preflight | `UV_OFFLINE=1 uv run --project python --locked --offline --no-sync python -I -m quant_engine.bybit_mainnet_launcher preflight --credentials-file <private source> --profile-ref <profile> --expected-uid <verified UID> --symbol BTCUSDT` | Historical denial, superseded by the later successful preflight | Exit 1 before the key-scope update. The owner returned `permissions_unknown_or_excessive` and `order_submission_allowed: false`. The symbol was the documented read-only probe argument. |
| Official key-level scope reduction route | `curl -LsS --max-time 12 https://raw.githubusercontent.com/bybit-exchange/docs/master/docs/v5/user/modify-sub-apikey.mdx` | Historical documentation check; superseded by the authorized scope change below | Exit 0. Bybit documents `POST /v5/user/update-sub-api` for a subaccount signing key to update its own permissions. |
| Approved Mainnet key-level scope change | `UV_OFFLINE=1 uv run --project python --locked --offline --no-sync python -I -` using the operator-bound credential loader and signed V5 requests | Partially applied | The first guard exited 2 before the POST after seeing five active groups in addition to contract and wallet. The complete verified scope was inspected, then one authorized POST to `/v5/user/update-sub-api` returned Bybit `retCode: 0`. A new signed GET verified that Wallet, Spot, Options, Exchange and Earn were cleared. `Derivatives.DerivativesTrade` remained after sending its empty permission array, alongside the two contract permissions. The script exited 1 because the signed key still failed the exact owner allow-list. |
| Owner preflight after scope change | `UV_OFFLINE=1 uv run --project python --locked --offline --no-sync python -I -m quant_engine.bybit_mainnet_launcher preflight --credentials-file <private source> --profile-ref <local profile> --expected-uid <verified UID> --symbol BTCUSDT` | Historical pass after the permission change | Exit 0. Bybit Mainnet returned `eligible_for_reconciliation`, positive USDT equity and available margin, zero open orders, zero positions and valid BTCUSDT rules. The read-only preflight reported `order_submission_allowed: false`. |
| Signed Mainnet evidence after scope change | `UV_OFFLINE=1 uv run --project python --locked --offline --no-sync python -I -` with `BybitSignedReader` and the existing account-mode, out-of-scope exposure, account-report and instrument parsers | Pass | Exit 0. The exact active scopes were `ContractTrade.Order`, `ContractTrade.Position` and `Derivatives.DerivativesTrade`. Cross account mode, zero outside exposure across USDC, inverse, option and spot probes, positive USDT margin, an empty USDT linear book and valid BTCUSDT rules were verified. The process issued GETs only and exercised no owner execution capability. |
| Dependency and secret scan rerun | `pnpm run security:deps`; `pnpm run security:secrets`; `git diff --check` | Pass | All commands exited 0. No known vulnerabilities were found in the scan scope. The Python scanner skipped the six editable workspace distributions. |
| Rebuilt candidate with standalone OAuth compatibility | `UV_OFFLINE=1 node scripts/ci-artifacts.ts --output <new directory>`; `shasum -a 256 -c SHA256SUMS`; `DSH_BUNDLE_ARCHIVE=<new 1.8.0 archive> pnpm --filter @bybit-quant/dsh-plugin run bundle:lifecycle` | Pass | All commands exited 0. The archive, six wheels, both SBOMs, pinned requirements and manifest matched all 11 digests. Official Plugin Manager lifecycle and fixture state preservation passed with zero exchange requests. Bundle SHA-256 `0ac2aa3eef2b9505b244ab30c1610c26a905c38a08b0ee8bbf9e208c21ce8451`. |
| Corrected OAuth documentation in release artifacts | `git diff --check`; `UV_OFFLINE=1 node scripts/ci-artifacts.ts --output <new directory>`; `shasum -a 256 -c SHA256SUMS`; inspected both bundled READMEs with `tar -xOzf` | Pass | All checks exited 0. All 11 digests matched, and both bundled READMEs contain the main-account sign-in step. Bundle SHA-256 `93629b3b75ee26cb2067a424d79154382c5b88a73c643408039a79f2bbf1a31a`. |
| Lifecycle of the Bundle with the OAuth documentation correction | `DSH_BUNDLE_ARCHIVE=<corrected 1.8.0 archive> pnpm --filter @bybit-quant/dsh-plugin run bundle:lifecycle` | Pass | Exit 0. Official DSH 0.2.2-rc.5 installed, upgraded, downgraded and removed the Bundle in disposable Profiles. Fixture state and managed OAuth were preserved. The run issued zero exchange requests. |
| Retained desktop Bundle archive | `node apps/dsh-plugin/scripts/check-bundle.ts --archive <archive>` and `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow <unpacked archive>` | Pass | The 1.8.0 archive is retained at `~/.dsh/local-bundles/bybit-quant-dsh-plugin/bybit-quant-dsh-plugin-1.8.0.tgz`, mode `0600`, SHA-256 `2ca9d437fdeaa53017fd4c88a8ba9453dee30b58a60ddea715f54c1e36dba0ee`. Bundle metadata, entries, patch, packed code and expanded secret scan passed. |
| Retained rollback lifecycle and separate CI fallback | `DSH_BUNDLE_ARCHIVE=<desktop rollback archive> pnpm --filter @bybit-quant/dsh-plugin run bundle:lifecycle`; downloaded GitHub Actions artifact ZIP and checked its published digest plus all 11 payload digests | Pass | The repacked desktop version passed the official Plugin Manager lifecycle and fixture state preservation, with zero exchange requests. The separately verified CI 1.7.8 has a different payload and is retained as a fallback. [CI run](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/47320987898) |
| Cutover with the retained desktop rollback and release candidate | `node --input-type=module` verified both archive hashes and ran `node <temporary copy>/scripts/plugin-manager-smoke.ts` with the retained 1.7.8 baseline and 1.8.0 upgrade. The temporary probe skipped only the artificial Skill text marker used for synthesized upgrades. | Pass | Final exit 0. Official DSH 0.2.2-rc.5 installed 1.7.8, upgraded to the exact 1.8.0 candidate, rejected synthetic 1.8.2 and restored 1.8.0, then verified local archive rollback to 1.7.8 and removal. Fixture state and managed OAuth were preserved. Zero exchange requests. Two preliminary probe runs exited 1 because the disposable state fixture omitted required ledger fields and the invalid test variant was below the candidate version. Both fixture errors were corrected without changing the product archives. |
| Operator first-order handoff and recovery | `BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 uv run --project python --locked --offline --extra postgres pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_control_process.py python/apps/quant-engine/tests/test_bybit_mainnet_exit_process.py python/apps/quant-engine/tests/test_bybit_mainnet_emergency_process.py` against disposable PostgreSQL 17 and SQLite | Pass | Exit 0; all 11 tests passed. Noninteractive or declined submissions produced no order. The locally confirmed fixture reached Nautilus and its filled receipt survived owner restart. Exit and emergency tests used isolated venue fixtures. |
| Operator command packaging | `uv run --project python --locked --offline quant-engine-mainnet-order --help`; `UV_OFFLINE=1 node scripts/ci-artifacts.ts --output <new directory>`; `shasum -a 256 -c SHA256SUMS` | Pass | Each command exited 0. The rebuilt engine wheel declares `quant-engine-mainnet-order`, each artifact digest matched, and the builder scanned the expanded payloads. |
| Rebuilt 1.8.0 Bundle lifecycle | `DSH_BUNDLE_ARCHIVE=<rebuilt 1.8.0 tarball> pnpm --filter @bybit-quant/dsh-plugin run bundle:lifecycle` | Pass | Exit 0. Official Plugin Manager lifecycle and state preservation passed again with zero exchange requests. Archive SHA-256 `b7ab3a92f02e3ca9800abefa00c559218d70e70bf25d6f3dc59a0744a18ef7e4`. |
| Mainnet observation age | `node --test apps/dsh-plugin/test/client-mainnet.ts`; `uv run --project python --locked --offline --no-sync pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_owner.py` | Pass | Exit 0; one Client fixture and three owner tests passed. The optional age displays at refresh and older owner responses remain usable. |
| Latest workspace Verify Gate | `pnpm run verify` | Pass | Re-run in this turn; exit 0, including build, source formatting/lint/type checks, Bundle check, generated SDK check, TypeScript unit tests, SDK tests, and tooling tests. |
| Full offline Python suite | `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short` | Pass | Re-run in this turn; exit 0 with 1,219 passed and 86 skipped. Existing upstream deprecation warnings remain informational. |
| Mainnet telemetry CI race regression | `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/apps/quant-engine/tests/test_operator_telemetry.py`; `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/apps/quant-engine/tests` | Pass | CI commit `93147d9` exposed a race in the test predicate: reconciliation could be exported before the asynchronous order-counter callback populated the same snapshot. The predicate now waits for both facts. Focused telemetry suite passed 4, skipped 1; the full quant-engine suite passed 700, skipped 62. Corrective CI run `47735786076` passed all blocking jobs. |
| Official Plugin Manager lifecycle | `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` | Pass | DSH 0.2.2-rc.5 disposable Profile completed install, upgrade, downgrade, uninstall, invalid Bundle rejection, rollback and state preservation. No exchange requests were made. |
| Dependency and secret scans | `pnpm run security:secrets`; `pnpm run security:deps` | Pass | Secret scan and npm/Python dependency audits exited 0. No known vulnerabilities were found in the scan scope. The Python scanner skipped six editable workspace distributions. |
| Desktop DSH panel load | Official Plugin Manager upgrade followed by the Bybit panel and system-status observation | Pass for Bundle load; Mainnet readiness unknown | The panel loaded 1.8.0 and public Mainnet market data. It reported Mainnet status unchecked, account readiness unknown and the background scheduler off. No connection check or order was initiated from the panel. |
| Additional signed Mainnet preflight | Launcher `preflight` using the existing local mode-`0600` credential file | Historical response with unresolved credential provenance | Bybit returned `eligible_for_reconciliation`, positive USDT margin, zero positions, zero orders and valid BTCUSDT rules. The signed GETs reported `order_submission_allowed: false`. Later verification requires a replacement credential. |
| Mainnet-only permission regression | `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/packages/quant-execution/tests/test_bybit_preflight.py python/apps/quant-engine/tests/test_bybit_mainnet_preflight.py` | Pass | Exit 0; 54 passed. Testnet/Demo do not receive `linear_trade` from `Derivatives.DerivativesTrade`; Mainnet admits only the exact reviewed group combination. |
| Offline Python rerun after the revision-audit migration | `UV_OFFLINE=1 uv run --project python --locked --offline --no-sync pytest -q --tb=short` | Fail | Exit 1. 1,180 passed, 86 skipped, 2 failed and 23 setup errors. The affected tests still expected revision `0032_mainnet_strategy_audit` as head. |
| Full offline Python suite after fixture corrections | `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short` | Historical pass | Exit 0; 1,208 passed and 86 skipped before the final permission-boundary change. Pytest reported upstream deprecation warnings. |
| Full offline Python rerun after Mainnet-only permission fix | `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short` | Pass | Exit 0; 1,219 passed and 86 skipped. Upstream deprecation warnings remain informational. |
| Command ledger and reconciliation regression | `UV_OFFLINE=1 uv run --project python --locked --offline --no-sync pytest -q --tb=short python/packages/quant-data/tests/test_command_ledger.py python/packages/quant-data/tests/test_reconciliation_store.py` | Pass | Exit 0. 55 passed after updating three assertions to the current Alembic head. |
| Static checks and OpenAPI | `pnpm run typecheck:tests`; `pnpm run python:lint`; `pnpm run python:typecheck`; `pnpm run openapi:check` | Pass | TypeScript tests typechecked, Ruff check/format passed, Pyright reported 0 errors, 0 warnings, 0 informations, and all generated OpenAPI contracts matched. |
| Latest security scans and SBOMs | `pnpm run security:secrets`; `pnpm run security:deps`; `pnpm run sbom`; `pnpm exec nx run quant-data:sbom`; `git diff --check` | Pass | Secret scan and diff check exited 0; npm and Python dependency scans reported no known vulnerabilities (six editable local packages excluded by pip-audit); TypeScript CycloneDX SBOM reported 237 npm components and Python CycloneDX generation succeeded. |
| Current continuation security/SBOM/Nx checks | `pnpm run security:secrets`; `pnpm run security:deps`; `pnpm run sbom && pnpm exec nx run quant-data:sbom`; `pnpm nx show projects --json`; `pnpm nx graph --print --open=false`; `git diff --check` | Pass | Secret scan, dependency scan, both SBOMs, nine-project Nx discovery with concrete dependency edges and diff check passed. |
| Protected Mainnet owner startup and status | `pnpm mainnet:owner preflight ...` followed by `uv run --project python --locked python -I -m quant_engine.bybit_mainnet_launcher start ...` with private credentials and the isolated migrated SQLite database | Historical pass | Preflight exited 0 with positive USDT equity and available margin, zero orders and positions, valid BTCUSDT rules and `order_submission_allowed: false`. The owner completed repeated private-stream reconciliations as protected. The capability-authenticated status GET reported a healthy stream and complete, fresh reconciliation. |
| Graceful Mainnet shutdown and recovery state | SIGTERM to the direct owner process, followed by socket and SQLite inspection | Pass | Owner emitted a final protected stopped state, removed the status socket and left the account session at generation 29, revision 37, `protected=1`, reason `mainnet_observer_stopped`. No order or proposal capability was configured. |
| Nx workspace graph | `pnpm nx show projects --json`; `pnpm nx graph --print --open=false` | Pass | Nx discovered nine TypeScript/Python projects and printed concrete dependency edges among the engine, execution, data, risk, portfolio, strategies, and plugin/API client projects. |
| Earlier comprehensive continuation checks | `pnpm run verify`; `pnpm run python:lint`; `pnpm run python:typecheck`; `pnpm run openapi:check`; `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short`; `pnpm run security:secrets`; `pnpm run security:deps`; `pnpm run sbom`; `pnpm exec nx run quant-data:sbom`; `pnpm nx show projects --json`; `pnpm nx graph --print --open=false`; `git diff --check` | Pass | Earlier continuation run. Workspace Verify, Ruff, Pyright, OpenAPI, secret/dependency scans, SBOM generation, Nx discovery/graph and diff check exited 0. Full offline Python exited 0 with 1,219 passed and 86 skipped. |
| Mainnet proposal CI timing repair | `BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_proposal_process.py` | Pass | Exit 0; 6 passed and 4 skipped. The previously failing SQLite entry case passed after the fixture grant was extended for contended CI startup. |
| Current-turn Verify Gate and release checks | `pnpm run verify`; full offline Python suite; focused Mainnet proposal process suite; `pnpm run python:lint`; `pnpm run python:typecheck`; `pnpm run openapi:check`; `pnpm run security:secrets`; `git diff --check` | Pass | Workspace Verify and all listed checks exited 0. Full offline Python: 1,219 passed, 86 skipped. Focused proposal process: 6 passed, 4 skipped. Secret scan found no issues. `pnpm run security:deps`, SBOM generation and Nx graph were already verified in the earlier comprehensive continuation run above. |

### Verify Gate

| Attribute | Value |
|---|---|
| **Kind** | test + read-only Mainnet preflight |
| **Command / Method** | `pnpm run verify && UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short && git diff --check`, followed by a signed read-only Mainnet owner preflight |
| **Exit / Result** | `pnpm run verify` exit 0. Full offline Python exit 0 with 1,219 passed and 86 skipped. Signed Mainnet preflight exit 0. Protected owner startup, capability-authenticated status read and SIGTERM shutdown passed. |
| **Status** | Historical read-only/protected evidence for the previous credential. Current signed preflight is pending. |
| **Evidence** | Bybit signed GETs verified the operator-bound UID, the exact approved Unified scope, positive USDT margin, empty USDT linear books, no outside exposure and valid BTCUSDT rules. The owner reconciled through a healthy private stream while `protected: true` and `order_submission_allowed: false`. First order, fill, reduce-only close and post-fill recovery remain the user-operated financial acceptance. |

### Manual UX Receipt

N/A. The real Mainnet acceptance is a separate user-operated financial handoff and has not occurred.

### Complementary Checks

| Check | Command / Method | Status | Evidence |
|---|---|---|---|
| Lint | `pnpm run verify` (includes workspace lint) | Pass | Verify Gate exit 0 |
| Typecheck | `pnpm run verify` (includes strict TS typechecks) | Pass | Verify Gate exit 0 |
| Tests | `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short` | Pass | Exit 0; 1,219 passed and 86 skipped. |
| Build / Compile | `pnpm run verify` | Pass | Host/Client build, bundle check, generated SDK check and tooling typecheck all passed |
| Secret scan | `pnpm run security:secrets` | Pass | Exit 0 |
| Dependency scan | `pnpm run security:deps` | Pass | `pnpm audit` and `pip-audit` found no known vulnerabilities |
| Worktree diff | `git diff --check` | Pass | Exit 0 |

---

## Acceptance Test Verification

| ID | Scenario | Status | Evidence |
|---|---|---|---|
| AT-001 | Live scheduler is explicit opt-in and requires a live owner | Pass | Scheduler unit tests in `pnpm run verify` |
| AT-002 | Agent allow-list excludes credentials, activation and raw order tools | Pass | `test/ai-mainnet-loop.ts` and host contract tests |
| AT-003 | Stale generation, wrong scope, expired grant or changed plan are refused | Pass | Isolated Python owner/proposal tests |
| AT-004 | Request ID replay is idempotent across recovery | Pass | TS receipt and Python ledger/migration tests |
| AT-005 | Failed dispatch stays protected and queryable | Pass | Focused owner process tests |
| AT-006 | Lease/WebSocket loss and restart recover protected state | Pass | Owner, launcher and autonomous process tests |
| AT-007 | Same-direction reductions and flattening are capped reduce-only requests | Pass | Python target/execution tests |
| AT-008 | Stale position, revision race or opposite-side target produces no handoff | Pass | Python target and proposal tests |
| AT-009 | Graceful shutdown and runtime monitoring remain covered | Pass | Focused owner lifecycle and observation tests |
| AT-010 | Bundle lifecycle preserves state | Pass | Official Plugin Manager lifecycle smoke with synthetic records |
| AT-011 | Real Mainnet order only follows user local takeover | Pending by design | No order was sent by Codex. User-operated venue order, fill, reduce-only close and post-fill recovery receipts remain outstanding. |
| AT-012 | A full CLI output pipe does not interrupt protection, reconciliation or graceful shutdown | Pass | The subprocess began with a saturated unread pipe, advanced two revisions through the capability API, and exited on SIGTERM. The ledger stayed protected and contained no commands. |
| AT-013 | An explicit local proxy applies to pinned Mainnet HTTPS and WebSockets | Pass for public and handshake checks | Offline route and configuration tests, anonymous Bybit REST and private handshake, and Nautilus public HTTPS and WebSocket checks all passed. Signed reconciliation remains pending. |
| Gate | Read-only Mainnet owner preflight and protected startup | Historical pass | Signed GETs confirmed the intended subaccount, exact approved Unified-account scope, positive USDT margin, cross account mode, empty order and position books, no outside exposure and valid perpetual rules. The owner completed repeated private-stream reconciliation while protected and shut down cleanly after SIGTERM. The current gate requires the replacement signing pair. |

---

## Advisor Ledger

None — no formal external review was executed.

---

## Issues Encountered

| # | Issue | Resolution | Impact |
|---:|---|---|---|
| 1 | Initial full Verify Gate failed because the new origin regression test needed formatting | Formatted the test and reran the complete gate | Second Verify Gate run exited 0 |
| 2 | DSH local OAuth action was rejected by the overly strict Fetch Metadata fence | Narrowly allowed the local DSH bridge case and added regression coverage | Chrome OAuth and the DSH permission check completed on the installed 1.8.0 Bundle |
| 3 | Initial DSH-managed and standalone OAuth grants included wallet transfer permissions | Used the user-authorized key-scope update, then verified the signed key contained only the reviewed Unified-account contract scopes. The Mainnet-only validator accepts that exact combination and the shared Testnet/Demo permission projection remains conservative. | The native owner signed preflight passed. The DSH desktop Profile was upgraded to 1.8.0 through the official Plugin Manager. |
| 4 | Three ledger/reconciliation tests expected the previous Alembic head. The mismatch also broke shared setup in the reconciliation suite. | Updated the current-head assertions to `0033_mainnet_revision_audit`. Kept the historical `0032` migration coverage. | The focused rerun passed all 55 tests. |
| 5 | The PostgreSQL migration CLI test asserted that `0031` was head after a successful upgrade to `0033`. Initial combined run exited 1 with 19 passes and 1 failure. | Read the expected head from the Alembic registry and reran the PostgreSQL suite and built Host proposal checks. | Exit 0 with 20 passes. |
| 6 | The first loopback PostgreSQL handoff run overlapped the artifact builder, which replaced Host `dist` while a test imported it. | Ran the process checks after the Host build finished. | Exit 0 with 11 passes. |
| 7 | The first Mainnet CLI owner probe used `/tmp`, a macOS symlink to `/private/tmp`, and failed the socket ancestry policy. | Re-ran with canonical `/private/tmp` paths. | Protected observation, private reconciliation and graceful shutdown passed. |
| 8 | Shared account projection treated `Derivatives.DerivativesTrade` as generic linear trading authority. | Removed this mapping from the shared layer. Mainnet now applies the approved exact-group check locally, then projects only the verified contract capability. | 54 targeted tests and the full Python suite passed, including a Testnet regression. |
| 9 | CI run `47713987524` found the local bridge test accepted an unrelated loopback port and returned 200 instead of 403. | Required loopback origins to match the internal `dsh.internal` authority or the exact local Host authority, and added a cross-port rejection case. | The local Testnet Host process suite and DSH unit suite now pass. The corrected commit requires a fresh CI run. |
| 10 | CI run `47730329177` intermittently collected Mainnet reconciliation telemetry before the order-counter callback populated the same OTLP snapshot, causing `KeyError: 'orders.responses'` in a test that passed locally. | Tightened the test's receipt predicate so it waits for both reconciliation and the order-counter series before asserting. Re-ran the full quant-engine test target locally. | The corrected quant-engine suite passed 700 tests with 62 skips. The Testnet public smoke again received HTTP 403 and remains non-blocking. A new CI run is required for the correction. |
| 11 | CI run `47739361348` let the built-Host Mainnet probe outlive its 40-second synthetic activation grant on a contended runner. The scheduler saw no active grant, retained a future `nextRunAt`, and created no Agent. | Extended only the SQLite process-test fixture to a 600-second approval with a 900-second policy horizon. No runtime grant, production default or Mainnet credential changed. | The focused case, full proposal process suite and full local Verify Gate pass. A fresh remote CI run is required to confirm the repair. |

---

## Deviations from Design

Resolved Mainnet permission drift. Bybit retains `Derivatives.DerivativesTrade` for the Unified-account key after unrelated wallet, spot, option, exchange and earn scopes are cleared. The Mainnet validator recognizes exactly `ContractTrade.Order`, `ContractTrade.Position` and `Derivatives.DerivativesTrade`, while shared Testnet/Demo projection remains conservative. [Bybit subkey permissions](https://bybit-exchange.github.io/docs/v5/user/modify-sub-apikey)

---

## Blockers

| Blocker | Required Action | Owner |
|---|---|---|
| Current signed Mainnet preflight and protected startup | OAuth account lookup returned the same disclosed signing credential after new consent. Obtain the replacement through the existing account's OAuth connection, then rerun signed GETs and protected reconciliation. | Bybit reissuance and local OAuth |
| First real Mainnet order, fill, reduction/close and post-fill recovery | Complete the bounded acceptance from the user's local DSH flow. Keep the autonomous scheduler disabled until the venue receipt, fill, reduce-only exit and restart reconciliation are verified. | User, by design |

---

## Final Status

### Overall: ACCEPTANCE PENDING USER FINANCIAL HANDOFF

- [x] Implementation paths in the Design manifest completed
- [x] Incremental verification recorded
- [ ] Current signed read-only Mainnet preflight and protected startup with a replacement OAuth signing credential
- [x] Applicable local complementary checks pass
- [x] Persistent operator database backed up and migrated to Alembic head
- [ ] User-operated Mainnet order, fill, reduce-only close and post-fill recovery receipts recorded
- [x] LLM prompt contract recorded and tested
- [x] Drift decision recorded
- [x] No secret entered into source, logs, README, test fixtures or this report
- [x] No real Mainnet order sent
- [x] Isolated Mainnet acceptance database migrated to Alembic head and backed up

Mainnet scheduling stays disabled while signed verification and the user-operated order, exit and recovery receipts are pending.

### Mainnet runtime and network checks on 2026-12-09

The first full offline regression exited 1 with 1,236 passes and 83 skips after an isolated Mainnet receipt GET timed out. With a paused reader, the same owner stalled at a JSON status pipe write. Draining the pipe restored the HTTP response. The writer now carries at most one pending observation while the owner continues processing. The full gate after that fix exited 0 with 1,238 passes and 83 skips. The later proxy changes are recorded below. [Design](../features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md#observability)

| Command or check | Exit and evidence |
| --- | --- |
| `NX_DAEMON=false pnpm run verify` and `BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 caffeinate -i uv run --project python --locked --offline pytest -q --tb=short --disable-warnings` | 0 for the status-writer changes. The new saturation fixture starts with an unread full pipe and checks the latest capability status, graceful exit, socket cleanup and protected ledger. |
| `UV_OFFLINE=1 uv run --project python --locked --offline --no-sync pytest -q --tb=short --disable-warnings` with `test_bybit_mainnet_proxy.py`, `test_market_data.py`, `test_bybit_order_mapper.py` and `test_bybit_read_limits.py` | 0. All 58 passed. The first targeted run found that this workspace has no pytest asyncio plugin. The final fixture uses the repository's explicit event loop pattern. |
| `uv run --project python --locked --offline --no-sync ruff check python/packages python/apps`, `ruff format --check python/packages python/apps`, and `pyright python/packages python/apps` | 0. All 508 files formatted, zero type errors. |
| DSH Desktop startup with the existing local proxy | Verified in the installed UI. Before the change, desktop chart requests failed and embedded Node returned a direct connection failure. With one `HTTPS_PROXY` setting in the owner-only DSH Home configuration, the restarted Bundle 1.8.3 showed live public quotes and 180 candles. The managed Profile patch, credential vault and 11 Bybit state files matched the upgrade backup. [Official DSH proxy configuration](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/user/guide/network-proxy.md) |
| Credential-free probe of the current Python transport and Nautilus 1.231.0 | 0. The exact pinned Bybit ticker GET returned code 0. The engine private WebSocket upgraded before authentication. Nautilus obtained the public instrument and opened the public WebSocket. Approved private and trade endpoints accepted unauthenticated upgrade through the same proxy. Direct attempts timed out. |
| `uv build --project python --offline --package bybit-quant-engine --wheel` and `uv build --project python --offline --package bybit-quant-execution --wheel` with separate output, plus Gitleaks of the unpacked wheels | 0. The wheel modules match the working tree. Engine 0.5.3 SHA-256 `f3a263d8a74b3ddd45392e0c724b882fbbe6719119bf37cf4e994005251da69c`. Execution 0.1.0 SHA-256 `d0132036a7c09e11f39659461e2c9e28423ad34a61d1ee65b762ca417ec187e5`. |
| `pnpm run security:secrets`, Gitleaks over the patch and new files, `uv lock --project python --check --offline`, `git diff --check` | 0. No leaks found. The dependency pins are unchanged. The SBOMs include Bundle 1.8.3, engine 0.5.3 and execution 0.1.0. |
| `UV_PROJECT_ENVIRONMENT=<private scratch venv> pnpm run security:deps` | 0. npm and Python audits reported no known vulnerabilities in their scan scope. The Python audit skipped six editable workspace packages. |

The dashboard still offers **Connect with Bybit OAuth**. Its legacy vault does not have a refresh token, and the other saved OAuth access records have expired without usable refresh. The native launcher can reject the retired signing key before opening any signed connection. Current signed balance, private reconciliation and a real order stay pending. The operator ledger remains at 0035 and contains zero execution commands, command events and strategy requests. [OAuth recovery](../../docs/runbooks/mainnet-reconciliation-owner.md#resume-oauth-after-a-signing-credential-is-disclosed)

### Bundle 1.8.2 and engine 0.5.2 verification on 2026-12-08

| Verification | Exit and evidence |
| --- | --- |
| `pnpm run verify` and `pnpm --dir apps/dsh-plugin run typecheck:tests` | Exit 0 for both. Workspace build, format, lint, strict source and test types, Bundle validation, SDK and unit tests passed. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 caffeinate -i uv run --project python --locked --offline --extra vectorbt --extra qlib pytest -q --tb=short --disable-warnings` | Exit 0 with 1,226 passed and 83 skipped. An earlier full run exited 1 with two timeouts during candidate replay and the simulated paper process startup. The same two tests passed when rerun in the original environment. |
| `BYBIT_TEST_POSTGRES_URL=<loopback fixture> BYBIT_QUANT_TESTNET_HOST_PROBE=1 python -m pytest -q --tb=short --disable-warnings` with `test_postgresql_migrations.py`, `test_bybit_mainnet_{proposal_process,control_process,exit_process,emergency_process,conditional_exit}.py` | Exit 0 with 36 passed in the isolated PostgreSQL 17 and SQLite environment. The suite uses the built Host and Nautilus sandbox. An earlier combined run exited 1 after one partial-IOC startup timeout. The isolated rerun and the 36-case suite both passed. |
| `pnpm run python:lint`, `pnpm run python:typecheck`, `pnpm run openapi:check`, `pnpm nx show projects --json` and `pnpm nx graph --print --open=false` | All exited 0. The Nx graph contains nine projects and nine workspace edges. |
| `pnpm run security:secrets`, `pnpm run security:deps`, `pnpm run sbom`, `pnpm exec nx run quant-data:sbom` and `git diff --check` | All exited 0. Both dependency audits reported no known vulnerabilities in scope. pip-audit skipped the six editable workspace distributions. The generated TS and Python CycloneDX files describe the locked environments. |
| `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | Exit 0. The pinned algorithm container isolated the host filesystem and network, enforced a read-only root and removed the container on timeout and abnormal exit. |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive <1.8.2 archive>`, `DSH_BUNDLE_ARCHIVE=<1.8.2 archive> pnpm --dir apps/dsh-plugin run bundle:lifecycle`, and `shasum -a 256 --check SHA256SUMS` | All exited 0. The archive contains the declared patch and Host and Client entries. DSH 0.2.2-rc.5 exercised official Host Plugin Manager installation, upgrade, failed-install recovery and removal in disposable Profiles. The CLI lifecycle also covered downgrade. Credentials, configuration and history fixtures survived. All 11 artifact digests matched, with zero exchange requests in the lifecycle smoke. |
| Packed native runtime and new SQLite ledger | Offline `uv pip install` with the artifact's hash-pinned requirements and six wheels exited 0. All three installed Mainnet entry points returned help. The package's protected migration rejected a zero-byte file with exit 1. With the documented `PRAGMA user_version=0` initialization, both the installed wheel migration and `pnpm db:upgrade` exited 0 at revision 0035. |
| `dsh plugin --profile desktop add <1.8.2 archive>` and Electron Plugins inspection | CLI exit 0 with the desktop Host stopped. Electron shows 1.8.2 enabled and running, and the retained configuration layer enabled. The existing managed patch, other package sources and 11 user-state files matched the owner-only pre-upgrade backup. The CLI `--dump-config` returned exit 1 for this Electron-managed Profile. Electron supplied the runtime confirmation. |
| Current Mainnet public reachability and acceptance | The public time and BTCUSDT instrument endpoints returned HTTP 200 and Bybit code 0. The operator's 0035 SQLite ledger and restored 0034 backup passed integrity and count checks. Signed GETs and private WebSocket reconciliation for the current release await a replacement V5 signing pair. The real order, fill, reduce-only exit and recovery receipts remain pending. |

The desktop Profile uses the archived Bundle with SHA-256 `09d0efe20e99bdccbc5de9af86333440256d6645f56c44bb9e39bc49f70e58ae`. The 1.8.1 archive and the owner-only pre-upgrade snapshot remain available for rollback. The feature branch and candidate downloads are tracked by the existing draft PR. [Upgrade runbook](../../docs/runbooks/dsh-bundle-upgrade.md) · [Draft PR #1](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

### Demo process CI correction on 2026-12-08

CI run `48035289222` failed in the Demo order projection check and skipped the download job. The fixture changed the `updatedTime` of unchanged orders on every read. That timestamp feeds the event ID hash used to break sort ties, so order could flip between revisions. The test now gives the static orders a stable venue timestamp and compares the complete projections by order ID. Sorting preserves the duplicate count. [Failed CI job](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/48035289222/job/147370378312)

| Verification | Exit and evidence |
| --- | --- |
| `pnpm exec nx run @bybit-quant/dsh-plugin:test:demo-process --skip-nx-cache` | Exit 0. The uncached Nx target built the Host and passed the isolated Demo observation, order and cancellation suite. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_proposal_process.py` | Exit 0 with seven passes and four PostgreSQL cases skipped in this SQLite run. The separate 36-case run above covers both databases. |
| `pnpm run verify && UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short && git diff --check` | Exit 0. The workspace passed and Python reported 1,223 passed and 86 skipped with the default locked environment. |
| `pnpm run security:secrets` and Ruff check and format on the changed test | Exit 0 for each. |
| Read-only SQLite integrity and counts | Exit 0. The local Mainnet owner ledger reports revision `0035_mainnet_proposal_timing`, integrity `ok`, zero execution commands and zero strategy requests. |
| Public Bybit Mainnet `GET /v5/market/instruments-info` and `GET /v5/market/tickers` for `category=linear&symbol=BTCUSDT` | Both exited 0 with Bybit code 0. The 0.001 BTC minimum quantity was worth 47.405 USDT at the observed last price. At that price the owner's 1× admission calculation requires at least that amount plus the fee buffer. |

### Remote CI and artifact verification on 2026-12-08

The corrected commit `4f86d81bf2cd0409dfd84377e66c8ffed326fbe4` was included in pull-request merge checkout `9e8a0e41bbabd908f09b40e9b4ff80c84b715cf1`. CI run `48048873134` completed successfully for the blocking workspace, macOS Keychain, PostgreSQL and artifact jobs. The separate public Testnet probe returned its known non-blocking failure. [CI run](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/48048873134)

The downloaded artifact `bybit-quant-ci-9e8a0e41bbabd908f09b40e9b4ff80c84b715cf1-1` passed `shasum -a 256 --check SHA256SUMS`. Its manifest recorded the PR head, a clean checkout and run `48048873134`; all 10 payload receipts matched their byte counts and SHA-256 values. The payload contains Bundle `@bybit-quant/dsh-plugin` 1.8.2, engine 0.5.2, quant-data 0.2.2, two CycloneDX SBOMs and hash-pinned native requirements. The Bundle SHA-256 is `824ea615f7b7c922efee0dfa3b81d9090fc36c0bc7886d326bfab389a37f4563`. `bundle:check` and the official Plugin Manager lifecycle smoke passed against that archive with zero exchange requests and preserved state.

### Bundle 1.8.1 and engine 0.5.1 recovery verification

| Verification | Exit and evidence |
| --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_proposal_process.py -k 'sqlite and entry'` | Baseline exit 1. The built Host was killed after checkpoint persistence and before transmission. On restart the owner returned `404` and the Host left the original checkpoint pending. Corrected exit 0 with one pass. The restored Host scheduled the next cycle, a delayed POST under the same grant returned `409`, and the next legitimate proposal filled once in the sandbox. |
| `BYBIT_TEST_POSTGRES_URL=<loopback fixture> BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 uv run --project python --locked --offline --no-sync pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_proposal_process.py python/packages/quant-data/tests/test_postgresql_migrations.py` | Exit 0 with 21 passes. Both SQLite and PostgreSQL reject an attempt to abandon an admitted ID, preserve one execution handoff and return the same receipts after owner restart. A protected legacy owner database is refused until migrated. |
| Initial full offline suite and `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/packages/quant-data/tests/test_migrations.py` | The full run exited 1 with 1,219 passes and 86 skips. Its one failure came from the migration test's expected table list omitting `mainnet_strategy_abandonments`. After the fixture correction, all 12 migration tests passed. |
| Final workspace and offline regression | `pnpm run verify`, `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short` and `git diff --check` exited 0. Python reported 1,220 passed and 86 skipped, with upstream deprecation warnings. The separate 21-case database and owner process run covers the SQLite and PostgreSQL recovery paths. |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive <1.8.1 archive>`, `DSH_BUNDLE_ARCHIVE=<1.8.1 archive> node apps/dsh-plugin/scripts/plugin-manager-smoke.ts`, and `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow <expanded archive>` | All exited 0. DSH 0.2.2-rc.5 exercised official installation, upgrade, failed upgrade recovery, downgrade and removal in disposable Profiles. State and managed OAuth fixtures passed preservation checks. Zero exchange requests. The archive scan found no leaks. |
| `pnpm run typecheck:tests`, `pnpm run python:lint`, `pnpm run python:typecheck`, `pnpm run openapi:check`, `pnpm run security:secrets`, `pnpm run security:deps`, `pnpm run sbom`, `pnpm exec nx run quant-data:sbom` | All exited 0. Dependency audits found no known vulnerabilities in the scan scope. pip-audit skips the six editable workspace distributions. Both CycloneDX inventories include the current package versions. |
| `pnpm nx show projects --json` and `pnpm nx graph --print --open=false` | Both exited 0. Nx discovered nine workspace projects and nine internal edges. |
| Desktop Plugin Manager | The Electron Plugins panel confirmed removal of the configuration layer and 1.8.0, installation and activation of 1.8.1, and reinstatement of `@local/bybit-quant-public-markets` 1.0.0. On-disk validation exited 0. The managed patch and all 11 existing Bybit state files matched the pre-upgrade private backup byte for byte. The dashboard entry loaded with the scheduler off and no Mainnet owner bindings. |
| Public Mainnet reachability and ledger integrity | Unauthenticated `GET /v5/market/time` and `GET /v5/market/instruments-info?category=linear&symbol=BTCUSDT` returned HTTP 200 and Bybit code 0. BTCUSDT was trading as a USDT linear perpetual. A read-only SQLite check exited 0 and confirmed revision `0034_mainnet_proposal_abandoned`, integrity `ok` and zero orders, proposals and abandonment rows in the operator ledger. The replacement OAuth signing credential and current signed acceptance remain pending. |

The verified 1.8.1 archive remains under `~/.dsh/local-bundles/bybit-quant-dsh-plugin/` with SHA-256 `eb7841f07fe6ee9c3f7fee1403de49b4281bcfb8eb04875572a9c9428f52a833`. [Upgrade runbook](../../docs/runbooks/dsh-bundle-upgrade.md)

### Previous 1.8.0 CI publication record

The corrective CI run `47750806831` completed successfully for all blocking jobs. Nx/TypeScript/Python/Bundle/security, PostgreSQL migration and execution ownership, macOS Keychain, and verified Bundle/native downloads all passed. The separate public Testnet smoke remains a documented non-blocking failure because the external Testnet response check is unavailable. The prior telemetry race was fixed in commit `20dde8c`, and the synthetic-grant timing repair was verified by this run.
