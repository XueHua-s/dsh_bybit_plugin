# DSH repository evidence build report

Date: 2026-11-23
Scope: source-level reviews for §6.2, Strategy Researcher evidence under §9 and an explicit reference tool under §17.
[Design](../features/DESIGN_DSH_REPOSITORY_EVIDENCE.md) · [Upstream audit](../../docs/research/github-repository-audit.md)

`quant_get_research_reference` accepts one of the three reviewed IDs and
verifies the immutable source bytes against the audit SHA-256. It returns
the commit, license, path, verification state and the Host's bounded note.
Team jobs preserve reference receipts in their checksummed snapshot. Only
the Strategy Researcher receives the complete notes. The engine's ready
strategy IDs stay authoritative for directional proposals. The public read
boundary applies the same limits to news, social and pinned source inputs.

## Verify Gate

| Command | Exit | Result |
| --- | --- | --- |
| `env -i PATH="$PATH" LANG=C.UTF-8 GIT_CONFIG_GLOBAL=/dev/null GIT_CONFIG_NOSYSTEM=1 GIT_TERMINAL_PROMPT=0` with `git ls-remote --symref`, `git clone --depth=1 --no-checkout --filter=blob:none`, `git ls-tree` and `git show HEAD:<path>` | 0 | Current default branch and commit were verified for TradingAgents, RD-Agent and Qlib. Read relevant README, license, manifests, source and tests without checking out or executing upstream code. |
| `env -i PATH="$PATH" LANG=C.UTF-8 node --input-type=module` loading the three fixed GitHub raw URLs | 0 | All three HTTP 200 receipts matched the raw bytes hashed locally from Git. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 node --input-type=module` with built `dist/index.js` and `quant_get_research_reference` | 0 | All three tool calls returned `matched` and tagged local notes. The request guard counted exactly three public GitHub GETs, zero exchange requests and zero credential reads. |
| `node apps/dsh-plugin/test/research-team.ts` and `node apps/dsh-plugin/test/sentiment-evidence.ts` | 0 | Covered file mismatch, independent HTTP failure, blocked arbitrary paths, exclusion of raw source, private role delivery, archive readback and flat-only behavior while the strategy engine is unavailable. Existing source stream and timestamp cases passed. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm run typecheck:tests` with the same Nx settings | 0 | Host and Client builds, lint, strict typechecks, DSH unit suites, Bundle checks, SDK generation and tooling passed. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH `0.2.2-rc.5` registered the reference tool during official temporary Host activation. Install, upgrade, restore after a rejected upgrade and unload preserved synthetic state. |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_strategy_evidence_api.py` | 0 | All 14 strategy API tests passed. The previous full Python gate passed 719 tests before this TypeScript-only increment. |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated, npm reported 201 components and the audit reported no known vulnerabilities. Six editable local Python packages were skipped. |
| `git diff --check`, redacted `gitleaks git` and redacted `gitleaks stdin` on tracked and untracked working files | 0 | No whitespace failures or reported secret findings. |

## Open acceptance

The deeper source review covers the three §6.2 repositories. The other
upstream reviews, open candidate discovery, actual model evaluation and
isolated execution of new candidates still require evidence. The forward
BTCUSDT paper retry remains independent and live. Its PID and SQLite status
confirmed two of 45 observations. No publication step ran.
