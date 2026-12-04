# Validate a frozen strategy candidate on a later archive

The Quant Research Lab requirement in §10 and DEFINE AT-024 includes independent candidate validation. The current Lab retains a versioned configuration and a factor receipt, then stops at `awaiting_independent_validation`. The replay tool measures installed defaults and has no link to the candidate. A stored candidate also represents numeric configuration values as floats, including integer lookbacks.

The new research-only operation takes the candidate report digest and a configured dataset version. The Python Lab verifies both identities, requires the same instrument and a later archive whose warmup starts after the discovery archive closes, and rechecks the installed strategy version, implementation and configuration. It normalizes integer fields using the installed schema so existing manifests stay usable. Both arms run the same Nautilus replay on the later dataset with one cost model and the same historical, out-of-sample, walk-forward and continuous windows. The validator retains the full metrics and trace hashes and projects a compact comparison for the DSH tool. Candidate and approval records keep their original identities, and the comparison confers no trading authority.

The DSH Host registers `quant_evaluate_strategy_candidate` through the generated, strictly validated API client. Only a digest and an archive identity cross this boundary. Python owns archive paths, storage, cost rules and native concurrency. Sharing the existing replay partitions keeps the validation methodology in one place.

Alembic adds one allowed kind to the append-only research artifact table. Existing artifacts keep their digests and retention rules. The migration refuses a downgrade while the new reports exist. New validation requires the new schema; existing Lab commands remain usable on their previous research schema.

## File manifest and acceptance

- The Python Lab adds the comparison engine, request/summary contracts and route. The quant-data workspace widens the artifact constraint with a migration and verifies SQLite and PostgreSQL behavior.
- The generated API client, DSH tool registry, Lab process probe and relevant Skill expose the new path. Bilingual documentation describes the later archive and its evidence.
- A built Host probe generates a candidate, rejects overlapping data, validates a later archive, and reads the identical result by digest. The test verifies two independently measured native traces and retained source configuration. Existing rows and append-only guards survive migration and backup restore. Run the repository verification gate, the PostgreSQL research artifact case, and a disposable official Bundle smoke.
