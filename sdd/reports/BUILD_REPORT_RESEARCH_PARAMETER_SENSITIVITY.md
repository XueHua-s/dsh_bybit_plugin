# Parameter sensitivity and chronological research evidence

2026-11-23. Progress on AT-024, AT-026 and AT-030.
[Design](../features/DESIGN_RESEARCH_PARAMETER_SENSITIVITY.md)

The new `quant-engine-research sensitivity` command compares a bounded
parameter grid on the existing Nautilus replay. Each expanding calibration
window selects a configuration before its forward test block. The final
holdout runs the selected configuration and installed default baseline.
The report retains candidate identities, calibration and validation
results, input and cost digests, and the embargo length. The report is
research evidence that cannot be imported as a deployment evaluation.

## Public-input replay

The study used the archived Bybit Testnet BTCUSDT candles and funding
with the existing instrument and cost model. The nine SMA configurations
combined fast periods of 6, 10 or 16 hours and slow periods of 24, 30 or
48 hours. The signal delay was one hour. The two-hour embargo kept the
calibration terminal mark before the first validation signal cutoff.

| Window | Scored hours | Prior calibration selection | Selected net return | Default net return |
| --- | ---: | --- | ---: | ---: |
| Development 1 | 64 | 10 / 30 | -0.024% | -0.024% |
| Development 2 | 62 | 16 / 48 | +1.651% | -0.753% |
| Final holdout | 64 | 16 / 48 | +0.305% | +0.508% |

The 16 / 48 variant fell behind the default on the final holdout. Only
the selected and default configurations ran on that block. A separate
fixture changed every holdout candle and confirmed that development and
calibration results remained identical. The default replay also reproduced
its previously archived bytes.

