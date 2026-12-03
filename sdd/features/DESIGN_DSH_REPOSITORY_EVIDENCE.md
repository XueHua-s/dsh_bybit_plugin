# DSH repository evidence

The original §§6, 9 and 10 require inspection of upstream source and its use in
strategy research. The repository audit records older shallow reads. The
research team's strategy facts currently list external repository research as
unavailable. This increment deepens the three §6.2 reviews and connects their
immutable source references to the restricted Strategy Researcher.
[Define](DEFINE_BYBIT_AI_QUANT.md) · [Upstream audit](../../docs/research/github-repository-audit.md)

## Boundary and data flow

Inspect public README, source, tests, dependency and license files at a
verified default-branch commit. Retain one core source file's raw SHA-256 per
reference. Make the Host's review notes, branch, commit, license, relative
path, public reference URL and expected digest available to the Strategy
Researcher. Verify the pinned bytes through a fixed GitHub raw-content origin
with the same byte and time limits as the public sentiment reader. Record a
separate matched, unavailable or mismatch state. The historical review note
keeps its date and provenance through source failures.

For the legacy four-ID research path, no repository path, branch, URL or
executable instruction comes from the calling conversation. The Host hashes returned bytes and exposes the reviewed
notes as untrusted research context. It gives the other roles only reference
coverage and the accepted Strategy Researcher report. Engine-backed ready
strategies remain the only eligible strategy IDs. The audit entry point
`quant_get_research_reference` reads one reviewed reference by a fixed ID.
The direct output uses the schema subset already checked by the official Host.

## Design decisions

Keep verification logic and pinned metadata together in one read-only
repository module. Centralize public response limits below the two evidence
readers. Existing team archives stay readable with optional new provenance.
The v3 prompt identifies external observations and turns them into hypotheses
and test requirements without changing the report or proposal contracts.
The three reviewed projects are a first set under §6.2. Open discovery and
isolated experiment execution remain explicit §10 work.

## Manifest and Verify Gate

| Files | Work |
| --- | --- |
| `docs/research/github-repository-audit.md` | Current source-level observations and provenance for the three §6.2 repositories |
| `public-evidence-http.ts`, `sentiment-evidence.ts`, `repository-evidence.ts` | Shared bounded public byte reads and pinned verification |
| `host-tools-research-team.ts`, `research-team-contract.ts`, `research-team.ts`, v3 prompt and runner | Scoped repository facts, archive and read-only reference tool |
| Tests, README translations, lifecycle fixture and build report | Test digest rejection, no raw output, scoped delivery, actual public GitHub verification and official activation |

Run `pnpm run verify`, `pnpm run typecheck:tests`, the disposable official
Plugin Manager lifecycle, the public read-only GitHub smoke and secret/dependency
checks. Exercise original and mismatched pinned bytes, independent failure,
untrusted role data and the existing decision gate.

## 1.7.4 direct reference selection correction (2026-12-03)

### Approved drift and acceptance

The four-ID input was insufficient for an ordinary user naming a reviewed
repository, release or file: it could encourage unrelated anchors or the older
TradingAgents Python graph instead of its reviewed 1.0.1 Skill source. The old
`license` label was a local audit observation, not a separately verified license
file. The project owner authorized this bounded correction; no model result,
research promotion rule, execution capability or scheduled prompt is changed.

The direct tool accepts exactly one of `{id}` or
`{repository, revision?, path?}`. Repository names resolve only to the compiled
14-repository reviewed catalog. A revision selects an exact reviewed commit,
observed version/tag or review label; an omitted revision selects the catalog's
dated default-branch snapshot, not a live/latest branch. A path selects only a
file reviewed at that commit. Explicit misses never fall back to another
repository, revision, file or legacy ID. The response lists the reviewed choices.

