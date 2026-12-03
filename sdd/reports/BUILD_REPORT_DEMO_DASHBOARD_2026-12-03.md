# BUILD REPORT: Demo account risk and records

## Metadata

| Attribute | Value |
|---|---|
| Feature | Demo account risk, recent fills, paged history and separately approved protective control |
| Date | 2026-12-03 |
| Author | Codex execution under the release coordinator |
| BRAINSTORM | `sdd/features/BRAINSTORM_BYBIT_AI_QUANT.md`, original §18 account workflow |
| DEFINE | `sdd/features/DEFINE_BYBIT_AI_QUANT.md`, AT-016/AT-028 |
| DESIGN | `sdd/features/DESIGN_DEMO_DASHBOARD_2026-12-03.md` |
| Status | TS implementation and final scoped checks complete; installed acceptance/release remain coordinated |

## Mode Selection

| Signal | Observation |
|---|---|
| Manifest | SDK, Host, Client, generated contracts, tests and use documentation |
| Cross-file coupling | Shared generated account contracts; explicit environment/session binding |
| Security surface | Separate local observation/control principals and existing one-time DSH approval |
| LLM prompt items | No new system prompt/model loop; existing navigation draft gains explicit Demo scope |
| Runtime capabilities | Sequential implementation; Python/default-storage work and independent Web acceptance assigned by the coordinator |

**Recommendation and decision:** the coordinator explicitly assigned this bounded implementation and contract coordination. No new execution mode or user approval was needed for source work. The frozen independent review supplied the pre-build findings. No private account or actual user installation was used by this execution.

## Summary

Demo risk defaults to its configured Demo account. Internal paper remains a deliberately selected separate ledger through the existing risk section. Missing or mismatched Demo evidence never selects paper. The Demo account card remains visible when observation is unconfigured; unknown fills differ from a confirmed empty list. Risk and history responses retain generated strict validation, owner session, environment, clock and query-window checks.

Demo protective control requires a distinct `demoEntryControlSocket`, a matching current owner status and one-time DSH approval for the actual tool call. The request ID is derived from that call and preserved on retries. Only freeze/stop are supported. The UI prepares a conversation draft and never dispatches control. Pending counts, outside scope, unknown other orders and cancellation outcomes remain separate from the entry fence; acceptance does not mean cancellation completed.

## Task Execution

| Manifest ID | Task | Executor | Verification |
|---|---|---|---|
| 1 | Demo SDK reads/control, strict scope and mutation uncertainty | This execution | SDK build and 50 Vitest tests passed |
| 2 | Real registered Host risk/history/control paths | This execution | Unix broker + loopback HTTP regression passed |
| 3 | Demo card, fills/history, explicit paper selection and draft-only action | This execution | Final React/actual-bundle unit suite passed |
| 4 | Python contract and default storage separation | Separate coordinator-assigned execution | Python receipts separately owned; final normal unit includes the eight default-isolation groups |
| 5 | Generated OpenAPI/SDK | This execution after Python freeze | Final second export/generation and both drift checks passed |
| 6 | Bilingual docs and existing risk Skill business procedure | This execution | Discovery description/opening retained; only necessary Demo business guidance added |

## Files Changed

| Group | Action | Notes |
|---|---|---|
| `packages/ts/quant-api-client/src/demo.ts`, `demo-control.ts`, `index.ts`, `validation.ts`, `research-contract.ts` | Modify/create | Shared generated risk/history DTOs; exported portable response types; independent control client |
| `contracts/openapi/quant-{demo,testnet,mainnet}.v1.json`, corresponding `src/generated/*` | Generate | Shared environment unions and Demo routes/opt-in metadata; no handwritten DTO clone |
| `apps/dsh-plugin/src/lib/{engine-demo,demo-entry-control,trading-approval}.ts` | Modify/create | Separate transport provisioning, Demo admission policy and original shared DSH caller/approval boundary |
| Host risk/history/trading modules and risk panel contract | Modify | Correct account routing; explicit separate paper selection; no observation-to-control promotion |
| Client risk/strings, exchange book, history and outer Client | Modify | Visible unconfigured Demo entry, abort/reset on ledger switch, environment-keyed remount, honest unknowns |
| `test/demo-dashboard.ts`, SDK `test/demo.test.ts`, existing client/render/process tests | Create/modify | Normal registrations, clocks, approvals, cancellation, pagination and no-valuation cases |
| Bundle patch, Bundle/root bilingual READMEs, Demo runbook, risk Skill | Modify | Nonsecret configuration and user workflow; no change to frozen Skill trigger descriptions or blind intents |

