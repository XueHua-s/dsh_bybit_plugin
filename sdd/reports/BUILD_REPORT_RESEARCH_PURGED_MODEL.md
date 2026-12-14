# Purged validation of a trained factor model

2026-11-23. Progress on AT-024, AT-026 and AT-030.
[Design](../features/DESIGN_RESEARCH_PURGED_MODEL.md)

The research CLI now fits a ridge regression on the existing five
independently implemented Alpha158 factors. It standardizes features
using training data, tunes regularization on expanding development
folds, then fits once for the independent holdout. Before each fit,
the trainer excludes labels that end at or after the first evaluation
signal cutoff. Forecasts, coefficients, train boundaries, input digests
and native execution evidence are all retained.
[Ridge regression](https://www.stat.berkeley.edu/~ryantibs/timeseries-f23/lectures/smoothing.pdf) · [Purging and embargo](https://catalogimages.wiley.com/images/db/pdf/9781119482086.excerpt.pdf)

## Archived BTCUSDT study

The study used one-hour Testnet candles and funding, a four-hour
open-to-open label, and the existing one-hour execution delay. It
compared penalties 0.01, 0.1, 1, and 10 in development. It selected
10 using pooled squared forecast error, refit on 187 eligible rows,
and excluded five labels at the holdout cutoff. The holdout had 61
observable forecast outcomes.

| Holdout metric | Trained ridge model | Baseline |
| --- | ---: | ---: |
| Forecast mean absolute error (basis points) | 134.828 | 134.558, training mean |
| Forecast mean squared error (basis points squared) | 40,960.573 | 40,955.638, training mean |
| Native replay net return | -0.604% | +0.058%, installed factor strategy |
| Native filled orders | 24 | 53, installed factor strategy |

The model emitted greater forecast error and lower native net return
than their respective baselines in this holdout. A controlled fixture
replaced every holdout candle and verified that the selected penalty,
development evidence, final fit and first forecast remained unchanged.
The final fill and fee comparison used the same native engine and costs.

The report digest is
`e687140fec946324ef35e4aad0b5822a405e7f881b66dee94bbc14ce5c530266`.
The Linux isolation run and macOS host returned byte-identical reports.
The spec, reports, summary and isolation receipt are in the ignored local
archive `python/apps/quant-engine/dist/research/purged-model-btcusdt-20261123`.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short` with the model study, historical replay and sensitivity test files | 0 | 16 focused tests passed, including strict purge and holdout perturbation |
| `quant-engine-research model-study-schema` and an independent Python check of the archived report | 0 | Confirmed the declared schema, all 61 label horizons, purge boundaries, reported MAE, native fill count and isolated artifact digest |
| `quant-engine-research model-study --input <archive> --spec <spec>` twice through `uv run --project python --locked python -` | 0 | Both runs matched. Prior SMA replay and parameter-grid artifacts reproduced byte for byte. |
| `uv build --project python --all-packages --wheel` and `docker run --network=none --read-only` with the pinned, resource-limited runtime and read-only inputs | 0 | Packaged model study matched the host and produced an isolation receipt |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Formatting, lint and Pyright passed |
| `pnpm python:test` | 0 | 704 tests passed with 235 upstream deprecation warnings from the existing test-client and native replay libraries |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TS, Bundle, tooling and OpenAPI checks passed |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Official lifecycle passed in disposable profiles, along with network, filesystem and read-only-root sandbox checks |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. Dependency scanners reported no known vulnerabilities, with six editable workspace packages excluded from the Python scan. |
| Redacted `gitleaks git`, scoped working files through `gitleaks stdin`, the local archive through `gitleaks dir`, and `git diff --check` | 0 | No reported credential matches or tracked whitespace errors |

## Open acceptance

This validates chronological supervised fitting on one dataset and
retains a reproducible research result. Combinatorial purged
cross-validation, trained-model registry and paper integration, and
venue validation remain open. The study created no trading approval.
