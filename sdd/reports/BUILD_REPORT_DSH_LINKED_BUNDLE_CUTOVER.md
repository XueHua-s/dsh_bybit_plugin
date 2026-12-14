# Linked DSH Bundle cutover verification

On 2026-11-26, a read-only inspection found that the existing desktop Profile resolves the 1.4.5 Bundle through a `link:` dependency to this checkout. Official DSH limits automatic updates to eligible registry packages and Git packages pinned to a commit. The linked-source cutover therefore needs a separate operator procedure. [Design](../features/DESIGN_DSH_LINKED_BUNDLE_CUTOVER.md) · [Runbook](../../docs/runbooks/dsh-bundle-upgrade.md) · [DSH Plugin Manager](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/boot/plugin-manager/README.md)

In the exploratory `0.2.2-rc.5` rehearsal, the tool returned `applied` for a local archive missing `dsh.bundle.patch`. A direct Install of a valid candidate over the link also returned `applied`, but the expected Host version and default tool registration assertion failed. These findings apply to direct local Install. The separate official registry update path rejected the deliberately invalid candidate and automatically restored the previous Bundle.

The workspace Bundle checker now also accepts an exact local archive. This deployment check validates the Bybit bundle manifest, its named Host and Client entries and the patch. It reads members without unpacking or running archive code. The deployment runbook combines that check with trusted artifact hashes, explicit removal and installation, runtime verification and an independently retained rollback archive.

| Command or probe | Exit | Result |
|---|---:|---|
| Exploratory `pnpm --dir apps/dsh-plugin run bundle:lifecycle` with direct archive overlays | 1 / 1 | DSH reported `applied` where the metadata rejection or the expected active Host assertion was required. |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive <file>` | 0 / 1 / 1 / 1 | Accepted the packed 1.4.5 Bundle. Rejected synthetic archives missing the Bundle declaration, missing the Client entry or substituting a symlink for that entry. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` on DSH `0.2.2-rc.5` | 0 | Refused automatic update of a link, removed it through the official manager, installed the 1.4.6 fixture tarball, restored the retained 1.4.5 tarball through official removal and installation, then uninstalled. |
| The same lifecycle command on DSH `0.2.3-alpha.2` with Node.js `24.22.3` | 0 | Reproduced the transition and rollback. Both channels verified bundled Skill content and Host tool registration at each version. The synthetic credentials, OAuth files, strategy settings, paper trade history, watchlists and research records retained equal hashes. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`, `pnpm run typecheck:tests`, `pnpm run security:secrets` and `git diff --check` | 0 | Workspace build, formatter, lint, strict type checks, package and generated SDK checks, TS tests and the redacted worktree secret scan passed. |

The 1.4.6 and 1.4.7 archives were temporary test fixtures. The real desktop Profile stayed linked to the checkout, and its state was outside the rehearsal. Installation in the intended deployment Profile, signed venue acceptance and hosted CI remain open. [Machine-readable lifecycle results](evidence/dsh-linked-bundle-cutover-2026-11-26.json)