The artifact digest is
`f783cb285be8ce9b6d5ed88bfd9abf81b79695c4dc995025177ca428c71b1b62`.
The macOS and network-disabled Linux reports matched byte for byte.
The local archive at
`python/apps/quant-engine/dist/research/parameter-sensitivity-btcusdt-20261123`
contains the grid, both reports, and the receipt binding the isolated
runtime, wheel files and inputs to the output.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short` with the sensitivity, historical replay and metrics test files | 0 | 16 focused checks passed, including holdout isolation, bounds, chronology and CLI identity |
| `uv run --project python --locked quant-engine-research sensitivity-schema` | 0 | The CLI emitted the grid JSON schema |
| `quant-engine-research sensitivity --input <archive> --strategy-id sma_cross --grid <grid>` twice through `uv run --project python --locked python -` | 0 | Deterministic report and preserved default replay |
| `uv build --project python --all-packages --wheel` and `docker run --network=none --read-only` with the pinned runtime, resource bounds and read-only inputs | 0 | The packaged study and host output matched byte for byte |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff, formatting and Pyright passed |
| `pnpm python:test` | 0 | 700 tests passed. The suite emitted 227 upstream deprecation warnings, including 192 from the repeated sensitivity replays. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TS, Bundle, tooling and contract checks passed |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Official Plugin Manager lifecycle passed in temporary profiles. The generated-code runtime passed its isolation checks. |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. Scanners reported no known vulnerabilities and the Python scan excluded six editable workspace packages. |
| Redacted `gitleaks git`, scoped working files through `gitleaks stdin`, the local archive through `gitleaks dir`, and `git diff --check` | 0 | No reported credential matches or tracked whitespace errors |

## Open acceptance in the original study

The grid uses deterministic installed signals and chronological
calibration. Supervised purging, combinatorial cross-validation, model
training, and promotion of a non-default parameter artifact through the
paper, approval and deployment gates remain open. No candidate was
approved for trading.

The separate SOLUSDT public-market paper trial was still recording its
scheduled samples. Its 08:00 UTC funding settlement remains pending.

## VectorBT calibration screening on 2026-11-29

The optional screen uses the audited VectorBT 1.2.2 release and the existing
delayed target series. It ranks the nine BTCUSDT parameter variants in one
batch per embargoed calibration window. Each native calibration used three
variants, including the installed default. The two development validations
used three variants each. The final native holdout evaluated the selected
variant and default. The public 386-bar archive SHA-256 is
`1314958a1927862defdf5d5af2127b0914d4ddae12f6111d150b86a5e995370a`.
The final host report SHA-256 field is
`fb99976fde630d88807931a7c403fc2ec2452a14c07bd870781253657342fd63`.
[Screening design](../features/DESIGN_RESEARCH_PARAMETER_SENSITIVITY.md#vectorbt-calibration-screen)

A warm in-process comparison on the same archive reduced native replay windows
from 47 to 17. That local run took 0.586 seconds with full native calibration
and 0.313 seconds with screening. The first VectorBT invocation also incurs
Numba compilation. These times describe one workload on the test machine.

| Verification | Exit | Result |
| --- | ---: | --- |
| `uv lock --project python` and `uv lock --project python --locked --check --offline` | 0 / 0 | Locked the research extra to VectorBT 1.2.2. Resolved 153 packages and preserved existing dependency versions. |
| `uv run --project python --locked --extra vectorbt pytest -q --tb=short python/apps/quant-engine/tests/test_research_parameter_sensitivity.py` | 0 | Ten passed. A changed holdout left the VectorBT evidence and native calibration unchanged. The original CLI mode and research-only report checks also passed. |
| `quant-engine-research sensitivity --input <archive> --strategy-id sma_cross --grid <grid> --vectorbt-shortlist 2` in the locked research environment | 0 | Two host runs produced byte-identical reports. |
| Locked `uv export --no-dev --extra vectorbt --no-emit-workspace`, hash-checked Linux wheel installation, and Docker study with `--network none --read-only` | 0 / 0 / 0 | Ran as an unprivileged user with a read-only input volume and bounded resources. The isolated Linux and macOS JSON files matched byte for byte, with file SHA-256 `9fdd4bd54e799859a0de1670f6f2d14332ec5a33daa6977fd2e3a281e8f1060d`. The bind-mount probe exited 125 because the Docker VM did not see the host path. A named volume resolved that. After one download timed out, the retry installed the same locked wheels and removed the volume on exit. |
| `uv build --project python --all-packages --wheel --offline` and inspection of the six application wheels | 0 | Workspace wheel metadata and contents kept the optional vendor dependency separate. |
| `pnpm run sbom` and `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | Regenerated 234 npm and 151 Python components. Python includes VectorBT 1.2.2 and its locked graph. |
| `pnpm run security:deps` with the research extra | 1 / 0 | The first PyPI metadata audit timed out. The timeout-adjusted command subsequently reported no known vulnerabilities for npm or Python. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`, packaged Bundle verification and archive credential scan | 0 / 0 / 0 | DSH official install, upgrade, failed-upgrade rollback, downgrade and removal passed in a disposable Profile. The candidate Bundle SHA-256 remained `d3f2e63fe7154a8e2e4d32052d826df1b911ac4a42ccb8acbd9c45c2f0113d89`. |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | Build, source checks, OpenAPI, dependency audit and credential scan passed. Default Python reported 1,036 passed and 54 skipped in 714.34 seconds. The opt-in VectorBT test ran separately as recorded above. |
| CI `postgres-schema` test selectors, run with `python -m pytest -q --tb=short` against a disposable PostgreSQL 17.12 container | 0 | All 53 cases from the CI selection passed. The host test environment used the matching Psycopg binary driver. The container was removed. |
| `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow` over the extracted engine wheel | 0 | No credential findings. |

The signed Testnet account recheck remains denied with `ip_binding_missing`,
`permissions_unknown_or_excessive` and `funds_observed_positive: false`. Order
submission, post-fill reconciliation and release await account admission.
