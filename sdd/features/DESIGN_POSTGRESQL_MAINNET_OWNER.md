# PostgreSQL storage for the Mainnet owner

## Requirement and drift

The project storage requirement (§19) includes PostgreSQL operational storage. The Mainnet owner currently opens only a SQLite file. The Alembic schema already retains protected Mainnet identities, grants, revocations, native actions and position exit evidence on both backends.

## Design decision

Reuse `open_bybit_database` with a distinct Mainnet lock. Keep the existing local UID lock across backend choices. The PostgreSQL lease uses one dedicated session and covers all service aliases to the database. Account binding and generations use the leased connection. Cleanup protects the generation owned by that process. On lease loss, stop the loopback server, retire the native runtime and protect the account. The successor starts protected and reconciles existing receipts.

Verify lease ownership before accepting Mainnet control actions and before the final native entry, exit or cancellation call. Hold the lease mutex before any final dispatch transaction takes its account row lock. This keeps the lock order consistent with private-stream generation changes. Pass through the current grant, evidence and risk procedures. The launch policy, activation approval, independent position exit approval and emergency authorization retain their separate scopes. SQLite uses its existing locks and same control contract. No migration is required.

## Acceptance and file manifest

- Extend `bybit_database`, `PostgresOwner`, `bybit_session` and the Mainnet owner/control/execution modules to support the PostgreSQL launch selector and keep the existing local CLI usable.
- Use the native JSON projection for the database dialect in `risk_observation.py` while retaining the existing bounded risk queries.
- Exercise the owner, independent scoped controls, native entry, exit, cancellation and receipt recovery on migrated PostgreSQL using signed REST fixtures and isolated native execution. Test database ownership loss and successful replacement using a service alias. Add the PostgreSQL cases to CI.
- Update the Mainnet runbook, bilingual READMEs and audit evidence. Record the real gate commands, exit codes and outstanding venue or release checks in `sdd/reports/BUILD_REPORT_POSTGRESQL_MAINNET_OWNER.md`.
