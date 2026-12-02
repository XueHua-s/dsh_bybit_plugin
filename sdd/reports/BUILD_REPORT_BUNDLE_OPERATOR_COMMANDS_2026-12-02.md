# Installed Bundle commands and Mainnet account reads

Bundle 1.4.11 includes executable JavaScript for `oauth`, `credentials`,
`backup` and `sandbox:run`, plus English and Chinese installation guides.
On the operator's existing Desktop 1.4.10 installation, Node 22.20.0
returned `ERR_UNSUPPORTED_NODE_MODULES_TYPE_STRIPPING` for all four commands.
The OAuth and backup scripts also imported absent source files.
The archive uses the existing TypeScript implementations and package-script
names. Credential output reports presence for both halves of the pair.
[Design](../features/DESIGN_BUNDLE_LIFECYCLE_EVIDENCE.md#installed-operator-commands) · [Node package behavior](https://nodejs.org/api/typescript.html#type-stripping-in-dependencies)

## Archive and lifecycle

The retained `bybit-quant-dsh-plugin-1.4.11.tgz` has 366 regular files,
951,129 bytes and SHA-256
`27125c645c18a2ff1a4c45890bc45535f81000df94bc6eaadd11a42049f49078`.
The operator elected to keep the customized 1.4.10 Desktop installation
and use the verified 1.4.11 archive separately.

| Command or acceptance operation | Exit | Observed result |
| --- | ---: | --- |
| Existing Desktop package scripts in an empty temporary home, before the fix | 1 each | All four exited in the Node module loader. The published archive omitted both package READMEs. |
| `pnpm exec nx run @bybit-quant/dsh-plugin:build --skip-nx-cache`, `pnpm --dir apps/dsh-plugin pack --pack-destination <retained directory>` | 0 | Built the Host, Client and four CLI entries and packed the release artifact. The archive inspector accepted the candidate and retained 1.4.10 rollback archive. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` with Desktop DSH 0.2.2-rc.5 and with official DSH 0.2.3-alpha.3 | 0 each | Both disposable Profiles ran the installed package scripts, preserved user state and managed OAuth, applied an upgrade, recovered from a rejected update, downgraded and uninstalled. The alpha ran on checksum-verified Node 24.23.0. [Official alpha](https://github.com/deepseek-ai/deepseek-harness/releases/tag/dsh-v0.2.3-alpha.3) |
| Exact retained archives with `dsh plugin --profile sdk add` and `remove` in a separate home | 0 | Installed actual 1.4.10, upgraded to actual 1.4.11, restored 1.4.10 and uninstalled. All 285, 366 and 285 installed files respectively matched their archives byte for byte. The synthetic user state matched its initial digest at each step. |
| Installed package scripts `npm run backup`, `credentials`, `oauth` and `sandbox:run` | 0 for successful operations | A dashboard state backup restored the original bytes. Altering its contents caused restore to exit 1 and preserved the current file. Credential setup and status omitted credential fragments. The OAuth CLI accepted a synthetic PKCE callback on loopback with HTTP 200. The sandbox ran a calculation in the pinned Docker container, returned 42 and confirmed cleanup. |
| Extracted-archive Gitleaks check, module comparison and declaration resolution | 0 | The scanner found no leaks. All 139 JavaScript files matched the separate workspace build. Eleven declaration files differed across rebuilds. All 131 relative declaration imports resolved within the shipped package. |
| Protected credential comparison against the candidate worktree, reachable Git history and the retained archive | 0 | Scanned 1,478 files, 3,048 reachable objects and 366 archive members. No known Mainnet, Testnet or legacy credential matched. |
| `pnpm run sbom` and `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | The npm SBOM lists version 1.4.11 and 234 components. The project checks passed, including packaging, type checking, and both dependency audits. Python reported 1,075 passed, 57 skipped and 941 warnings in 672.76 seconds. |

## Mainnet account

A signed Mainnet key-info query at 12:39:56 UTC on December 2 returned
code 0 and reported `Wallet.AccountTransfer` on the current subaccount
credential. The project permission check returned
`permissions_unknown_or_excessive`. The protected owner requires a
separately bound Mainnet subaccount with account-read and derivatives
order permissions. [Key information](https://bybit-exchange.github.io/docs/v5/user/apikey-info) · [Protected owner](../../docs/runbooks/mainnet-reconciliation-owner.md)

At 13:01:51 UTC the clean Host from the exact installed archive exercised
its registered account, USDT-settled linear positions and open-orders tools
against the production venue. The diagnostic used three signed GETs.
The wallet returned a usable balance field and both paginated reads
finished. The credential source retained its original digest. The probe
emitted a redacted summary and sent zero mutation requests.
[Wallet](https://bybit-exchange.github.io/docs/v5/account/wallet-balance) · [Positions](https://bybit-exchange.github.io/docs/v5/position) · [Open orders](https://bybit-exchange.github.io/docs/v5/order/open-order)

At 13:15:54 UTC a fresh signed identity query again reported
`Wallet.AccountTransfer`. The normal workspace launcher then ran
`preflight` with the observed UID for a read-only scope diagnostic. It
exited 1 with `permissions_unknown_or_excessive` and
`order_submission_allowed: false`. The protected credential source
matched its original bytes. The retained archive matched the SHA-256
above and the active Desktop still reported 1.4.10.

The signed fill, reduce-only close, recovery after the fill and subsequent
repository submission remain open. The remote draft currently points to
`127aabc`. [Draft PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)
