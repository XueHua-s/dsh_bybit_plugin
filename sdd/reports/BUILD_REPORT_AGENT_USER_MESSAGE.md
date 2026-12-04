# Build report: DSH plugin UserMessage boundary

Date: 2026-12-03. Design:
[DESIGN_AGENT_USER_MESSAGE.md](../features/DESIGN_AGENT_USER_MESSAGE.md).
This is the implementation author's receipt. Separate independent reviewers own
ordinary-chat, actual model, official installation and release acceptance.

## Change and scope

The optional Agent service's old message alias lacked the public DSH `id` and
`role` fields. Research and background submitters now use one narrow constructor
in `ai-agent-services.ts`. It generates a new UUID for every submission, supplies
`role: 'user'`, retains `source.kind: 'my-plugin'`, and freezes the message,
content array, text block and source. Plugin-authored user-role messages confer
no human or trading authority. There is no caller-supplied ID or generic clone.

Only three product TS files changed. The existing prompt files, selected model,
budgets, tool allowlists, permission/receipt gates and repository-target guard
are unchanged. No runtime dependency, lock, database, Python, wheel or schema
change was made. Plugin package and its two packaged READMEs say 1.7.6; root
READMEs and distribution work belong to other authors.

## Frozen baseline and official interfaces

The actual 1.7.5D packaged research-turn and background scheduler submit chains
were invoked without a model. Both emitted only `content/source`, lacked
`id/role`, and were mutable. Actual installed `createUserMessage` factories in
0.2.2-rc.5 and 0.2.3-alpha.3 passed the same pre-code oracle. Controlled strict
observers rejected old submissions, producing bounded research failure / loop
backoff. This demonstrates a contract counterexample; it does not prove every
old real Agent/model invocation necessarily failed.

The public [UserMessage/factory](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/llm/llm/src/message.ts)
and [Agent.followup interface](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.3-alpha.3/packages/core/agent/src/runtime-types.ts)
were checked against the installed versions. The constructor implements the
runtime shape of their single-text-block messages without a Harness workspace
runtime import; it does not reproduce their generic multimodal factory or
compile-time ID brand.

## Verification

Exact 1.7.6 archive SHA-256:
`7ed3ae2393ede9676b0fbf758f7a6a4002885a093d0ec72572aa1e91f95ef1a0`.
Independently extracted 533 regular files; all 490 `dist` files match the common
build used by the tests. Build/pack/check commands were run by the coordinating
agent, not claimed as this author's commands. This author did not rebuild dist.

| Actual command in plugin directory | Exit / observation |
|---|---|
| `node test/ai-scheduler.ts` | 0; strict normal receiver and first-turn failure followed by a fresh-ID retry; same start text |
| `node test/ai-scheduler-recovery.ts` | 0; existing child-process recovery/receipts preserved |
| `node test/research-team.ts` | 0; actual Host research path and concurrent role submissions checked by strict receiver |
| `node test/research-thesis-challenge.ts` | 0; existing bounded missing-challenge retry has a distinct identified immutable message |
| `node ../../node_modules/typescript/bin/tsc --noEmit` | 0 |
| `node ../../node_modules/typescript/bin/tsc -p tsconfig.tests.json --noEmit` | 0 |
| Scoped `oxlint` and `oxfmt --check` on eight TS files | 0; two warnings in existing untouched statements |
| `git diff --check`; changed handwritten line counts | 0; maximum 498 lines |
| Frozen `product-message-probe.mjs`, exact archive, installed official rc.5 and alpha.3 factories | 0 each; both actual product submit chains satisfy the strict envelope; old/new content SHA, model/budget, system-section SHA and tool list match |

Node v22.20.0 was used for the regressions. The official rc.5 factory was loaded
with the app binary in `ELECTRON_RUN_AS_NODE` mode; no app/Profile was opened.
The observer's returned research turn is not a completed research workflow or
an accepted report. No model call, exchange/account operation or order was run.

### Preserved failures and fixture corrections

- New strict scheduler/thesis regressions against the immutable old artifact
  returned 1 (assertion failures); the direct field baseline above establishes
  the envelope mismatch without inferring a cause solely from nonzero exit.
- The first extra OS policy denied all networking and blocked the existing
  synthetic Unix socket; a subsequent IP-denial policy blocked its loopback
  collector. A proposed numeric-address allow rule was rejected by sandbox-exec
  with 65 before tests ran. Final policy allows Unix IPC and `localhost` only;
  the research test then returned 0. These were private test-environment errors.
- The new retry fixture initially made every `whenIdle` reject, correctly
  producing cleanup-uncertain blocking. It now models one failed turn that has
  become idle, so normal cleanup can confirm and schedule the next cycle.
  The intermediate missing-timer assertion was retained. No product timeout,
  backoff, failure criterion or authorization was relaxed.
- The private archive reader initially used a Python-version-unsupported
  `extractall(filter=...)` option (1). It was replaced by validated regular-file
  copying of the same exact archive. The archive was never changed.

The LLM prompt inventory in the design was preserved, not rewritten or tuned.
The frozen observer compares exact text and setup hashes; separate model
evaluation remains outside this implementation receipt. No release, remote
push, installation, profit, complete original-scope acceptance or ordinary-chat
reliability is claimed. Complexity review remains 8.75/10 with design-time
investment ratio explicitly unmeasured.

## Evidence and status

Private raw command receipts, pre-code oracle, unchanged observer, before/after
results and archive manifest are retained in the task-specific private evidence
directory. A privacy-screened `PUBLIC_IMPLEMENTATION_REVIEW.json` is supplied
under this delivery's `evidence/agent-message-implementation/`. Full commands,
exit codes and initial failures are retained; prompts, tickets and account
context are excluded from that public summary.

Implementation and scoped verification complete; independent acceptance and
the coordinating agent's final source/release binding remain separate.