The storage helper, `host-config.ts`, `state.ts` and their minimal runtime integration belong to the separate default-isolation owner. Versions, lockfiles, SBOM, release/install and commits belong to the coordinator.

## Drift Detected

| Finding | Decision | Action |
|---|---|---|
| Frozen old Demo risk mapped to paper; fills/history hidden | Original §18/AT-016 requirements remain authoritative | Demo default route and explicit paper selection; visible Demo records |
| New default `/demo/status` field broke exact old 1.5.2 observer | Independent mixed-version reproduction; coordinator-approved correction after first freeze | Default old shape preserved; new SDK explicitly requests `include_entry_control=true`; no permissive validation |
| First contract freeze required a second export | Necessary approved exception, not repeated tuning | Python dual-shape tests first; then second OpenAPI/SDK export; subsequent commands only check |

## Verification Results

### Incremental Verification

| Command / method | Exit | Result |
|---|---:|---|
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi --skip-nx-cache --output-style=static` | 0 twice | Original freeze and necessary compatibility re-freeze; all six documents exported in each sequence |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/quant-api-client:generate --output-style=static` | 0 twice | Exactly one generation per approved source freeze |
| `pnpm --dir packages/ts/quant-api-client run build` | 0 | Portable SDK declarations |
| `pnpm --dir packages/ts/quant-api-client exec vitest run` | 0 | Final 50 tests across six files; includes legacy opt-in status, clocks, scope, history, cancellation and timeout uncertainty |
| `pnpm --dir packages/ts/quant-api-client run typecheck` | 0 | Strict source/test/tooling types |
| SDK `generate:check`, engine `openapi-check --skip-nx-cache` Nx targets | 0 | Final generated artifacts match frozen source |
| `pnpm --dir apps/dsh-plugin run build` | Initial 1, corrected 0 | Fixed a missing public `DemoObservation` type export required by declaration emission |
| Plugin `typecheck` and `typecheck:tests` | Corrected 0 | First attempted concurrently with a cleaning build and saw absent dist files; ordered retry passed |
| `node test/client-risk.ts`, exchange-book/history tests | 0 | Includes both languages, explicit paper, late-response abort, draft-only Demo and unknown fills |
| `node test/demo-dashboard.ts` | 0 | Actual built Host, canonical same-user Unix brokers, real loopback HTTP, strict account routing, rejected/cancelled approvals and stable IDs; no external fetch allowed |
| `pnpm --dir apps/dsh-plugin run test:unit` | Initial 1, corrected 0 | Old render assertion required hiding Demo; replaced with visible-unconfigured/unknown checks, then the entire suite passed |
| Plugin and SDK lint | 0 | Zero errors; existing warning diagnostics remain |
| Final joint plugin build followed by strict plugin source/test types | 0 | Final opt-in SDK and frozen default-isolation source compile; coordinator's subsequent root build also reported 0 |
| Final normal `pnpm --dir apps/dsh-plugin run test:unit` | 0 | Entire suite passed on stable dist, including Demo actual Host, both languages, fill unknown/empty and eight default-isolation groups |
| `pnpm run format:check` and `git diff --check` | 0 | One test-only formatting correction; final checks passed |
| `pnpm --dir apps/dsh-plugin run bundle:check` | 1 at last attempt by this execution | Legacy operator smoke expected no environment marker in its synthetic credential fixture; corresponding test correction remains owned by the default-isolation/coordinator workflow |

