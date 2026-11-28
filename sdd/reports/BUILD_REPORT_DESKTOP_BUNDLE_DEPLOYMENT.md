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
