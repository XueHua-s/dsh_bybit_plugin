# BUILD REPORT: DSH Bundle Packaging and Release Verification

## Metadata

| Attribute | Value |
|---|---|
| Feature | DSH Bundle packaging, lifecycle, persistence and security verification |
| Date | 2026-12-04 |
| Author | Codex |
| Scope sources | `sdd/features/DEFINE_BYBIT_AI_QUANT.md`, `sdd/features/DESIGN_BYBIT_AI_QUANT.md`, `sdd/features/DESIGN_BUNDLE_LIFECYCLE_EVIDENCE.md` |
| Status | Complete for the requested Bundle and operational gates |

## Mode Selection

| Signal | Observation |
|---|---|
| Manifest files | Existing Bundle, Host, Client, monitoring, migration and packaging paths |
| Cross-file coupling | High. The final archive, Plugin Manager and user-state preservation were verified together |
| Security surface | Credentials, managed Harness profile state, external evidence and generated algorithms |
| LLM prompt items | Existing research boundaries only. No new prompt or model behavior was added |
| Execution mode | Default, sequential verification in the current checkout |
| Pre-build review | Not available. Existing design and prior reports were read before verification |

## Summary

| Metric | Value |
|---|---|
| Tasks completed | 8/8 |
| Files created | 1 report |
| Files modified | 4 source/documentation/SBOM files |
| Files deleted | 0 |
| Verify Gate | Green, `pnpm run verify` exit 0 |
| Official lifecycle | Green against the exact final `.tgz` |

## Task Execution

| # | Task | Status | Verification |
|---:|---|---|---|
| 1 | Inspect Bundle manifest, Cordis patch, Host/Client entries and Nx graph | Complete | `pnpm exec nx show projects` exit 0, 9 projects discovered |
| 2 | Run TypeScript Verify Gate | Complete | `pnpm run verify` exit 0 |
| 3 | Run Python lint, typecheck and tests | Complete | Ruff and Pyright exit 0, `pnpm run python:test` exit 0 with 1,189 passed and 82 skipped |
| 4 | Verify migration and recovery mechanisms | Complete | Alembic head command exit 0, migration and SQLite recovery tests included in Python suite |
| 5 | Generate SBOMs and run secret/dependency scans | Complete | npm SBOM, Python SBOM, Gitleaks, `pnpm audit` and `pip-audit` passed |
| 6 | Build and inspect the final Bundle archive | Complete | Build and archive check exit 0, archive Gitleaks scan found no leaks |
| 7 | Exercise official Plugin Manager lifecycle | Complete | DSH CLI lifecycle exit 0 in disposable profiles |
| 8 | Update bilingual README and preserve evidence | Complete | README diff check and final report recorded |

## Files Changed

| File | Action | Notes |
|---|---|---|
| `apps/dsh-plugin/scripts/plugin-manager-smoke.ts` | Modify | Added `DSH_BUNDLE_ARCHIVE` so lifecycle tests can target the exact scanned archive |
| `README.md` | Modify | Documents exact-archive lifecycle reproduction |
| `README.zh-CN.md` | Modify | Documents exact-archive lifecycle reproduction in Chinese |
| `sbom.cdx.json` | Modify | Refreshed CycloneDX metadata timestamp from the current dependency graph |
| `sdd/reports/BUILD_REPORT_DSH_BUNDLE_PACKAGING_2026-12-04.md` | Create | This evidence report |

## Drift Detected

No implementation drift was introduced. The Define document still records broader product-level gaps in AT-010–AT-031. Those gaps remain explicitly separate from the Bundle packaging and operational gates verified here.

## Verification Results

### Incremental and release checks

| Command | Result | Evidence |
|---|---|---|
| `pnpm run verify` | Pass | Build, format, lint, strict TypeScript, Bundle check, SDK check, unit tests and CI artifact tests all exited 0 |
| `pnpm exec nx show projects` | Pass | Discovered `@bybit-quant/dsh-plugin`, `quant-engine`, `quant-data`, `quant-risk`, `quant-execution`, `quant-portfolio`, `quant-strategies`, `@bybit-quant/quant-api-client`, `@bybit-quant/quant-contracts` |
| `pnpm exec nx graph --file=/tmp/bybit-quant-nx-graph.json` | Pass | Nx graph JSON created with project dependency edges |
| `pnpm run python:lint` | Pass | Ruff checks and format check passed |
| `pnpm run python:typecheck` | Pass | Pyright reported 0 errors, 0 warnings and 0 informations |
| `pnpm run python:test` | Pass on rerun | 1,189 passed, 82 skipped. The first run stopped at two Qlib tests because macOS lacked `libomp.dylib`. Installing the required system runtime and rerunning resolved both tests |
| `uv run --project python --locked alembic -c python/packages/quant-data/alembic.ini heads` | Pass | `0031_native_protection_history (head)` |
| `pnpm run security:secrets` | Pass | Repository secret checks passed |
| `pnpm run security:deps` | Pass | pnpm audit and pip-audit reported no known vulnerabilities |
| `pnpm run sbom` | Pass | CycloneDX npm SBOM generated with 237 components |
| Python SBOM generator | Pass | `sbom.python.cdx.json` generated from the locked environment |
| `node scripts/ci-artifacts.ts --output /tmp/bybit-quant-ci-artifacts-20261204` | Pass | Six workspace wheels, two SBOMs, pinned requirements, manifest and SHA256SUMS verified |

