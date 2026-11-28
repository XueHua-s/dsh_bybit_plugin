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

No repository path, branch, URL or executable instruction comes from the
calling conversation. The Host hashes returned bytes and exposes the reviewed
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
