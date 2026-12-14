# Hosted Keychain CI diagnostics

Date: 2026-12-03. Baseline: a47b110f4cae43f1e011724ec057bc5c7185332a.
LLM Prompts: false. Mode: default, sequential, in the coordinator-provided isolated checkout.

## Problem and scope

The macOS 26 job reached the concurrent initial writer, which returned 1; its stderr was discarded. The failure cause is not established. Preserve real two-process first writes, fresh product-master creation and native cross-language reads. Change CI/test setup and bounded diagnostics only; no product, wheel, Bundle, local login Keychain, commit or push.

## Acceptance

- Real OS Keychain commands run only in a disposable GitHub-hosted macOS job, using the normal HOME/PATH attributes.
- Create a unique 0700 directory under `/private/tmp`, with the pytest base and temporary chain inside it. Never loosen product directory/ACL checks.
- Snapshot runner search/default preferences before creation; select only the new temporary chain and verify the selection by readback.
- Verify default-write/search-read and explicit-chain-read using a distinct synthetic setup service, then delete that probe. Do not query, seed or replace the product master.
- Keep both normal Node first writers concurrent, encrypted record assertions and Python consumer readback. No retry loop or permissive `-A`/ACL change.
- Output only finite stage/rc/classification fields; keep raw stderr, credential values, passwords and paths out of logs.
- Always restore preferences, remove the temporary chain/private directory, and fail if restoration cannot be verified.
- Local verification uses the external-mount backend and static/pure checks only. Actual hosted Keychain acceptance remains pending a fresh CI job.

## File manifest and design

| File | Purpose |
| --- | --- |
| `.github/workflows/ci.yml` | Invoke the isolated hosted fixture instead of an unchecked shell sequence. |
| `apps/dsh-plugin/test/fixtures/hosted-keychain.ts` | Own one temporary-chain lifecycle, readback/probe, finite output and cleanup; this hides the OS command boundary from YAML. |
| `python/apps/quant-engine/tests/test_credential_store_interop.py` | Retain child output internally and report only finite failure categories while preserving the business assertions. |
| `sdd/reports/BUILD_REPORT_HOSTED_KEYCHAIN_CI_DIAGNOSTICS.md` | Record commands, results and outstanding hosted acceptance. |

## Verify gate

Local: changed-file TS lint/typecheck/format, Python Ruff, external-mount interop pytest with an explicit private basetemp, workflow static validation, and diff/secret review. Hosted: one fresh macOS 26 job must pass setup probe, actual concurrent Node first writes, encrypted files, native readback and verified cleanup. Local checks do not substitute for the hosted gate.

## Sources

- [Apple security CLI manual](https://github.com/apple-oss-distributions/Security/blob/main/SecurityTool/macOS/security.1): separate search/default preferences, settings and interactive stdin commands.
- [Apple SecurityTool command definitions](https://github.com/apple-oss-distributions/Security/blob/main/SecurityTool/macOS/security.c): create-keychain search-list behavior.
- [GitHub runner variables](https://docs.github.com/en/actions/reference/workflows-and-actions/variables): runner.temp is a lifecycle-managed temporary directory, not an owner-only-path guarantee.

These support setup and observability decisions; none establishes the original failure's cause.
