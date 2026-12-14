# DSH research team

The original v1 design is recorded below. The current sentiment input and
v2 prompt are described in [DSH sentiment evidence](DESIGN_DSH_SENTIMENT_EVIDENCE.md).

The existing DSH auto-cycle uses a single Agent. Section 9 and AT-023
call for independent Market, Technical, Sentiment, Strategy, Bull, Bear,
Risk and Portfolio Manager roles with auditable structured output.
This increment adds an explicit Testnet research workflow on the installed
DSH Agent service. [Define](DEFINE_BYBIT_AI_QUANT.md)

The Host starts one job for an eligible symbol and retains the request's
fresh public market, indicator, funding, strategy and configured risk facts.
A credential-free client is pinned to the Testnet public origin. Its symbol
catalogue is isolated from the legacy market client's cache. The existing
configured and saved allow-lists narrow both catalogues.
Headline, social and repository context that the Host lacks is explicitly
unavailable. Run the seven analysts in batches of at most three. Give
each agent only the report tool and an expiring single-use ticket. Run a
separate Portfolio Manager after all seven receipts. The manager receives
the exact input snapshot and specialist outputs as evidence. The Host owns
symbol identity, input time, expiry, risk arithmetic and the strategy
allow-list. Reports and proposals are research evidence and confer no
order or Testnet approval authority.

The start tool returns a job ID while the scoped DSH turns proceed. The
status tool never starts an Agent. Persist the snapshot, roles, proposal
and final status in a separate per-job record beside the Host state.
Host shutdown cancels active sessions and invalidates tickets. A bounded
clock caps the entire job, with cleanup fences for late or uncertain Agent
handles. Incomplete, out-of-scope or expired results yield no proposal.

## LLM Prompts

| Name | File | Version | Model | Input | Consumer | Completion |
| --- | --- | --- | --- | --- | --- | --- |
| DSH specialist | `prompts/bybit-quant/research-team-v1.ts` | v1 | selected DSH default route | Fixed role plus bounded Host facts in a follow-up | Scoped `quant_submit_research_report` | One accepted assessment, stance, limitations and exact evidence references |
| DSH portfolio manager | `prompts/bybit-quant/research-team-v1.ts` | v1 | selected DSH default route | Host facts and all seven accepted reports in a follow-up | Scoped `quant_submit_research_report` | One accepted bounded proposal or flat assessment |

Both turns are one-shot. Their system sections specify accepted tool
arguments, incomplete-context rules, evidence provenance and one accepted
report per ticket. The Host injects the typed canonical fields current at
runtime. The manager uses an exposure fraction of equity in [-1, 1].
Approximate downside is `abs(entry - stop) / entry * abs(exposure)`.
Directional proposals require available market, technical, strategy and risk
receipts, a ready strategy, and a stop and target on the correct side of the
observed public price. Spot proposals support long or flat. Flat carries zero
exposure and null risk prices. Validate inputs independently of the prompt.

## File manifest

| Files | Responsibility |
| --- | --- |
| `research-team-contract.ts`, `research-team-v1.ts` | Typed reports, proposals, prompt and expiry rules |
| `research-team-agent.ts`, `research-team.ts` | Ticket-bound turns, aggregation, cancellation and bounded job state |
| `research-team-store.ts` | Immutable per-job terminal records and readback |
| `host-tools-research-team.ts`, `host-runtime.ts`, `index.ts`, `ai-strategy-evidence.ts` | Host catalogue, public evidence, strict tools and optional Agent service |
| DSH integration tests, bilingual README and build report | Full Host path, security fences, restart readback and model-evaluation limits |

Run the built Host with deterministic substituted DSH Agents and public
market fixtures. Verify eight distinct sessions, complete schema output,
input freshness, missing-data handling, role ticket replay and out-of-scope
strategy, direction and risk checks. A production provider's investment
quality and autonomous trading are separate validation requirements.
