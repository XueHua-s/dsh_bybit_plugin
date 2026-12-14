# DSH Bundle install, upgrade and rollback

Use a versioned tarball from a trusted Bybit Quant build for a deployment. Keep development links for working copies. DSH's automatic Version update applies to eligible registry packages and Git packages pinned to a commit. For a `link:` or local tarball installation, use the removal and installation sequence below. [Official DSH Plugin Manager](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/boot/plugin-manager/README.md)

## Prepare both artifacts

Keep the previous working archive and its recorded SHA-256. For a linked installation, retain an archive of the working package before rebuilding its source. Build and pack the candidate into a separate, retained directory outside the checkout. Run the workspace gate from the candidate source before deployment.

```sh
umask 077
BUNDLE_DIR="$(mktemp -d "$HOME/bybit-dsh-release.XXXXXX")"
pnpm install --frozen-lockfile
pnpm build
pnpm bundle:check
pnpm --dir apps/dsh-plugin pack --pack-destination "$BUNDLE_DIR"
```

Set `CANDIDATE_ARCHIVE` and `PREVIOUS_ARCHIVE` to the two exact absolute paths. Check the files that will be given to the manager. For existing release material, compare each digest with its trusted release record. Keep both archives available at their original paths through the rollback window.

```sh
pnpm --dir apps/dsh-plugin run bundle:check --archive "$CANDIDATE_ARCHIVE"
pnpm --dir apps/dsh-plugin run bundle:check --archive "$PREVIOUS_ARCHIVE"
shasum -a 256 "$CANDIDATE_ARCHIVE" "$PREVIOUS_ARCHIVE"
```

On an existing Profile, record its selected Bundle version, enabled rows, configured state locations and database revision. Quiesce the scheduler and state writers. Keep an owner-only copy of `$DSH_HOME/bybit-quant/` and any separately configured state files outside the checkout. The default DSH Home is `~/.dsh`. Back up SQLite or PostgreSQL using its database recovery procedure. Keep archives of credentials and user state private and separate from the Bundle artifacts. [Database backup and recovery](../../sdd/reports/ADR_MIGRATION_BACKUP.md)

Upgrade the Python engine separately from the DSH Bundle. Install all six wheels from the same verified download into a fresh environment. Older quant-execution 0.1.0 wheels may lack the proxy module imported at startup, even on a direct connection. Keep the previous environment for rollback.

For unattended Mainnet operation, pair Bundle 1.8.5 with engine 0.5.5, quant-execution 0.1.1, quant-data 0.2.2 or later, and ledger revision `0035_mainnet_proposal_timing` or later. Testnet and Demo owners use `0031_native_protection_history` or later. With writers stopped, confirm the database path or PostgreSQL service, verify the backup, run the database upgrade there and check its revision before restarting the owner. The migration preserves existing snapshots, grants, order history and proposal receipts, and records proposal intake times for new requests. It records successive protection causes from the upgrade onward and retains the audit trail for Mainnet strategy proposals and recovery. Where an older owner overwrote a cause, only surviving evidence can be recovered. Once the new ledger contains protection records, a destructive downgrade is refused. Use the verified backup for rollback and retain the post-upgrade database for audit.

For a dashboard JSON snapshot, the installed `npm run backup -- create "$STATE_FILE"` command produces a raw `.bak` payload and a v1 checksum manifest. From 1.4.13 the dashboard writes its rolling copy to `.previous`. If replacing a snapshot is interrupted, keep the adjacent `.manifest.json.work` directory and restore through the manifest. The 1.4.12 restore command can read the last committed copy. Before rolling back to a 1.4.12 Host, create a snapshot at an explicit path outside the state directory because that Host overwrites its own rolling `.bak` file. [Installed backup commands](../../apps/dsh-plugin/README.md)

## Install or replace

1. Confirm the target Profile in DSH. Use the official `plugin_manager` operations or their equivalents in the Plugins panel. On a fresh Profile, start with Install.
2. For a linked or local tarball installation, retain the archives of any configuration-only Bundles that target the product. Remove those Bundles first, then use `remove_bundle` for `@bybit-quant/dsh-plugin`. Verify that its tools and Bundle rows have been removed when the manager applies the change. The `desktop` Profile uses the Electron application's Plugins panel. For CLI-managed profiles where the Host Plugin Manager is unavailable, stop the Host and use `dsh plugin --profile <profile> remove @bybit-quant/dsh-plugin`.
3. Use `install_bundle` with the verified candidate archive's absolute path. In the desktop panel, select **Enable now** when the installation receipt offers it. Confirm that the Bundle is selected as intended. Restart DSH if it requests a restart or if the loaded Host is missing its dashboard entry. For CLI-managed profiles with the Host Plugin Manager unavailable, use `dsh plugin --profile <profile> add <absolute-archive-path>`.
4. Reinstall the retained configuration-only Bundles after the product. Verify the saved version and loaded Host tools, then open the Bybit dashboard in the same Profile. Run `quant_list_strategies` and check the displayed strategy settings, history and existing credential status. Keep order execution disabled during this check. If an engine is connected, verify its observation endpoint and the intended database revision before resuming writers.

On DSH `0.2.2-rc.5`, handing a local archive directly to Install over a linked package returned success in a rehearsal without establishing that the expected Host was loaded. Confirm the saved source, loaded version and runtime behavior after the removal and installation sequence. Package metadata and patch changes belong to the official manager.

If an open Web tab turns blank after restarting DSH 0.2.2-rc.5, reload the tab and open Bybit in the sidebar. This restored the installed dashboard and its saved watchlist. The same blank tab was reproduced in a clean DSH Profile with no Bybit Bundle. [Dashboard verification](../../sdd/reports/BUILD_REPORT_DSH_DASHBOARD_1_4_12_2026-12-02.md)

## Roll back or uninstall

If the candidate fails acceptance, remove it and reapply the previous product and configuration layers in the installation order above. Repeat the version and runtime checks. Keep the current user records in place for a package-only rollback. If a schema change requires data recovery, follow the database restore procedure against an independent target and validate before cutover. Compare and recover individual user state files only while their writers are stopped. For uninstall, remove the Bundle through the manager and retain the user data for a future reinstall.
