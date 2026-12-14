# PostgreSQL research runtime storage

## Requirement and drift

Section 19 assigns durable strategy, model, decision and audit records to PostgreSQL, with SQLite available for development. The model registry already supports PostgreSQL. Scheduled reviews, prospective strategy and model trials, and research Lab output still select SQLite at runtime despite having PostgreSQL-compatible schemas.

## Decisions

Scheduled reviews take the existing file lock on SQLite or a policy-scoped PostgreSQL advisory lock. The worker checks ownership before collecting a window and uses the owned physical connection for the atomic review and input publication. Status and export remain independent reads. Restart uses the last committed window.

Prospective trials use the existing paper database and its exclusive owner from journal start through terminal publication. The journal commits evidence on the leased connection. Native orders remain in the existing sandbox and use the paper admission and native ownership checks. An interrupted trial can append protection but cannot resume the same identity or publish completion after losing ownership. The journal and native ledger use the same target.

The Lab can write artifacts to a separately configured PostgreSQL database. Retain its existing separation from market and model stores. Resolve PostgreSQL service aliases at the database using a transient advisory probe. Keep the existing SQLite same-file check. Artifacts preserve their existing content hashes and append-only rules. No new schema revision is needed.

## Acceptance and files

- Extend the research CLI, schedule runner, paper database/admission and journal, and both prospective trial runners. Cover a scheduled worker losing its connection before commit, competing service aliases, successful restart and exact input export. Verify native strategy and model trials, including funding and original receipt reads.
- Extend `research_artifacts.py` and the market launcher. Verify persistent research Lab receipts, inputs/outputs, replay, immutability and alias separation against PostgreSQL alongside SQLite coverage.
- Update the bilingual READMEs, research runbook, PostgreSQL CI test selection, and the build report. All execution acceptance uses isolated PostgreSQL, public data fixtures and the Nautilus sandbox.