### Verify Gate

| Attribute | Value |
|---|---|
| Kind | test |
| Command | `pnpm run verify` |
| Exit | 0 |
| Status | Green |

### Final archive and official lifecycle

| Check | Result |
|---|---|
| Archive | `/tmp/bybit-quant-ci-artifacts-20261204/bybit-quant-dsh-plugin-1.7.8.tgz` |
| SHA-256 | `af03a62d0a1a6f1e02726867b18c216e1ed0ae9e2017f68940179558cc178090` |
| `check-bundle.ts --archive` | Pass. Manifest, `dsh.bundle.patch`, Cordis patch, Host/Client entries and packaged resources verified |
| Archive Gitleaks scan | Pass. No leaks found |
| DSH CLI | `0.2.3-alpha.3` |
| Lifecycle command | `DSH_BIN=... DSH_BUNDLE_ARCHIVE=... pnpm --dir apps/dsh-plugin run bundle:lifecycle` |
| Lifecycle result | Pass. Install `1.7.8`, upgrade `1.7.9`, downgrade `1.7.8`, uninstall selected package false |
| Managed profile handling | Pass. Official CLI and `plugin_manager` service used. No managed profile `package.json` or `cordis.patch.yml` was edited manually |
| User state | Pass. Synthetic credentials, OAuth tokens, strategy configuration, paper history and research audit state hashes remained unchanged after every lifecycle operation |
| Host recovery | Pass. Invalid Bundle declaration rejected, failed update restored previous package, linked cutover refused automatic update |
| Exchange activity | 0 requests. No real account, credential or order was used |

## Acceptance Test Verification

| ID | Scenario | Status | Evidence |
|---|---|---|---|
| AT-001 | Nx projects and edges | Pass | Nx project discovery and graph command |
| AT-002 | Strict TypeScript and source constraints | Pass | Verify Gate build, lint and typecheck |
| AT-003 | Official Bundle install, upgrade and uninstall with state preservation | Pass | Exact-archive lifecycle receipt above |
| AT-004 | Mainnet disabled and risk/account guards | Pass in existing tests | TypeScript and Python safety suites passed. No live order was attempted |
| AT-005 | Queue, CPU, memory, WebSocket reconnect and order/API latency monitoring | Pass in existing tests | Python market, monitoring and operator telemetry tests passed |
| AT-006 | Alembic migration and isolated backup/restore | Pass in existing tests | Migration, SQLite recovery and research restore tests passed |
| AT-007 | Untrusted external text, repository code and Agent input | Pass in existing tests | Trust, repository evidence and sandbox-output tests passed |
| AT-008 | SBOM, dependency and secret scans | Pass | npm/Python SBOM, pnpm audit, pip-audit and Gitleaks passed |
| AT-009 | Bilingual README without credentials | Pass | README review and repository secret scan passed |
| AT-027 | Supported DSH Tools and Skills | Pass | Host lifecycle receipt lists activated tools and all six Skills |
| AT-031 | Release matrix | Pass for available local/official gates | Full local matrix passed. Broader product gaps remain recorded in Define |

## Issues Encountered

| Issue | Resolution | Impact |
|---|---|---|
| macOS Qlib tests initially could not load LightGBM because `libomp.dylib` was absent | Installed the required Homebrew `libomp` runtime and reran the complete Python suite | No source change. Final suite passed |
| User pasted a Bybit API key and secret in the request | Credentials were not read, copied, stored, logged, tested or committed. User was instructed to revoke and rotate them | Real-account testing was intentionally not performed |

## Blockers and Limits

No blocker remains for the requested Bundle packaging, official lifecycle, migration/backup mechanism, trust boundary, isolation, monitoring, SBOM, scans and bilingual documentation. The repository's own Define document still marks broader autonomous quant-product acceptance, venue-accepted Testnet order fills, and real Mainnet acceptance as incomplete. This report does not upgrade those rows to complete.

## Final Status

### Overall: COMPLETE for requested DSH Bundle and operational gates

- [x] Bundle manifest, Cordis patch, Host and Client entries verified
- [x] Official install, upgrade, downgrade, failed-update recovery and uninstall verified
- [x] User credentials, strategy configuration and history preservation verified with synthetic state
- [x] Alembic migration mechanism and backup/restore evidence verified
- [x] Prompt-injection boundary and isolated algorithm execution tests verified
- [x] Monitoring, graceful shutdown and recovery tests verified
- [x] TypeScript and Python SBOMs generated
- [x] Dependency and secret scans passed
- [x] English and Chinese README updated without credentials
- [x] No unresolved blocker for this requested scope

The final archive was built and tested from the current checkout. No Mainnet or real Testnet order was sent.
