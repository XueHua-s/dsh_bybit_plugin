# Build Report — Chart market provenance

| Field | Value |
| --- | --- |
| Date / role | 2026-12-04; implementation author, not independent acceptance reviewer |
| Baseline | `1e3fa0655e96e75db63d443c99e2751ce9254144` |
| Brainstorm | [BRAINSTORM_MARKET_DATA_PROVENANCE](../features/BRAINSTORM_MARKET_DATA_PROVENANCE.md) |
| Define | [DEFINE_MARKET_DATA_PROVENANCE](../features/DEFINE_MARKET_DATA_PROVENANCE.md) |
| Design | [DESIGN_MARKET_DATA_PROVENANCE](../features/DESIGN_MARKET_DATA_PROVENANCE.md) |
| Status | Scoped implementation Verify Gate complete; official installed browser/Manager/CI acceptance belongs to independent reviewers |

## Mode Selection

The coordinator explicitly assigned sequential implementation in the existing isolated worktree and assigned the original issue and final acceptance to other reviewers. The shared snapshot and UI contract require a small coordinated change. No new subagent was spawned. No LLM prompt, strategy score, native code or migration changed.

## Summary

The header now says **Trading environment / 交易环境**. A separate, visible row immediately above the displayed price identifies **Market data · Bybit public Mainnet / 行情来源 · Bybit 主网公开行情**, equivalent Testnet/Demo sources or unknown. It also distinguishes received, cached, refreshing, loading and unavailable snapshots. The row is outside collapsed runtime details and wraps naturally on narrow screens.

The Host derives a closed source enum from the actual public client's `marketBase` only after a successful ticker/candle response. It stores this enum with the cached quote, not in the environment/base facts. Failure does not claim an observed source. The classifier accepts only normalized official HTTPS roots from existing `MARKET_ENDPOINTS`; custom/absent/ambiguous inputs become unknown without returning URLs. The browser independently maps only finite known values to text. Old Host snapshots that omit the optional field stay readable and show unknown.

The ordinary public data route remains Mainnet in all three default Profiles. Native Testnet market status, signed/account routes, trading authority, model inputs and research scoring remain unchanged. Plugin is **1.7.8**, engine **0.4.1**.

## Task Execution and Files Changed

| Task | Files / action | Verification |
| --- | --- | --- |
| Bound public-source classification | Create `src/lib/public-market-source.ts` | 38 classifier cases; actual client bases across three environments, canonical official roots and unknown inputs |
| Success/cache projection | Modify `src/host-panel.ts`, `src/client-types.ts` | Normal built Host apply route, three synthetic Profiles, fresh/cache/failure and unsigned public-only fetch guard |
| Separate chart source from Profile | Create `src/client-market-source.ts`; modify `src/client.ts`, `src/client-assets.ts`, `src/client-styles.ts` | 28 bilingual source/status cases plus eight built Client SSR combinations |
| Preserve selection and old-Host behavior | Create `test/{market-source-host,market-source,client-market-source}.ts`; modify `test/{client-snapshot,render}.ts` | Mandatory unit script includes all three new tests; clearing, abort, late response, failed read, legacy/unknown values |
| Current version and user guidance | Modify plugin package, root and plugin bilingual READMEs, plugin `docs/DETAIL.md` | Existing package checker passes; historical acceptance links retain their original versions |
| Auditable requirements and receipt | Create this theme's Brainstorm/Define/Design and this report | Recorded original drift, exact red/green commands, compatibility and pending independent viewport acceptance |

The implementation creates nine files and modifies 13 existing files, 22 in total. Generated dist and the coordinator's SBOM/distribution/acceptance artifacts are outside that count. Twelve changed handwritten TypeScript files have a maximum of **486 lines**, zero over 500. The main Client remains wiring; source and state presentation live in the small component. No duplicate endpoint catalogue or new routing option was added. Scoped design diagnostic meets the eight documented goals; an independent architecture score is not claimed.

## Drift and Compatibility Decisions

The independent 1.7.7 installed HTTP/Chrome receipt showed ordinary unsigned `api.bybit.com` requests while the Testnet native engine used its separate feed. The README already explained this intentional route, but the snapshot lacked a source field and its global Testnet badge could imply that the chart used Testnet. The correction identifies the existing data rather than switching venues or changing authority.

The new snapshot field is optional for existing consumers. Its enum contains no URL/query/account identity. The browser does not infer source from `env`, retained Profile facts, native engine state or its own assumed default. A successful cached value keeps its original source and update timestamp. Symbol/category/interval changes clear the selected data before effects run, and late/aborted responses cannot restore the old quote/source. Existing cache duration, failure behavior and all Profile routing remain intact. The source names describe the configured official public client after response, not independent packet capture or TLS-peer attestation.

No raw captured live response or user data was copied into a committed fixture. Tests use synthetic public envelopes, non-secret sample strings and private temporary state. The new labels never display arbitrary source values.

## Verification Results

Implementation logs are at D8 `evidence/market-data-provenance-implementation/`. These are author-run local checks, not a substitute for independent installed UI or actual public connectivity acceptance.

### Actual red baseline

