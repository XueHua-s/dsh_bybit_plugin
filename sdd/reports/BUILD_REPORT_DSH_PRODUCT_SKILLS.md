# DSH product Skills build report

Date: 2026-11-23
Scope: six named §17 Skills and official §4 lifecycle verification.
[Design](../features/DESIGN_DSH_PRODUCT_SKILLS.md)

The packed Bundle contains all six `SKILL.md` assets. The Host registers
them in a single bundled provider when the Profile has the DSH registry.
Catalog entries carry both model and user invocation availability. The
official `skill` tool retrieves the selected body on demand. DSH owns
provider removal and catalog invalidation. Installed SDK tests verified
those behaviors at `0.2.2-rc.5` without using credentials or exchanges.
[Versioned skill API](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/subsystems/skills.md)

## Verify Gate

| Command | Exit | Result |
| --- | --- | --- |
| Installed `dsh --version`, `git ls-remote` for the release tag, and read-only source inspection through GitHub | 0 | Found `0.2.2-rc.5` and exact tag commit `9c2670d3bce5275e0d1610272958121af87787bb`. Read the matching architecture, registry, consumer and bundled provider. The old plugin authoring Skill path returned 404 on this tag and the pinned provider source supplied the relevant interface. |
| `python3 /Users/litlesnow/.codex/skills/.system/skill-creator/scripts/quick_validate.py` for each directory in `apps/dsh-plugin/skills/` | 0 | All six metadata files passed. An initial invocation inside the locked project Python environment exited 1 because it lacks PyYAML. System Python already had PyYAML 6.0.3. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm run typecheck:tests` with the same Nx settings | 0 | Source and test checks, Bundle and SDK checks, unit suites and tooling passed. The pack check confirmed six valid metadata records and six loadable bodies without workspace modules. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official Plugin Manager installed 1.4.5 and upgraded to a synthetic 1.4.6. All six skills appeared in the registry and loaded through the official `skill` tool. The upgrade exposed the deliberately altered body. A rejected 1.4.7 package restored 1.4.6. Uninstall removed all six entries. Synthetic user-state hashes were preserved throughout. The official CLI round trip also verified downgrade and removal. |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_strategy_evidence_api.py` | 0 | All 14 targeted API regressions passed. This change touches TypeScript, packaging and Markdown. The preceding full Python run passed 719 tests. |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Rebuilt the 201-component npm and Python SBOMs. Scanners reported no known vulnerabilities. Python skipped six editable workspace packages. |
| `git diff --check`, redacted `gitleaks git` and redacted `gitleaks stdin` on tracked and untracked working files | 0 | No whitespace failures or reported secret findings. |

## Open acceptance

The official loader check proves the installed catalog and body lifecycle.
Production-model adherence, the remaining named §17 tools and active
Profile deployment still require their own evidence. The independent BTCUSDT
paper retry was live with three of 45 observations. Release remains open.
