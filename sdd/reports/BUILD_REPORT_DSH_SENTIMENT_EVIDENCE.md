# DSH sentiment evidence build report

Date: 2026-11-23
Scope: §9 sentiment evidence and §17 `quant_analyze_sentiment`, under AT-023 and AT-027.
[Design](../features/DESIGN_DSH_SENTIMENT_EVIDENCE.md)

The Testnet sentiment tool joins funding and open interest with bounded,
timestamped news and discussion. Cointelegraph headline matches use the
publisher feed, and Hacker News comments use the Algolia search endpoint.
The sources have independent coverage states. Raw team excerpts go to the
restricted sentiment analyst. The other roles receive source coverage. The
team archive preserves the sample, prompt version and report with its
existing digest. [Publisher feed](https://cointelegraph.com/rss) · [Hacker News search API](https://hn.algolia.com/api)

## Receipts

| Command | Exit | Result |
| --- | --- | --- |
| `pnpm --filter @bybit-quant/dsh-plugin add --save-dev --save-exact @rgrove/parse-xml@5.2.0` | 0 | Installed the zero-dependency parser. The dependency is bundled in the Host and the ISC license ships under `docs/`. |
| `node apps/dsh-plugin/test/sentiment-evidence.ts` and `node apps/dsh-plugin/test/research-team.ts` | 0 | Validated source independence, unsupported assets, stale and future timestamps, duplicate articles, canonical links, hostile RSS declaration, body limit and untrusted text provenance. The real Host entry tests the dedicated tool, evidence archive and eight role sessions without any credential or order access. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm run typecheck:tests` with the same Nx settings | 0 | Host and Client builds, lint, source and test typechecks, unit tests, packed ISC notice and isolated import, SDK generation/tests and tooling passed. |
| Credential-free `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 node --input-type=module` with `dist/index.js` and direct `quant_analyze_sentiment` | 0 | BTCUSDT `linear` returned one current headline and six qualifying comments. The three Bybit Testnet endpoints and two outside sources returned HTTP 200. The request guard observed five permitted public GETs, zero credential reads and zero exchange writes. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH `0.2.2-rc.5` registered the tool during temporary official Host activation. Install, upgrade, downgrade, rejected upgrade restoration and unload preserved synthetic state hashes. |
| `uv run --project python --locked pytest -q --lf --lfnf=none --tb=short python/packages python/apps` | 0 | All nine cases still failing after the previous high-load recheck passed. |
| `pnpm run python:lint`, `pnpm run python:typecheck`, and `pnpm run python:test` | 0 | Ruff and Pyright passed. The complete suite passed all 719 tests with 283 dependency deprecation warnings. |
| `pnpm run security:deps`, `pnpm run sbom` and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | No known dependency vulnerabilities reported. The Python audit excluded six editable workspace packages. The npm SBOM lists 201 components, including the parser. Both inventories regenerated. |
| `git diff --check`, redacted `gitleaks git` and redacted `gitleaks stdin` on tracked changes and untracked working files | 0 | No reported whitespace faults or secret matches. |

Early disposable Plugin Manager activations rejected the new output schema
with `schema cannot declare both type and oneOf`, then rejected `anyOf`
and numeric and string constraints outside its supported subset. The schema
now uses closed objects and compatible `oneOf` branches. The Host enforces
the field bounds separately. The probe now reports activation diagnostics.

## Open acceptance

The actual model's interpretation and broad social coverage remain unmeasured.
The tool samples one news publisher and one public discussion community for
seven mapped base assets. Provider availability and textual evidence never
grant execution authority. External repository research, authenticated venue
execution and public release remain separate work.
