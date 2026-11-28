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

## Open acceptance

The grid uses deterministic installed signals and chronological
calibration. Supervised purging, combinatorial cross-validation, model
training, and promotion of a non-default parameter artifact through the
paper, approval and deployment gates remain open. No candidate was
approved for trading.

The separate SOLUSDT public-market paper trial was still recording its
scheduled samples. Its 08:00 UTC funding settlement remains pending.