No production source or packaged README changes remain pending from this execution. The coordinator owns the final bundle smoke, full root gate, exact archive and installed Web receipt.

### Verify Gate

| Attribute | Value |
|---|---|
| Kind | Scoped build/typecheck/test and generated-contract checks |
| Status | Final joint build/types/unit and scoped SDK/contract/format checks passed; bundle smoke/full root and installed acceptance are separately coordinated |
| Project gate | The original `pnpm run verify`/release gate belongs to the coordinator and is not claimed by these scoped commands |
| Manual UX receipt | Independent installed Chrome/DSH acceptance is in progress under a different reviewer; not self-approved here |

## Acceptance Test Verification

| ID | Scenario | Status |
|---|---|---|
| AT-016 slice | Wrong environment/session rejected; Demo does not fall back to paper; explicit paper selection remains independent | Offline SDK/Host/React pass; default-storage review separately owned |
| AT-028 / original §18 slice | Demo risk/records visible, pages bound to query, emergency draft targets configured Demo control | Offline pass; final installed Web receipt pending |
| Approval boundary | Observation alone, legacy/null status, rejected/cancelled approval and wrong Profile cannot dispatch Demo control | Offline pass |

These do not certify a private Demo account, real signed order/cancellation, whole-product acceptance or completed release.

## Advisor Ledger

| Review | Finding | Decision |
|---|---|---|
| Frozen Demo dashboard review | Wrong risk ledger/stop target and hidden Demo records | APPLIED |
| Independent exact old observer against new owner | Unsolicited default status metadata rejected by strict old schema | APPLIED through explicit opt-in; old default shape retained |
| Independent Web review | Default profile/legacy state isolation requires separate correction | Assigned separately; final receipt pending |

## Issues Encountered

| Issue | Resolution | Impact |
|---|---|---|
| SDK response alias not reachable through public barrel | Exported `DemoObservation` | Declaration build now portable |
| Dependent typecheck run during dist cleanup | Retried after successful build; no validator loosened | Test orchestration correction |
| Existing render test encoded hidden Demo behavior | Updated to new visible-unconfigured contract | Regression now protects original business requirement |
| Mixed-version optional metadata is still an unknown field to old strict clients | Explicit query opt-in, field-specific omission when not requested | Required compatibility repair |
| A full unit attempt overlapped dist cleanup | Waited for the coordinator's stable final build, then read-only retry passed | No absent artifact was counted as a passing test |
| New default-isolation test used a repository-root-relative CLI path | Its owner changed it to `import.meta.url`; normal app working directory and final full unit passed | Preserves the normal test entrypoint |
| Operator smoke expected the old untagged credential-fixture shape | Reported to its default-isolation owner; no runtime schema or permission check relaxed | Final bundle smoke tracked by coordinator |

## Deviations from Design

Only the documented, coordinator-approved compatibility correction changed the initially frozen wire presentation. No resume, generic order writer, private credentials, actual order or observation-derived permission was added. Shared approval extraction preserves Mainnet/paper behavior and keeps each handwritten file under 500 lines. Self-review targets deep ownership of transport/scope, control admission and UI state; design-effort percentage is unmeasured.

## Blockers

No unresolved blocker in the implemented Demo SDK/UI/Host scope. Source and dist are frozen for the coordinator's packaging. Full root/release gates and independent installed Web acceptance remain separately owned.

## Final Status

### Overall: IN PROGRESS

All assigned TS implementation and final joint scoped checks are complete. Overall product/release acceptance remains IN PROGRESS under the coordinator; this report does not self-approve the independent installed UI or the complete project gate. No TODO/FIXME substitutes for requested implementation.

## Installed follow-up

The installed 1.6.0 review reproduced duplicate risk panels during normal polling. The independent before receipt, credential findings and the 1.7.0 installed review are recorded in the [1.7.0 acceptance report](ACCEPTANCE_1_7_0_2026-12-03.md).
