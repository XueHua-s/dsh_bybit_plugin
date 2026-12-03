# DSH plugin UserMessage boundary (1.7.6)

## Brainstorm / drift

The two Agent submitters supplied only `content` and `source`. Both supported
DSH versions define `Agent.followup(UserMessage)` with an identified user-role
message. The local structural alias omitted `id` and `role`, so permissive test
doubles could hide this drift. This is a message-envelope repair, not evidence
that every old model turn necessarily failed or that ordinary chat is reliable.

## Define

Each research/background submission, including a retry or concurrent research
role, must receive a new UUID, `role: 'user'`, unchanged text, and explicit
plugin attribution `source.kind: 'my-plugin'`. User-role is a conversation role,
not evidence of a human request or trading authorization. Freeze the message,
content array, text block, and source. Keep model selection, token budgets,
prompts, tools, receipts, entry gates and repository-target guard unchanged.

LLM Prompts: true (existing runtime loops; text and loop specification unchanged).

| verify_gate kind | cmd / method | pass_when | threshold | manual_fallback |
|---|---|---|---|---|
| test | `node test/research-team.ts` and `node test/research-thesis-challenge.ts` in plugin | exit 0; strict receiver checks every message, including the existing bounded challenge retry | all | none |
| test | `node test/ai-scheduler.ts` and `node test/ai-scheduler-recovery.ts` in plugin | exit 0; strict receiver checks normal and failure/retry submissions | all | none |
| typecheck | `pnpm --dir apps/dsh-plugin typecheck` and `typecheck:tests` | exit 0 | all | none |
| test | scoped `oxlint` / `oxfmt --check`, diff / line-count review | exit 0; handwritten files <=500 lines | all | none |
| smoke | private before/after observer against each installed official factory | same text/model/setup hashes, new valid immutable envelope | both versions | report unavailable, never invent a model run |

## Design

Keep construction at the existing optional Agent service boundary. Export one
readonly narrow text-message type and one factory in `ai-agent-services.ts`.
Use Node's `randomUUID` and freeze newly allocated objects. A primitive text
input requires no general clone, visitor, extra runtime package or workspace
module resolution. This is a runtime structural equivalent of the public
factory for this plugin's single-text-block messages; it does not implement the
SDK's generic multimodal factory or its compile-time branded ID type.

Official interfaces verified in installed 0.2.2-rc.5 and 0.2.3-alpha.3:

- [UserMessage and createUserMessage, rc.5](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/llm/llm/src/message.ts)
- [Agent.followup(UserMessage), alpha.3](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.3-alpha.3/packages/core/agent/src/runtime-types.ts)

The SDK factory supplies a fresh ID and deep immutability. `my-plugin` is an
extensible producer label retained from the existing integration, not `human`.
No caller may supply a reused ID. The factory does not trim/rewrite text.

### LLM Prompts inventory (preserved)

| Inventory | Runtime / consumer | Type | Input/output; closed decisions |
|---|---|---|---|
| Research | `research-team-agent.ts`; existing research-team-v4, research-team-scheduled-v6 and research-challenge-v3 prompt files | loop | Existing fact/retry text -> role-restricted tools and accepted receipts; original default model/budgets and retry bound |
| Background | `ai-scheduler.ts`; background-paper-v1, background-loop-v5 and background-testnet-v2 | loop | Existing start text -> cycle-restricted tools/receipts; existing model, tokens, gates and backoff |

No prompt is authored or tuned; byte hashes of observed prompt/content and
selection/tool setup are compared in the private pre/post receipt. Existing
loop specs remain authoritative. No new model evaluation is performed here.

### File manifest

- `src/lib/ai-agent-services.ts`: strict boundary type and constructor.
- `src/lib/research-team-agent.ts`, `src/lib/ai-scheduler.ts`: use constructor.
- `test/agent-message-contract.ts`: independent public-contract assertion.
- Existing research-team / thesis-challenge / scheduler fixtures and regression:
  assert actual submitted messages and fresh IDs on normal/retry paths.
- Plugin `package.json`, `README.md`, `README.zh-CN.md`: version 1.7.6.
- This feature and `sdd/reports/BUILD_REPORT_AGENT_USER_MESSAGE.md`: audit trail.

Paths above are relative to `apps/dsh-plugin` except SDD. Root README, CI,
distribution scripts, source-target guard and unrelated changes belong to other
authors. No dependency/lock change or database migration is required.

Complexity review: 8.75/10 (seven observed diagnostics pass: one construction
boundary, small explicit contract, narrow module, no pass-through layer,
unchanged authority boundary, useful contract regressions, no generic clone).
Design-time investment ratio is not independently measurable; no score claimed
for that row. The constructor removes duplicate boundary knowledge from callers.

## Baseline / evidence boundary

Before code, a private probe invoked the actual packaged research and scheduler
submit chains from the exact 1.7.5D archive (SHA-256
`0dc9e21563d90e4265d1698052eddfad80701ef7f9191d1f18b738ead3945f2a`).
Actual official factories passed the frozen oracle in both hosts; product
submissions lacked `id`/`role` and were mutable. A strict observer's rejection
then yielded bounded research failure / scheduler backoff. That receiver is a
controlled contract observer, not actual Agent/LLM execution. No model, network,
credential, account or order was used. The independent reviewer retains separate
official/model/routing acceptance; this author does not certify those outcomes.