Before rebuilding, all **214** existing runtime JS files were compared individually with the actual official GitHub 1.7.7 archive SHA256 `3ec2a8dc0a8584eb891578cdf4596a088e79c55c74300d56746d5a58ca82e421`: **214 equal, zero differences**. The subsequent baseline commands loaded those exact runtime bytes:

| Command in `apps/dsh-plugin` | Exit / observed failure |
| --- | --- |
| `node test/market-source-host.ts` | 1; normal Testnet Profile snapshot returned `marketSource=undefined` instead of the actual Mainnet source enum |
| `node test/render.ts` | 1; the built Client lacked the explicit Trading environment label |

`old-runtime-binding.json`, `prebuild-commands.json`, `red-host.log` and `red-client.log` retain the precise binding and failures. No daily Profile was installed. The independent original HTTP/Chrome receipt remains separate evidence of the real-user path.

### Verify Gate

After the production build, the exact Define command was run in `apps/dsh-plugin`:

```sh
node test/market-source-host.ts && node test/market-source.ts && node test/client-market-source.ts && node test/client-snapshot.ts && node test/render.ts && node test/client.ts
```

Final **exit 0, 0.655 seconds**. All six entry scripts completed:

- Three trading environments keep their original public Mainnet route. Fresh responses identify it; cache hits retain the same source/time without a new fetch; failed new selections have no ticker or observed-source field. The fixture refuses non-public origins, non-GET and signed requests.
- Thirty-eight classifier cases separate actual market bases from trading environments. Missing/custom/HTTP/nonstandard-port/path/query/fragment/userinfo/lookalike inputs stay unknown; canonical official roots remain recognized.
- Twenty-eight bilingual component cases cover fresh/cache/refresh/loading/failure, old Hosts and unexpected source strings/objects. They render neither arbitrary URLs nor synthetic private-query markers. Eight additional built-Client combinations verify both explicit trading labels and independent chart-source labels.
- Existing snapshot cancellation, immediate data clearing, late-reply rejection, failure/recovery and unmount checks pass. Existing built Client, SSR and native-display regression checks also complete.

### Complementary Checks

| Command / check | Actual result |
| --- | --- |
| `pnpm --filter @bybit-quant/dsh-plugin build` | 0; 1.449 s |
| `node test/integration.ts` | 0; 0.469 s, existing normal Host/tool/route synthetic integration |
| `pnpm --filter @bybit-quant/dsh-plugin typecheck` | 0; 1.688 s |
| `pnpm --filter @bybit-quant/dsh-plugin typecheck:tests` | Final 0; 1.618 s |
| `pnpm --filter @bybit-quant/dsh-plugin lint` | 0; 0.111 s |
| `pnpm --filter @bybit-quant/dsh-plugin bundle:check` | 0; 2.006 s; existing metadata/version/presentation and isolated temporary pack/installed-command check, not formal release packaging |
| `pnpm exec oxfmt --check` on all 12 changed TS files | 0; 0.097 s |
| `git diff --check` | Final 0; 0.016 s |
| Changed handwritten TS line counts | 12 files; maximum 486; zero above 500 |

An intermediate test typecheck exited 1 through pnpm (tsc reported TS2345): the optional regex match for the source row was not narrowed before `doesNotMatch`. The test now explicitly asserts that the row exists before checking text. The product and runtime assertions were not relaxed. The original failure remains in `commands.json` and `typecheck-tests.log`; the corrected run is in `final-commands.json`.

Production source stayed unchanged after its passing build/types/lint/package check. The only subsequent code correction was the explicit test assertion above and idempotent formatting. At the coordinator's freeze request, all package contents, TypeScript and package READMEs were declared stable; subsequent work is this external-to-Bundle SDD report and private receipt only.

## Acceptance and Advisor Ledger

| Requirement / input | Result |
| --- | --- |
| Actual public client source, independent of trading Profile | Passed normal Host and classifier regressions |
| Correct success/cache/failure and selection semantics | Passed Host, snapshot and Client fixtures |
| Old/unknown source stays readable without URL exposure | Passed bilingual component and full Client SSR cases |
| Direct label readable in both languages at 390 and 1440 | Layout designed to wrap; actual installed viewport verification remains independent-reviewer-owned, not proven by SSR |
| Keep routing, permissions, native engine and model/research contracts | Source diff confined to read-only snapshot provenance and display; no corresponding native/SDK/prompt/score change |
| Coordinator requests small modules / <=500 lines | Applied; main Client 486, all 12 changed TS files within limit |

## Issues, Deviations and Blockers

No unresolved local implementation blocker or prompt/architecture deviation. Official Manager/Chrome/real-public-HTTP viewport evidence, full workspace/CI, regenerated SBOM, immutable final archive/source binding, commit/push and release checks are assigned to the coordinator and independent reviewers. Their completion is not claimed here. Original frozen forward definitions, historical model/economic/venue acceptance and prior reports remain unchanged.

## Final Status

**COMPLETE for the scoped implementation Verify Gate.** Manifest implemented; actual red and green retained; strict types, lint, package/version, formatting and line-count checks passed. No model, account, financial action, daily Profile installation, commit or push was performed by this implementation.

## Next Step

Execute o **SDD Handoff by RDD**. Independent installed-viewport acceptance and formal packaging/release remain coordinator-owned.