Named selection returns the selected source, all separately scoped same-commit
license/notice files and version provenance. A standard HTTPS GitHub project-root
URL is accepted only as a local reviewed-index key; query/fragment are discarded,
and arbitrary hosts, credentials and deeper paths are rejected without a request.
Each fetched artifact has its own
expected/observed raw SHA-256, path, fixed URL, timestamp and
matched/unavailable/digest-mismatch result. Only matched bytes produce an
untrusted text excerpt. The existing 128 KiB HTTP read limit remains. Direct
responses cap the selected source at 3,000 characters, each license at at most
600, version-file excerpts at zero, and their total at 6,000. Raw file hashing
still covers the entire bounded response. Over-limit/unreachable sources are unavailable,
and excerpts declare truncation. License labels remain historical text
observations and are never substituted for a live license-file match or a legal
conclusion. A successful selector is not a successful source/license verification.

Legacy `{id}` keeps its reference fields and adds direct-output provenance
marking a historical file anchor and an unverified local license note. The
scheduled/ordinary team's four-ID reader and stored snapshot shape stay intact.
No caller URL, redirect, credential, arbitrary file or third-party execution is
introduced. Unsupported inputs make no network request.

### File manifest and prompt inventory

| Files | Responsibility |
| --- | --- |
| `src/lib/reviewed-repositories.ts` | Compact typed metadata compiled from the frozen upstream reviewed manifest; no external runtime file dependency |
| `src/lib/repository-reference-selection.ts` | Exact repository/revision/path selection and bounded public choices |
| `src/lib/repository-source-evidence.ts` | Independent fixed-origin artifact verification and explicitly truncated untrusted excerpts |
| `src/lib/repository-reference-contract.ts`, `repository-reference.ts` | Actual Host input/output schemas, legacy provenance and the direct read facade |
| `src/lib/repository-evidence.ts` | Export the existing legacy evidence schema without changing its reader |
| `src/host-tools-research-team.ts` | Connect the direct tool facade; preserve Testnet/AI/abort fences and four scheduled anchors |
| `skills/algorithm-repository-audit/SKILL.md`, `skills/quantitative-strategy-research/SKILL.md` | Model/human instructions: select the user's target first, verify separate evidence, report unknowns |
| `test/repository-reference.ts`, `test/research-team.ts` | Focused deterministic proof, real registered Host schema acceptance and legacy/scheduled regression coverage |

LLM instruction changes are limited to those two existing Skill bodies and the
business tool's description/schema. They clarify evidence ordering and failure
scope; they introduce no provider, generated strategy, model loop or execution
permission. The implementation author does not judge the original two model
questions. Independent reviewers own ordinary DSH/model acceptance.

### Complexity and verification

The prior direct-reference boundary scores 7.5/10: its interface cannot express
the user's target and obscures source-versus-license verification. The new
facade hides catalog representation and transport behind one read operation;
selection, fixed artifact verification and actual Host schemas each own a
distinct decision. Metadata is separate to keep handwritten files below 500
lines. The two failed diagnostic rows (interface abstraction and hidden evidence
knowledge) are addressed here; independent review still decides the final score.

Run the plugin build, focused `node test/repository-reference.ts`, existing
`node test/research-team.ts`, type checks and lint. Test exact/missing targets,
legacy and named schema shapes, raw digest mismatch, partial license failure,
multiple license scopes, over-limit input, truncation and zero network on
rejected selection. A separate read-only public run may confirm the fixed source
and license paths; unavailable network evidence must stay unavailable. Full
workspace/release gates and independent model judging remain with the main
Agent. Actual focused commands and results will be recorded below.

### Implementation verification (2026-12-03)

| Actual command/check | Result |
| --- | --- |
| `nx run @bybit-quant/dsh-plugin:build --skip-nx-cache` | Exit 0, three tasks succeeded |
| `node apps/dsh-plugin/test/repository-reference.ts` | Exit 0: actual built Host input/output schemas compiled with workspace Ajv, all 14 repositories/26 snapshots/104 exact paths, invalid-target zero-network checks and four legacy anchors |
| `node apps/dsh-plugin/test/research-team.ts` | Exit 0 after the new focused checks; nine restricted roles, scheduled review/restart, engine abstention and failure regressions preserved |
| Plugin source `tsc --noEmit` and dedicated test-project `tsc --noEmit` | Both exit 0. An earlier combined check observed another concurrent smoke fixture's TS7022; it was not accepted as a passing typecheck. The final separate test-project command passed after its owner corrected it |
| Focused `oxlint`, `oxfmt --check`, `git diff --check` | Each exit 0; changed/new implementation files remain below 500 lines (catalog 460) |
| Built packaged Skill provider | Six definitions readable; both updated bodies loaded completely, without model execution |
| Actual built Host read-only public source probe | Exit 0, ten fixed GitHub raw GETs, zero credential reads. Freqtrade main/its license, TradingAgents 1.0.1 thesis/root+font licenses/version file, Qlib v0.9.7 model/license and the legacy Python graph all matched their own expected raw digest |

