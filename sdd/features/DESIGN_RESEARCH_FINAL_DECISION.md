# Research final decision projection correction

## Drift and compatibility decision

Baseline 26fe2eab0031e3a3ffe506d506707ca16fef969c. `host-research-panel.ts` falls back from a non-completed job to `frozen_research.proposal`. `host-agent-api.ts` then treats any projected proposal as a unified decision. The original gateway docstring says “already sealed portfolio decision”; the panel design requires unfinished drafts to remain auditable, not accepted as final. This is implementation drift, independently reported and authorized for correction before this implementation.

The existing Host projection owns the distinction: `proposal` is terminal-only and nullable when absent; `provisional_proposal` is a separately validated, bounded frozen projection. Role progress may count a real portfolio draft as a submitted portfolio receipt, independently of overall completion. The Agent API additionally requires completed state before constructing a decision. The Client uses state plus the explicit field to label each card; it never treats a draft as final, even if an inconsistent response contains a non-completed `proposal`.

Keep explicit 409/latest null, 404/503 and latest-selected-job semantics. Keep lawful legacy completed output, original timestamps and expiry; no fallback to earlier successful jobs and no new freshness gate. Malformed present proposals still fail closed. Existing underlying instrument/digest checks remain authoritative. No stored bytes are changed.

## Complexity decision

Concentrate final-versus-draft knowledge in the existing projection and typed display contract; reuse one local card renderer for the two labels. Do not add a store reader, alternate status service, new decision shape, policy toggle or generic lifecycle abstraction. API consumes the bounded projection and preserves its schema. Software-design diagnostic: baseline 6/8 (7.5/10), failing explicit boundary description and safe implementation evolution because a display fallback leaked into the API. Target 8/8 (10/10) for this scoped correction: named separate fields plus normal-entry regression evidence remove that hidden assumption.

## File manifest

| Files | Purpose |
| --- | --- |
| `apps/dsh-plugin/src/{host-agent-api,host-research-panel,research-panel-contract}.ts` | Terminal-only decision and separate nullable draft projection |
| `apps/dsh-plugin/src/{client-research,client-research-strings}.ts` | Final/draft/missing and expiry bilingual display |
| `apps/dsh-plugin/test/{agent-api,research-decision-projection,client-research,research-team,research-team-fixture,research-challenge-fixture}.ts` | Real Host routes/SDK, lawful old data, failures, immutable bytes, bilingual cards and live pending independent-review state; keep the nearly-full team fixture below 500 lines by placing pending-review assertions with the existing challenge fixture |
| `apps/dsh-plugin/package.json`, its two READMEs, `docs/DETAIL.md` | Current plugin version and user-visible semantics |
| root `README.md`, `README.zh-CN.md` | Current Bundle version and affected bilingual usage; historical evidence labels unchanged |
| `sdd/features/DESIGN_DSH_RESEARCH_TEAM_PANEL.md`, `DESIGN_CONTROL_AND_AGENT_API.md` | Correct existing boundary documentation |
| this Brainstorm/Define/Design and `sdd/reports/BUILD_REPORT_RESEARCH_FINAL_DECISION.md` | Drift, implementation and actual verification receipt |

## Tests and evidence

Build a synthetic frozen long proposal using the existing domain validator and immutable store. Through the normal apply-registered HTTP routes and generated SDK, assert failed/deadline, running and unsealed states never supply explicit/latest decisions, while the panel retains a labeled draft. Cover no draft, absent/null final, valid final, expired lawful legacy, malformed fields and corrupt envelope; verify exact stored bytes before and after reads. Keep a red baseline against unchanged 1.7.6 dist. Client checks both languages and an inconsistent non-completed final field. Do not commit the real model's source text or private records.
