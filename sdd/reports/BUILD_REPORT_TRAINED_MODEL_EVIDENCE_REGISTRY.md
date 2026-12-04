# Trained-model evidence registry

2026-11-23. Progress on AT-024, AT-029 and AT-030.
[Design](../features/DESIGN_TRAINED_MODEL_EVIDENCE_REGISTRY.md) ·
[Runbook](../../docs/runbooks/strategy-research-approval.md#retain-a-trained-model-version)

The migration adds immutable trained-model versions and report evidence.
Imports check the exact dataset, spec and report bytes against the local
isolation receipt and independently reproduce the supported offline study.
SQLite commits a version with its first report. Identical retries return
the same digests, including concurrent requests. CPCV attachment checks
the data, costs, code, forecast horizon and fitted penalty. Export retains
the original report text and its checksum. Testnet approval remains an
independent operator action.

## BTCUSDT archive

The retained ridge version is
`7907770958d28821f71807af4809dd6f5bd39e910917513568d1052c44959c78`.
The original BTCUSDT purged training report was reproduced. Repeated
registration produced the same version and report reference. The earlier
CPCV report at penalty 1 was rejected. A CPCV run at the retained penalty
of 10 reproduced 15 fits and five paths in the isolated Linux runtime.
Its host and container files both hash to
`fbb099367c25de6083acd90de9716e7eb81be3995136218a1e009147e5235603`.

A disposable SQLite copy upgraded from `0011_paper_trial_evidence` to
`0012_model_evidence`. The original revision and prior research rows were
verified on a restored pre-migration copy. A later snapshot restored the
exact version and both report exports. The copy held zero Testnet strategy
approvals after registration. The actively recording SOLUSDT trial used
its existing, separate database throughout. Local receipts and test
databases are under `python/apps/quant-engine/dist/research/model-registry-btcusdt-20261123`.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv build --project python --all-packages --wheel` and `docker run --network=none --read-only` with the pinned runtime and input-only mounts | 0 | Packaged CPCV output matched the host byte for byte |
| SQLite backup, `upgrade_sqlite`, `model-record`, `model-attach-cpcv`, `model-version`, `model-evidence` and offline restore via `uv run --project python --locked python -` | 0 | Reopened both backup states, reproduced two evidence artifacts and rejected the penalty mismatch |
| Targeted `uv run --project python --locked pytest` for model artifacts and migrations | 0 | 13 tests passed, including concurrent retry, immutable SQL records, tampering checks and recovery |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff, formatting and Pyright passed after correcting initial lint and typing findings |
| `pnpm python:test` | 0 | 710 passed with 271 warnings from upstream test-client and native replay code |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TypeScript, Bundle, tooling and contract checks passed |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | DSH 0.2.2-rc.5 temporary Profile install, upgrade, downgrade and removal preserved fixture state. Generated-code isolation passed. |
| `pnpm run security:deps`, `pnpm run sbom` and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. Scanners reported no known dependency vulnerabilities. The Python scanner skipped six editable workspace packages. |
| Redacted `gitleaks git`, scoped working files through `gitleaks stdin`, registry archive through `gitleaks dir` and `git diff --check` | 0 | No reported credential matches or tracked whitespace errors |

An initial recovery script exited 1 while comparing the requested migration
target `head` with the resolved revision string. The resumed check queried
`alembic_version` and verified the backup from the first upgrade. It reused
that backup for the pre-migration restore.

## Open acceptance

The retained model underperformed both chronological holdout baselines.
Periodic degradation review, model-driven prospective paper validation,
and operator approval remain open. The running SOLUSDT settlement trial
uses a separate strategy and supplies independent paper accounting evidence.
