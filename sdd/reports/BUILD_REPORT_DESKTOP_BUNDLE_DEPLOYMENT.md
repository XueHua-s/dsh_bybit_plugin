# Desktop Profile Bundle deployment

On 2026-11-26, the user authorized replacing the desktop Profile's Bybit Quant workspace link with a versioned local archive. The previous linked Bundle was version 1.4.5. Before building 1.4.6, the rehearsal packed the linked files and confirmed the rollback archive's Host entry, Client entry and Bundle patch matched the linked source. A private backup outside the checkout retained the Profile metadata and four Bybit state entries. Backup bytes were compared with the source before switching.

The embedded DSH CLI rejected `dsh --profile desktop --dump-config` because Electron owns this Profile. The official desktop Plugins panel performed removal of the link, installation of the verified archive and activation. After a normal app restart, the existing sidebar pin returned and the Bybit dashboard opened. The panel's source was `file:` and version 1.4.6. The installed Host and Client entries and patch matched the candidate archive byte for byte. [Official Plugin Manager](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/boot/plugin-manager/README.md) · [Machine-readable receipt](evidence/desktop-bundle-deployment-2026-11-26.json)

The four Bybit state entries retained their original contents. The Profile's base YAML and the Bybit settings were preserved. The desktop app refreshed the position fields of its separate pet widget during restart. The retained 1.4.5 archive makes rollback independent of changes to the checkout. [Deployment procedure](../../docs/runbooks/dsh-bundle-upgrade.md)

| Command or observed action | Exit or outcome | Result |
|---|---|---|
| `pnpm install --frozen-lockfile` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Rebuilt version 1.4.6 and passed the workspace checks. Host startup and dashboard health now derive the version from the package manifest. |
| `pnpm --dir apps/dsh-plugin pack`, `bundle:check --archive`, SHA-256 comparison and Gitleaks on both extracted archives | 0 | Validated both artifacts and scanned more than 3.7 MB of extracted content in each with no leaks. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | With 1.4.6 as the baseline, disposable profiles verified installation, an update to the 1.4.7 fixture and rollback to 1.4.6. |
| `pnpm run sbom` and `pnpm exec nx run quant-data:sbom` | 0 | Regenerated the TypeScript and Python CycloneDX dependency inventories. |
| Embedded CLI `--profile desktop --dump-config` | 1 | The CLI directs this Profile to its exclusive Electron owner. |
| Desktop Plugins Remove, Install and Enable, followed by application restart | Succeeded | The official manager saved a local tarball source. The Host row reported running, and the Client dashboard opened after restart. |
| Private state and archive comparison after activation | 0 | All four state entries and Bybit Profile settings were preserved. The selected dependency resolves inside the managed Profile to an installed copy of the verified 1.4.6 archive. |
| Dashboard **Check engine** | `capability_unavailable` | The read-only engine route responded. A market-engine capability was unavailable in the desktop Profile. Account, reconciliation and execution readiness remain unverified for this Profile. |

The actual desktop Bundle is deployed. Its engine connection, signed exchange acceptance and hosted CI for these changes remain open. The rollback archive was retained alongside the protected backup. No exchange order operation was invoked.

## 2026-11-30 Desktop upgrade to 1.4.7

The installed product and its public market configuration layer were upgraded through the official desktop Plugins panel. I removed the configuration layer first, replaced the product with the verified 1.4.7 archive, then reinstalled and enabled the existing configuration archive after the product. After a normal restart the existing sidebar pin opened the dashboard. The installed manifest, Bundle patch and both runtime entries matched the staged tarball byte for byte. The previous working tarball and protected user state remain available for rollback. [Published manager behavior](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/boot/plugin-manager/README.md) · [Deployment receipt](evidence/desktop-bundle-upgrade-2026-11-30.json)

The Settings panel automatically checked the funded Testnet account. It showed available test funds, additional API scopes and optional IP binding. The authenticated public market engine reported `ready · running`, with market readiness true. The dashboard automation mode was conversation-triggered. Four protected user state files and the desktop base configuration matched the pre-upgrade backup. The product was the sole change to the Profile dependency values. [Testnet account verification](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-11-30-testnet-接入简化)

