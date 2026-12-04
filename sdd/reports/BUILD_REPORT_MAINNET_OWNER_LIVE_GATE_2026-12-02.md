# Mainnet owner launch and exchange acceptance

## Scope

The workspace launcher now runs the protected native Mainnet owner or its
signed preflight using the same private FIFO mechanism as Demo and Testnet.
The operator selects the account UID and instruments. The owner independently
verifies the signed scope before connecting a native execution session.

## Verification

| Command | Exit | Result |
| --- | ---: | --- |
| Node child-process descriptor probe | 0 | The original workspace launcher delivered a Unix socket on fd 3. The native process requires a FIFO. |
| `pnpm mainnet:owner --help` and `pnpm mainnet:owner preflight --help` | 0 | Workspace commands expose signed preflight and protected start with the existing Mainnet flags. |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_launcher.py` | 0 | Three cases verify both launcher modes, separate FIFO descriptors, credential isolation and rejection of a Testnet source. |
| Mainnet signed `GET /v5/user/query-api`, 2026-12-02 11:51:09 UTC | 0 | Bybit returned business code `0` for the locally bound unified subaccount. The credential includes transfer permission and the project's Mainnet policy rejects the scope. [Bybit key information](https://bybit-exchange.github.io/docs/v5/user/apikey-info) |
| Workspace launcher `preflight` using the same Mainnet credential, 2026-12-02 12:05:57 UTC | 1 | The normal launcher reached signed preflight and returned `denied` with `permissions_unknown_or_excessive` and `order_submission_allowed: false`. The signed UID was used for this read-only diagnostic. Independent operator binding is still required for a live launch. The credential file matched its original bytes. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 installed 1.4.10, applied a synthetic upgrade, rejected an invalid Bundle, restored the previous version and uninstalled in a disposable Profile. State and managed OAuth preservation checks passed. [Official Plugin Manager](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/boot/plugin-manager/README.md) |
| `DSH_BIN=<isolated official alpha CLI> pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.3-alpha.3 passed the same checks under Node 24.22.3, including Host APIs, Skills, Bundle selection and state preservation. Verified the Node distribution SHA-256 before using it. [Official alpha release](https://github.com/deepseek-ai/deepseek-harness/releases/tag/dsh-v0.2.3-alpha.3) |
| `pnpm run sbom`, `pnpm exec nx run quant-data:sbom --skip-nx-cache` and `uv lock --project python --check --offline` | 0 | Verified the 1.4.10 npm workspace SBOM with 234 components and the Python SBOM with 252. |
| `pnpm audit --audit-level low --json` and `pnpm exec nx graph --file=<private output>` | 0 | npm returned zero advisories at all severities. The workspace graph contained nine workspace projects and nine internal dependency edges. |
| Redacted branch-history scan and credential-value checks | 0 | Gitleaks scanned 43 commits. A comparison against known credential values and legacy fingerprints found zero matches across 1,475 Git-visible files, 3,025 reachable objects and 285 archive members. |
| CI PostgreSQL selectors in a disposable PostgreSQL 17 instance | 1 / 0 | The first run stopped in fixture setup because macOS lacked libpq. The rerun used the matching `psycopg-binary` 3.3.8 in the isolated test environment. All 53 tests passed, including Alembic migration, native ownership, protected recovery and strategy rollback. |
| VectorBT and Qlib workspace extras with their CI selectors | 0 / 1 / 0 | VectorBT passed one selected case. Qlib required a local OpenMP library. Passing its directory through `DYLD_FALLBACK_LIBRARY_PATH` in the isolated environment gave three passing cases, including the CLI subprocess. |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 / 0 | The first run exposed a permission test fixture whose directory mode depended on the runner's umask. Setting the intended mode explicitly fixed it. The rerun passed all workspace gates. Python reported 1,075 passed and 57 default skips. Dependency audits reported zero known findings. |

## Real-account gate

Provide a Mainnet subaccount credential scoped to account reads and derivatives
trading and bind the operator-selected UID. The approved launch policy sets
the instrument roster and notional ceiling. DSH presents the one-time entry
approval after signed scope and reconciliation checks pass. Venue fill,
reduce-only close and post-fill recovery remain pending. A rejected or
uncertain submission requires a signed lookup by request ID before a retry.
[Mainnet owner runbook](../../docs/runbooks/mainnet-reconciliation-owner.md)

The draft PR's current CI failure came from one high and one moderate
`minimatch` advisory. The workspace override and refreshed lockfile passed
the audit locally. Commit and push follow the signed trade acceptance.
[Draft PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)
