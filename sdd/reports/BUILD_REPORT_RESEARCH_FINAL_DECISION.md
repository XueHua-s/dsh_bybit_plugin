# Build Report — Research final decision and frozen draft

| Field | Value |
| --- | --- |
| Feature | Separate terminal research decisions from frozen portfolio drafts |
| Date | 2026-12-04 |
| Author | Implementation agent; independent issue review and final acceptance belong to other reviewers |
| Baseline | `26fe2eab0031e3a3ffe506d506707ca16fef969c` |
| Brainstorm | [BRAINSTORM_RESEARCH_FINAL_DECISION](../features/BRAINSTORM_RESEARCH_FINAL_DECISION.md) |
| Define | [DEFINE_RESEARCH_FINAL_DECISION](../features/DEFINE_RESEARCH_FINAL_DECISION.md) |
| Design | [DESIGN_RESEARCH_FINAL_DECISION](../features/DESIGN_RESEARCH_FINAL_DECISION.md) |
| Status | Complete for this implementation's bounded Verify Gate; independent package/UI/full-workspace acceptance remains coordinator-owned |

## Mode Selection

Sequential default mode: a shared Host projection, existing HTTP response schema and bilingual view require coordinated changes. The coordinator explicitly assigned this implementation and separately assigned original-issue review and final verification. No new agent was spawned. No prompt or native-engine change was needed.

## Summary

Five implementation tasks completed: domain/display projection, unified API, bilingual cards, focused regressions, and version/documentation. Plugin is 1.7.7; native engine remains 0.4.1. Five files were created and 18 existing files modified by this implementation. Generated `dist` is untracked. The coordinator separately maintains generated SBOM/distribution artifacts; their changes are not claimed as this agent's work.

Only a completed job with an actual terminal proposal now supplies a unified research decision. The panel's nullable `provisional_proposal` retains the bounded frozen draft for running, failed and unsealed jobs. A portfolio draft can still count as an accepted portfolio receipt without implying completion of the entire team. The Client shows **Final research proposal** / **最终研究建议**, **Frozen draft** / **冻结初稿**, and an explicit no-final state. Pending review uses a short separate explanation; unfinished status and failure reason remain above it. Expiry is still shown from the original record.

## Task Execution

| Task | Files | Actual verification |
| --- | --- | --- |
| Restore final/draft boundary | `host-research-panel.ts`, `research-panel-contract.ts` | Normal registered Host routes, immutable synthetic records and normal team lifecycle |
| Keep unified decisions terminal-only | `host-agent-api.ts` | Generated SDK plus explicit/latest raw route assertions |
| Label final, draft and missing results | `client-research.ts`, `client-research-strings.ts` | Existing browser harness, 16 additional bilingual state/presence cases |
| Catch regression and legacy compatibility | Six test files below | Four-file Verify Gate exit 0, including a real running challenge lifecycle point with controlled responses |
| Document and version | Package, five user documents, designs and report | Build, production/test types, lint, formatting, diff and TS line checks |

## Files Changed

| Files | Action |
| --- | --- |
| `apps/dsh-plugin/src/{host-agent-api,host-research-panel,research-panel-contract,client-research,client-research-strings}.ts` | Modify five production files |
| `apps/dsh-plugin/test/research-decision-projection.ts` | Create synthetic normal-route regression helper, called from existing mandatory `agent-api.ts` |
| `apps/dsh-plugin/test/{agent-api,client-research,research-team,research-team-fixture,research-challenge-fixture}.ts` | Modify five existing test files |
| `apps/dsh-plugin/package.json` | Current plugin version 1.7.7 |
| `README.md`, `README.zh-CN.md`, `apps/dsh-plugin/README.md`, `apps/dsh-plugin/README.zh-CN.md`, `apps/dsh-plugin/docs/DETAIL.md` | Current installation version/name and bilingual final/draft use; old 1.7.6 acceptance link remains explicitly historical |
| `sdd/features/DESIGN_DSH_RESEARCH_TEAM_PANEL.md`, `sdd/features/DESIGN_CONTROL_AND_AGENT_API.md` | Correct existing projection and response semantics |
| `sdd/features/{BRAINSTORM,DEFINE,DESIGN}_RESEARCH_FINAL_DECISION.md`, this report | Create four auditable SDD documents |

## Drift Detected

The real 1.7.6 fixed-synthetic-input model result independently reviewed by the coordinator was failed/deadline with null final proposal and a retained frozen long draft. The old panel filled its final `proposal` from that draft, and the unified decision API reused it. This contradicted the existing sealed-decision contract. No raw model text was copied into code or Git; all new fixture text and market facts are synthetic.

Compatibility choices, expressly confirmed by the coordinator:

- Explicit existing unfinished jobs keep `409 {code: not_ready}`; latest keeps 200 with null decision. The latest-selected job is unchanged and no older completed result is silently substituted.
- Unknown IDs remain 404. Invalid present proposal fields, frozen/terminal digest mismatches and corrupt envelopes remain 503. A missing/null terminal proposal without contradictory frozen evidence is an absent decision, not a manufactured proposal.
- Lawful historical completed records remain readable without new independent-challenge or present-day freshness requirements. Original observation and expiry timestamps are unchanged. Readback never renews expiry or grants trading permission.
- Unified decision JSON schema and SDK shape are unchanged. Consumers that previously misused the panel's non-completed `proposal` now receive null and must read the explicit draft field. The optional nullable draft field lets existing typed callers continue to omit it.