The live named responses displayed 3,156 / 3,376 / 3,600 excerpt characters.
The explicit 1.0.1 request for the old Python graph returned
`reviewed_reference_unavailable` with zero requests. Fixture checks also cover
source-unavailable/license-matched, source-matched/license-mismatched, individual
font-license failure, omitted version excerpts and the total 6,000-character
budget with Unicode normalization and eight license files. Probe success records
artifact provenance, not legal interpretation, adapted-code behavior or trading
approval. The implementation author ran no model judges, real account, trading,
release, commit or push. Full workspace/release and independent ordinary-DSH
acceptance remain the main Agent's responsibility.

## Unpublished 1.7.4 candidate B correction

Candidate A's archive and receipts remain immutable. Ordinary source questions
exposed three gaps: README was not selectable; the compatibility ID returned
only its old source hash/note; and the model could ask for an unrelated repository
despite an explicit user target. B corrects those bounded data/read contracts,
not any trading or strategy-selection behavior.

The new frozen README manifest adds 28 independently fetched materials across
the same 26 snapshots. The catalog has 131 unique snapshot/file identities;
one existing README carries both metadata and README roles. Actual file names
are preserved. A nonmatching README alias returns the actual suggested path and
does not claim a match or fetch a substitute. Data is split into two static
groups, hidden by the same catalog facade, to keep every file below 500 lines.

Both direct input forms now use one selected source request plus independently
verified same-commit license/version files. Compatibility fields remain and
reuse that source proof; the direct ID path never fetches the core twice. The
scheduled/team four-anchor reader's function and payload stay unchanged.

A README is project self-description, not implementation evidence. Its primary
target remains README. When a distinct reviewed core-code file exists, B also
returns an `implementationEntry` proof (default core code, otherwise the first
reviewed program file), explicitly as additional limited evidence. README and
implementation excerpts each receive at most 2,000 characters, license excerpts
share the remaining 2,000 with a 600-per-file ceiling, and version bodies stay
omitted. Other selections retain the 3,000-character source ceiling. Total
artifact excerpts remain bounded by 6,000; every hash still covers complete
bounded raw bytes and each failure is independent.

The official 0.2.2-rc.5 and 0.2.3-alpha.3 contracts expose `ToolExecution.agent`,
public `Agent.session` and post-commit `session/event`. Their loop source opens
`turn/start` before recording `user/message`. B observes that public feed rather
than deprecated history readers: a WeakMap holds only current-turn canonical
repository identities. Only a direct user-source user message can update the
set; tools, Skills, runtime context and system data cannot. New turn, turn end,
Session disposal and plugin disposal clear it. Unexpected pre-turn messages are
not adopted as intent. No conversation text is persisted or logged.

The guard applies only to this direct read-only tool. With an observed explicit
GitHub repository or unique indexed project name, an unrelated named or legacy
request is rejected before network, with a small target-specific retry shape.
The suggested shape identifies only the repository, never a user-named file or
revision. Multiple repositories in one user request remain allowed. Absent or
ambiguous context, no user target, an oversized user message, missing official
event support, and agentless direct invocations degrade to ordinary explicit
allowlisted reads. Other tools and team/scheduled reads are not filtered. This
is a repository-intent fence, not a trade-authorization system or an inference of
strategy parameters.

Additional files: `repository-reference-target.ts`, split catalog data modules,
`test/repository-reference-target.ts`; a narrow optional event surface is added
to `PluginContext`. No new dependency, UI, credential read, history scan or
third-party execution is introduced. Actual B commands and two-runtime callback
proofs are recorded by the implementation handoff; independent model judging
remains separate.