| Command or observed action | Exit or outcome | Result |
| --- | --- | --- |
| `pnpm install --frozen-lockfile --offline`, then `pnpm install --frozen-lockfile` | 1 / 0 | The offline mirror lacked manifest metadata. The online retry passed supply-chain policy checks for all 320 lock entries. The lockfile remained current. |
| `pnpm run sbom`, `pnpm run verify` and `pnpm run typecheck:tests` | 0 | The workspace and Bundle report 1.4.7. The npm inventory contains 234 components. The final TypeScript build, lint, formatting, SDK, Bundle and test checks passed. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` and the compiled read-limit regression | 1 / 0 | The first Host test caught mixed rounding of monotonic samples. A fractional clock fixture reproduced the 2,001 ms result for a 2,000 ms limit. Keeping the native clock precision fixed the result and preserved suppression until the deadline. The official Host lifecycle passed on the rebuilt archive. [Timing design](../features/DESIGN_OPERATOR_TELEMETRY.md#dsh-host-bybit-reads) |
| Disposable SDK Profile with the actual product and configuration archives | 1 / 0 | Direct product replacement selected the configuration in the wrong order. Removing the layer first and installing it after the product preserved the entire effective Bybit configuration in both upgrade and rollback. |
| `pnpm --dir apps/dsh-plugin pack`, archive verification and redacted Gitleaks scans | 0 | The staged archive contains the selected Host and Client entries and `dsh.bundle` patch. Archive, worktree and history scans had no findings. |
| Official desktop uninstall, install, enable and application restart | Succeeded | The dashboard showed the Testnet account result and authenticated public market readiness. The data-preservation check compared the actual files and the installed archive. |
| `git ls-remote --exit-code origin refs/heads/codex/bybit-ai-quant-sdd` | 0 | The remote remained on `5253775` when checked. Signed Testnet order, fill and reconciliation remain pending on the scoped grant. |

## 2026-11-30 Desktop upgrade to 1.4.8

The official Desktop Plugins panel replaced the installed 1.4.7 product archive with 1.4.8 and reapplied the existing public-market configuration Bundle after the product. The existing Bybit dashboard shortcut returned after a normal restart. The installed manifest, patch and both runtime entries match the candidate archive. The previous product and configuration archives were copied to the private rollback directory and checked against their original digests. [Deployment receipt](evidence/desktop-bundle-148-2026-11-30.json)

The Settings panel confirmed available Testnet funds and showed that account queries were connected. **Check engine** reported `ready · running` with market readiness true. The dashboard reported conversation-triggered automation. All four Bybit state files, the shared DSH credential store and the desktop base configuration passed byte-preservation checks. The product was the sole changed dependency value in the Profile. The current OAuth still awaits a Testnet admission decision before order and fill acceptance. [OAuth verification](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-11-30-固定-oauth-权限与-testnet-执行边界)

| Command or observed action | Exit or outcome | Result |
| --- | --- | --- |
| `pnpm run verify`, `pnpm run typecheck:tests` and `pnpm run sbom` | 0 | Versioned Host and Client built and passed workspace verification and test type checks. The regenerated npm SBOM records 1.4.8 and 234 components. |
| `pnpm --dir apps/dsh-plugin pack`, `check-bundle.ts --archive`, extracted Gitleaks scan and compiled-entry comparison | 0 / 1 / 0 | The archive and secret scan passed. An initial exact comparison against the previously tested 1.4.7 Host detected its embedded version. The corrected comparison verified that the version accounted for the complete Host difference and the Client matched byte for byte. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH `0.2.2-rc.5` verified installation, update, rejected upgrade and restoration, downgrade, uninstall and preservation of synthetic state. |
| Isolated `dsh plugin --profile sdk add/remove` and `dsh --profile sdk --dump-config` with the old, new and configuration archives | 1 / 0 | The first receipt parser did not handle the `!!js` tag in DSH's YAML snapshot. Parsing it as inert text allowed 13 manager and configuration checks to pass. The effective Testnet plugin configuration matched after both upgrade and rollback. |
| Official Desktop removal, installation, activation and restart | Succeeded | The actual installed 1.4.8 archive and the restored configuration Bundle matched the staged files. The saved account could be read, and the dashboard's public Testnet engine was ready. No order operation was invoked. |
| Installed `quant-engine-health` and `quant-engine-bybit-owner preflight --environment testnet` | 0 / 1 | The independently running market engine reported `ready` again. Signed preflight confirmed positive funds and denied order admission with `permissions_unknown_or_excessive` as the sole reason. The protected credential file matched its prior bytes. |

## 2026-11-30 Desktop upgrade to 1.4.9

The official Desktop Plugins panel replaced 1.4.8 with the verified 1.4.9 product archive and reattached the original public-market configuration Bundle. After restart, the existing sidebar entry reopened the dashboard. Settings automatically confirmed the connected OAuth account and available Testnet funds and displayed the engine preflight and separate order approval requirements. The read-only **Check engine** action returned `ready · running` and market readiness `true`. [Deployment receipt](evidence/desktop-bundle-149-2026-11-30.json)

| Command or operation | Exit code | Observed result |
| --- | ---: | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run build`, `pnpm --dir apps/dsh-plugin pack`, Archive check and redacted Gitleaks scan | 0 | Verified candidate manifest, Bundle patch, Host and Client. Scanned 4.64 MB of extracted files with zero findings. Retained verified 1.4.8 and configuration rollback archives. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 passed installation, upgrade, rejected update recovery, downgrade, unload and synthetic user-state preservation. |
| Exact 1.4.8, 1.4.9 and configuration archives in a disposable DSH Profile | 1 / 0 | The first receipt parser environment lacked PyYAML. Running the same probe with the existing system PyYAML verified 13 official lifecycle operations and matching effective configuration after upgrade and rollback. |
| Official Desktop Plugins panel and ordinary restart | Succeeded | Product and configuration were installed and enabled in that order. The dashboard, OAuth settings check and read-only market engine probe passed. |
| Hash and file comparisons | 0 | All 247 compiled entries match the installed product, the retained archive and the current workspace build. The two configuration entries, four Bybit user files, shared DSH credential store and base YAML matched their references. The installed product was the only dependency value that changed. The app refreshed a separate pet widget's `posX` on restart. |
| `git diff --check` and `pnpm run security:secrets` | 0 | The worktree passed whitespace and redacted secret checks. |