## Verification Results

These command receipts cover the implementation checks against synthetic fixtures and disposable state. The archived implementation receipt has SHA-256 `18e381c93de8fe815e3dd03a918291bbe2b9abc0520bdc9b80b1b773522ef272`. Independent browser and package results are recorded separately. [Release acceptance](ACCEPTANCE_1_7_7_2026-12-04.md)

### Red baseline

Before the first product build, `cd apps/dsh-plugin && node test/agent-api.ts` against the existing 1.7.6 dist exited **1** at the first new assertion that an explicit failed/frozen job must not be a decision. The pre-build dist hash was not captured, so this observation is not asserted as an independently hash-bound archived-package test. Subsequent fixture additions and SDK-error assertions are retained in source; the old failure is not rewritten as a pass.

One intermediate Client test exited 1 because its old assertion searched all text for the final title; the new no-final explanation legitimately contains the same Chinese words. It now checks actual suggestion-card headings, and the new tests explicitly check both title absence and no-final text. Product behavior was not loosened to satisfy this assertion.

### Verify Gate

In `apps/dsh-plugin`, the exact Define command was run after the final test extraction:

```sh
node test/agent-api.ts && node test/client-research.ts && node test/research-thesis-challenge.ts && node test/research-team.ts
```

**Exit 0; 9.204 seconds.** All four entry scripts completed. The gate covers:

- Failed/deadline, running and unsealed retained drafts; explicit 409 and latest null, including no fallback to an older completed record.
- Four absent/null-final and failed/completed combinations, lawful old completed readback with unchanged expired timestamp, fresh completed explicit/latest output, and no draft card on final jobs.
- Missing ID, malformed proposal, corrupt envelope and completed/frozen mismatch with refusal; exact immutable file bytes remain unchanged on accepted and refused reads.
- The real controlled team reaches independent review with an actual frozen running job. The normal panel shows only its draft, and explicit/latest unified APIs still show no decision before the challenge is submitted.
- Sixteen additional bilingual Client state/presence cases, retained expired drafts, missing finals and inconsistent non-completed proposal responses. Existing text-only rendering, role activity, older job lookup, challenge, follow-up, disposal and repository-view regressions also pass.

### Complementary Checks

| Command / check | Exit and result |
| --- | --- |
| `pnpm --filter @bybit-quant/dsh-plugin build` | 0; final production source and strings built, 1.464 s |
| `pnpm --filter @bybit-quant/dsh-plugin typecheck` | 0; 1.722 s, unchanged production source since this check |
| `pnpm --filter @bybit-quant/dsh-plugin typecheck:tests` | 0 after final extraction; 5.533 s |
| `pnpm --filter @bybit-quant/dsh-plugin lint` | 0 after final extraction; 0.127 s |
| `pnpm exec oxfmt --check` on all 11 changed hand-written TS files | 0; 0.171 s |
| `git diff --check` | 0 after final extraction; 0.046 s |
| All changed hand-written TS file line counts | 11 files, maximum 498; zero over 500 |
| `node test/bundle-presentation.ts` | 0; 1.687 s; synthetic presentation fixtures, not official Manager/release acceptance |

The first placement of running-review assertions expanded the existing 498-line team fixture to 521 lines. Review caught the rule violation before completion. The assertions now live beside the existing challenge fixture; the live lifecycle uses one readable call, with `research-team-fixture.ts` restored to **498** lines and `research-challenge-fixture.ts` at **65**. No limits were relaxed.

## Acceptance Test Verification

| Requirement | Result |
| --- | --- |
| Final-only unified research decisions; explicit/latest compatibility | Passed normal Host/SDK and raw route regressions |
| Audit-readable drafts clearly separated from final/missing suggestions | Passed Host projection and bilingual Client tests |
| Lawful old completion and original expiry retained | Passed; no retroactive challenge/freshness policy |
| Invalid or inconsistent evidence refuses without repair | Passed; byte-preserving reads |
| No model/tool/authority/native behavior change | Production diff confined to read projection and display; native Python/workspace sources and model prompts unchanged |

## Advisor Ledger

| Review input | Decision | Result |
| --- | --- | --- |
| Coordinator confirms existing historical read/expiry and latest semantics | Applied | No new expiry gate or old-job fallback |
| Coordinator requests concise English proposal terminology and pending-review explanation | Applied | Final research proposal; short EN/ZH draft text |
| Reviewer identifies over-500-line test fixture | Applied | Extract to existing challenge fixture; all changed TS <=500 |

## Issues, Deviations and Blockers

No unresolved implementation blocker or architecture/prompt deviation. The new panel draft field is a deliberate additive display-contract change, with the corrected old-field semantics documented above. Whole-workspace tests, independent installed UI/Manager verification, SBOM/distribution generation, package/source binding, release checks, commit and push belong to the coordinator and separate reviewers. This report does not claim they have run for 1.7.7. Previous model, negative-return, incomplete-forward and actual-venue acceptance results are untouched.

## Final Status

**COMPLETE for the scoped implementation Verify Gate.** File manifest completed, actual command exits recorded, historical compatibility and corrupt-record tests passed, no product authorization/prompt change, no unfinished implementation placeholder. No commit, push, account or personal Profile action was performed.

## Next Step

Execute o **SDD Handoff by RDD**. Independent final acceptance, packaging and release remain assigned to the coordinator.