### Candidate B implementation verification

The 13 behavior/Skill files were frozen before independent judging. Their
SHA-256 values were rechecked after the test-only fixture correction, with no
change. The final build had exited 0 across three Nx tasks; no shared `dist`
build was performed during the subsequent PostgreSQL reader window.

| Executed check | Actual result and scope |
| --- | --- |
| `node apps/dsh-plugin/test/repository-reference.ts` | Exit 0: actual registered Host schemas, 14 repositories / 26 snapshots / 131 unique paths; primary README plus separate implementation proof; enriched legacy, partial failures, bounds and user-target fence |
| `node apps/dsh-plugin/test/research-team.ts` | Exit 0 in 5.706 s. Original team/scheduled four-anchor regex remains; same-commit LICENSE is permitted only inside the explicit direct lookup callback, with zero-before / exactly-one-after assertions |
| `pnpm exec tsc --noEmit -p apps/dsh-plugin/tsconfig.tests.json` | Exit 0 after the fixture-only change; final source typecheck had also exited 0 |
| Focused `pnpm exec oxlint`, `pnpm exec oxfmt --check`, `git diff --check` | All exit 0. Lint retains three existing test warnings; source and changed fixture files are at most 500 lines |
| Actual 0.2.2-rc.5 and 0.2.3-alpha.3 SessionStore probes | Both exit 0, each with 15 genuine post-commit callbacks and same-Session identity. Synthetic Agent handles exercise the public contract; no LLM loop, user history or live user Profile is claimed |
| Built Host fixed public HTTP probe | Exit 0, 8 raw file reads matched complete expected digests, zero credential reads. Freqtrade README / implementation / license and the direct legacy TradingAgents 1.0.1 source / three independent licenses / version proof were checked |

The HTTP README response contained 4,600 excerpt characters and preserved
`README.md` as its primary file. The legacy response contained 3,376 excerpt
characters and fetched its source once. An unregistered README alias suggested
the actual path without fetching, and a wrong legacy repository under an
explicit current user target was rejected with zero requests. Both official
runtime probes additionally checked new turns, multiple targets, external
context rejection and Session/plugin disposal.

Initial failures remain evidence: the first typechecks rejected an optional
callback type and a test-local inferred type, both corrected before freeze;
the first old research fixture rejected the newly required direct Qlib LICENSE
request. The latter was corrected by an exact-path callback scope, without
expanding team or scheduled reads. Full workspace/release gates and ordinary
DSH model judgments are owned by separate agents. No model judgment, account,
trade, commit, push or release was performed by this implementation author.

## Repository locator and evidence presentation correction

The independent 1.7.4B boundary review confirmed two local gaps: reviewed
blob/raw file links lose their already known identity when used as input, and
the current-turn repository-only fence permits a different file or snapshot of
the same repository. These are interface/intent drift, not false raw hashes or
an obligation to make every free-form model statement correct. Old archives,
model results and independent review evidence remain immutable.

One `repository-source-locator.ts` module will parse canonical names, project
root URLs and reviewed GitHub blob/raw locators. It owns authority, encoding,
size and exact ref/path resolution. Only known fixed commits or recorded
revision aliases select a snapshot; unknown/ambiguous refs produce a recoverable
miss, never a guessed branch. Explicit tuple fields must agree with a file
locator, allowing two recorded names only when they identify the same commit.
No input URL is sent to the network. The existing fixed raw origin, allowlist,
read limits, auxiliary licenses and scheduled four-anchor reader stay intact.

The selector and `repository-reference-target.ts` use that parser. The existing
set-compatible current-turn interface carries parsed file constraints as
private metadata; no registrar/runtime changes are needed. A reliable actual
user file link binds repository, resolved commit and exact path, including
legacy-ID requests. Multiple links permit only their individual tuples. A root
URL or plain repository name does not infer a version or file. Fresh human
steering replaces prior intent; external contexts, absent context and disposal
retain their existing boundaries. An unresolved fixed link cannot silently
become a repository-only grant.

