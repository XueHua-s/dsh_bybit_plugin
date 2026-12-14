# BUILD REPORT: Hosted Keychain CI diagnostics

Date: 2026-12-03. Baseline: a47b110f4cae43f1e011724ec057bc5c7185332a.
Design: [approved scope and acceptance](../features/DESIGN_HOSTED_KEYCHAIN_CI_DIAGNOSTICS.md).
Status: CI candidate ready; real hosted Keychain gate pending. No commit or push by this executor.

## Mode and scope

Default sequential implementation was explicitly delegated by the coordinator, with independent coordinator review before submission. Only CI, one test fixture, the corresponding integration test, and these SDD records changed. The fixture encapsulates the temporary OS-store lifecycle; no product/SDK/native wheel/Bundle, permissions, credential protocol or model prompt changed.

## Change

The job now creates a 0700 `/private/tmp` test root, checks the actual product directory guard, snapshots runner preferences before chain creation, and verifies that only its new chain is selected. A separate random setup service proves default write, default search read and explicit-chain read, then is deleted before both concurrent product first-writers start. Product master creation is not pre-seeded or replaced. No `-A`, ACL override or retry-to-pass was added.

Cleanup executes after setup/test failure, restores and reads back both preference lists, deletes only the temporary chain/root, and fails on incomplete restoration. Normal HOME/PATH attributes remain in the integration test. Secrets travel through stdin or internal buffers; raw child/pytest stderr and arbitrary output are never printed.

The integration test retains real two-process first writes, encrypted-file assertions and Python consumer readback. First-write stderr is inspected internally and reduced to a finite category/rc. CI additionally requires exactly one successful event for each of initial_write/update_write/native_read at indices 0 and 1. A zero-exit skipped test cannot pass that coverage gate.

## Files

- `.github/workflows/ci.yml`: invokes the hosted-only fixture.
- `apps/dsh-plugin/test/fixtures/hosted-keychain.ts`: temporary setup/readback/probe, finite diagnostics, strict event coverage and cleanup.
- `python/apps/quant-engine/tests/test_credential_store_interop.py`: bounded diagnostics with unchanged concurrent encryption/readback checks, plus a no-raw-output regression.
- `sdd/features/DESIGN_HOSTED_KEYCHAIN_CI_DIAGNOSTICS.md` and this report: scope and audit record.

## Verification

| Actual command/method | Exit/result |
| --- | --- |
| `pnpm exec oxlint apps/dsh-plugin/test/fixtures/hosted-keychain.ts` | 0 |
| `pnpm exec tsc --noEmit -p apps/dsh-plugin/tsconfig.tests.json` | 0 |
| `pnpm exec oxfmt --check apps/dsh-plugin/test/fixtures/hosted-keychain.ts .github/workflows/ci.yml` | 0 |
| `uv run --project python --locked ruff check` and `ruff format --check` on the integration test | 0 |
| External-mount `uv run --project python --locked pytest -q -s --tb=no --basetemp <owned-private-base> python/apps/quant-engine/tests/test_credential_store_interop.py` | 0; 2 passed; both initial writes, both updates and both native reads rc0/category ok; owned root removed |
| Pure fixture parser/coverage checks | 0; three preference checks, six event-filter/coverage checks, including skipped/missing/duplicate/failure events and hidden arbitrary text |
| Workflow YAML/static boundaries, redacted gitleaks on changed files, `git diff --check` | 0 |
| Coordinator independent file-backend test and unhosted guard | Reported 2 passed; unhosted entry refused before Keychain access |

Local verification executed **no Keychain command**. External receipts are retained as `external-mount-result.json` and `static-and-secret-checks.json` in the coordinator's private CI evidence directory. No dependency or SBOM change was needed.

## Limits and remaining gate

The prior macOS 26 job reportedly reached the initial Node write and returned 1. Its stderr was discarded; this executor's read-only log retrieval was unavailable, and the supplied failing commit object was not present locally. The original cause is therefore unproved. The change makes setup and failures diagnosable; it does not claim to fix a proven product race or Keychain defect.

A fresh hosted macOS 26 job must still prove selected-chain setup, real concurrent product-master creation, all six business events, encryption/readback and verified cleanup. No local Keychain experiment, permissive access flag, master pre-seeding or repeated hosted attempts were used to substitute for that gate. Product findings from that future run must remain separate from CI setup failures.
