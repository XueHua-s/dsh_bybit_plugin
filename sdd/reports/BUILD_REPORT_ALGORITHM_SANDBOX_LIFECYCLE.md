# Algorithm sandbox lifecycle verification

Date: 2026-11-25

[Design and drift record](../features/DESIGN_ALGORITHM_SANDBOX_LIFECYCLE.md) · [Operator runbook](../../docs/runbooks/strategy-research-approval.md#run-a-generated-javascript-candidate-in-isolation)

The packaged launcher reads candidate bytes from a regular UTF-8 file and sends them to Docker over stdin after container creation. Creation and execution share a deadline, followed by a two-second cleanup attempt. An unconfirmed cleanup makes the run fail. The receipt records the source digest, runtime image, timeout state and cleanup state. Successful candidate output is tagged `untrusted_research_output`.

## Verification

| Command | Exit | Result |
|---|---:|---|
| `node apps/dsh-plugin/test/sandbox-lifecycle.ts` | 0 | Controlled command checks covered normal execution, creation and execution timeouts, interrupted input, cleanup timeout and the launcher receipt contract. The regression test also checks that a missing container does not confirm cleanup if creation timed out. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Build, lint, source types, Bundle and SDK checks, workspace tests and 12 Git-hook fixtures passed. An earlier run found the launcher's `readSync` call needed an explicit position. The corrected call passed. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | Full local gate completed. Python reported 813 passed, 32 opt-in skips and 331 upstream deprecation warnings in 474.19 seconds. This run started before the final cleanup-uncertainty change. The subsequent `verify`, test typecheck, Docker and Bundle runs covered that TypeScript change. |
| `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | Test sources passed strict TypeScript checking. |
| `colima start bq-sandbox-check --runtime docker --vm-type vz --activate=false --mount none --cpus 2 --memory 2 --disk 12 --root-disk 12` | 0 | Temporary ARM64 Docker 29.2.1 daemon with no host directory mounts. |
| `docker --context colima-bq-sandbox-check image load --platform linux/arm64 -i /tmp/bq-pinned-sandbox-oci.with-attestation.tar` | 0 | Imported the exact digest-pinned OCI index and verified ARM64 image. The guest registry pull had disconnected during TLS transfers. The initial OCI import lacked a referenced attestation. The successful archive included the attestation and each blob was checked against its digest. |
| `node apps/dsh-plugin/test/sandbox.ts` with the isolated daemon selected by a temporary `docker` wrapper on `PATH` | 0 | The candidate could not read a host sentinel, access the external network or write to the root filesystem. The execution deadline and abnormal candidate exit both returned failures and removed the actual containers. |
| `pnpm --dir apps/dsh-plugin pack` and `node scripts/run-research-sandbox.ts "$CANDIDATE_JS"` from the extracted package | 0 | The four synthetic closes produced `mean_close: 103`. The receipt digest matched the input file, `timed_out` was false and `cleanup_confirmed` was true. Docker reported zero remaining candidate containers. |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` with `DSH_BIN` set separately for `0.2.2-rc.5` and `0.2.3-alpha.2` | 0 on both | Official install, upgrade, downgrade and uninstall in disposable Profiles. Host Plugin Manager rejected the invalid Bundle with `not-bundle` and restored the last valid version. State fixture hashes were preserved, the Skill loader resolved bundled skills, and the fixture recorded zero exchange requests. |
| `pnpm run sbom` and `python python/packages/quant-data/scripts/sbom.py` in the isolated Python environment | 0 | CycloneDX manifests contain 234 npm components and 99 Python components. |
| `pnpm run security:deps` | 0 | npm and Python audits reported zero known vulnerabilities. `pip-audit --skip-editable` excluded six editable workspace distributions. |
| `pnpm run security:secrets`, a redacted Gitleaks scan of the extracted Bundle, and `git diff --check` | 0 | No leaks found, including in the extracted Bundle. No tracked whitespace errors. |
| `colima stop bq-sandbox-check` | 0 | Stopped the temporary daemon. The default Colima profile remained stopped and selected. |

Packed `@bybit-quant/dsh-plugin@1.4.5` SHA-256: `a16e9e4a6e296ec201bb27239cf8e6ef78ce7fa46780df1164ab05683633a2d1`.

## Open acceptance

The launcher is operator-invoked. Model-quality evaluation, autonomous research acceptance and validation in the intended DSH Profile remain open. The [PostgreSQL runtime report](BUILD_REPORT_POSTGRESQL_RESEARCH_RUNTIME.md) records a separate run of all 32 opt-in PostgreSQL cases. Python runtime code was unchanged in this slice.

The release preflight found an open draft PR to `main` on the public remote. The public branch matches local `HEAD` and the available hosted checks cover the earlier commit. The untracked root `agent.ts` and `index.ts` flagged in the architecture audit are outside the Bundle and workspace changes. There was no staging, commit, push, merge, or deployment in this verification slice.