Selection errors retain the original failure, safely describe the recognized
repository/requested tuple or unresolved locator tail, and return bounded
reviewed versions/files and dated default metadata. A new
`repository-evidence-summary.ts` derives readable structured evidence state
from actual proofs: selected target, source/implementation/license outcomes,
full bounded raw-byte hash versus displayed normalized excerpt, truncation and
no legal/complete-workflow conclusion. Existing receipt fields stay compatible.
The output schema uses the two official DSH versions' supported subset.

File scope: new parser/summary modules; `repository-reference-selection.ts`,
`repository-reference-target.ts`, `repository-reference.ts`,
`repository-reference-contract.ts`; same-domain tests and the two existing
repository/research Skills. `host-tools-research-team.ts` is outside this edit.
Tests will exercise actual Host registration with synthetic user events and
mocked fixed-file reads, including known links, conflicts, encoded traversal,
same-repo substitutions, multiple links/steering, recovery diagnostics and
independent source/license failures. No model, account or exchange action is
part of implementation verification.

### Locator correction implementation checks

After the coordinator's second normal build (exit 0),
`node apps/dsh-plugin/test/repository-locator.ts` and
`node apps/dsh-plugin/test/repository-reference.ts` both exited 0. They cover
393 blob/GitHub-raw/raw-origin identities across all 131 reviewed files, recorded
ref aliases, conflicting tuple fields, encoded separators/traversal, bad
authorities, unknown refs, accurate no-read diagnostics and independent proof
summaries. Actual registered Host tests additionally cover null/array shared
refusals, exact current-user file targets, same-repository substitutions and
legacy IDs, multiple links, genuine steering, external-context rejection,
agentless compatibility and disposal. The existing research-team mandatory
entry invokes this entire focused group; no package script was changed.

Final source/test typechecks, focused lint/format and diff checks exited 0.
The first source typecheck rejected exact-optional-property construction and
the first lint check rejected control-character regex syntax. Those failures
were retained; explicit local narrowing and character-code checks corrected
them. The last character-filter lint correction is source-checked; rebuilding
and retesting its final bytes belongs to the coordinator's final joint build.
Both Skill changes are usage text only: the five formal evaluation fixture
definitions, original questions and model configuration were not changed.
The implementation author ran no model or account and did not replace any
independent score or historical evidence. Final official two-host/archive
acceptance remains with the coordinator and independent reviewer.

## Explicit Research-page evidence entry

Ordinary chat did not reliably preserve the requested source target, and the
official Tools UI has no manual tool-name/JSON Run form. The existing read-only
facade therefore is not itself a deterministic end-user entry. Add a small form
inside the existing Research card, beside the preserved task lookup. It accepts
the same repository/root/blob/raw input and optional reviewed revision/path,
without a new repository directory, arbitrary URL fetcher or model routing.

`host-repository-panel.ts` registers a bounded POST bridge route through the
existing authenticated DSH `connection` service. It shares the current Tool's
Testnet/AI-enabled fence, local source selector and fixed-origin facade. The
browser sends an explicit read header, same-origin credentials, no query and a
bounded JSON body. The route checks Origin, limits concurrent reads to one,
propagates cancellation/disposal and does not store input or receipts. HTTP
transport success may contain an explicitly failed selector receipt; it does
not imply a matched source. Existing task GET routes and projections stay intact.

New pure shared panel contract/client decoding and a separate React component
keep backend/source acquisition out of the browser. The form displays actual
selected identity, complete expected/observed digests, source/implementation,
each license/notice scope and each version proof, with independent outcomes,
bytes, check time and bounded normalized excerpts/truncation. All external
content is React text, never HTML or executable instructions. Narrow layouts
use stacked cards and wrapped hashes. Changing input or closing the card
invalidates and cancels the old request; an old result cannot label a new query.

File scope adds the Host/contract/client/locale modules, focused HTTP/UI tests,
minimal Research registration/component hooks, scoped styles and packaged EN/ZH
guides. Tests cover normal registered routes, environment/AI fences, body/origin
rejection, exact target/miss/partial proof outcomes, stale response cancellation,
inert text, bilingual rendering and preserved task lookup. Implementation does
not score chat results or self-sign independent installed-browser acceptance.
