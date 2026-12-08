# DSH renderer crash audit

## Findings

The supplied renderer logs from 2026-12-01 18:32–18:34 all report `Desktop renderer exited: killed` and contain no renderer-console exception. The later web-boot log reports the first failed required entry as `@deepseek-ai/dsh-client-ui-renderer`, followed by dependency failures for locale, layout, sidebar, API gateway and other core entries. It does not identify `@bybit-quant/dsh-plugin` as the failing module.

The plugin bundle and Host lifecycle were independently valid. The plugin package had added `@deepseek-ai/dsh-client-ui-workspace` to its startup injection list in version 1.4.6. That entry is already part of the shipped DSH web profile, so injecting it from the plugin needlessly expands the startup dependency graph.

## Change

Removed the redundant `@deepseek-ai/dsh-client-ui-workspace` injection and bumped the package version to `1.4.10` so Plugin Manager can install the corrected archive.

## Verification

| Command | Exit | Result |
|---|---:|---|
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:build --skip-nx-cache` | 0 | Host and Client rebuilt |
| `pnpm --dir apps/dsh-plugin run bundle:check` | 0 | Packed manifest, isolated Host import and mutation scan passed |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official DSH 0.2.2-rc.5 install, upgrade, downgrade, removal and state-preservation smoke passed |

The crash logs do not prove a plugin-level exception. A fresh desktop launch with the corrected `1.4.10` archive is still required to confirm that the Harness renderer no longer gets killed.
