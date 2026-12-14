# Combinatorial purged development paths

2026-11-23. Progress on AT-026 and §15.
[Design](../features/DESIGN_RESEARCH_CPCV.md)

The offline CPCV command reuses the labelled five-factor ridge model.
Each training set excludes shared test interval endpoints and overlapping
information intervals. The post-test embargo starts after the last label
in each tested group resolves. For later training rows the six-hour
factor lookback must also clear the test interval. Each path uses one out-of-sample forecast
per development entry and replays them in chronological order through
the native engine on common cost assumptions.
[Combinatorial purged cross-validation](https://www.wiley.com/en-in/advances-in-financial-machine-learning-p-9781119482109)

## Archived BTCUSDT study

The study used six chronological groups, two held out per combination,
four-hour open-to-open labels, one-hour execution delay, a fixed ridge
penalty of 1, and a two-hour post-test embargo. The 15 fits produced
five complete paths with 187 observations each. A split purged between
5 and 20 training rows for label overlap, embargoed between 0 and 4
rows, and removed between 0 and 8 additional rows for feature overlap.
Review identified feature overlap beyond the configured two-hour
embargo. The final rerun enforced the full lookback and retained the
earlier exploratory output under `pre-feature-purge`.

| Diagnostic | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: |
| Forecast mean absolute error (basis points) | 80.372 | 84.560 | 91.712 |
| Native replay net return | +2.540% | +3.980% | +4.986% |

The native deterministic factor baseline on that development window
returned -0.073%. CPCV measures dispersion over one shared period and
some combinations train on later development groups. The independent
chronological study reported separately has a final holdout. Its report
reproduced byte for byte after this change. A fixture replacing the
final holdout data left the CPCV splits, forecasts and results unchanged.

The archived report digest is
`63ec8dd3c186205fc82e95fd69caadbee94899c0de7c9088daae136f9c286b82`.
The model spec, summaries, report, packaged Linux result and isolation
receipt are in
`python/apps/quant-engine/dist/research/cpcv-btcusdt-20261123`.
The packaged Linux and macOS reports are byte-identical.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short` scoped to CPCV, model study and historical replay | 0 | 11 tests passed, including purge, embargo, path assignment and holdout perturbation |
| `quant-engine-research model-cpcv --input <archive> --spec <spec>` twice through `uv run --project python --locked python -` | 0 | Deterministic CPCV report and unchanged rolling study bytes |
| `quant-engine-research model-cpcv-schema` and independent verification of the archive | 0 | Verified schema, all 30 tested-group assignments, all 1,550 retained training rows across splits, and reported MAE for 935 forecasts |
| `uv build --project python --all-packages --wheel` and `docker run --network=none --read-only` with the pinned input-only, bounded runtime | 0 | Packaged model study matched the host and emitted the isolation receipt |
| `pnpm python:lint` and `pnpm python:typecheck` | 0 | Ruff, formatting and Pyright passed after correcting two initial lint findings and narrowing the lookback value in the regression test |
| `pnpm python:test` | 0 | 708 tests passed with 271 warnings from upstream test-client and native replay code |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `pnpm exec nx run quant-engine:openapi-check` with the same Nx settings | 0 | TS, Bundle, tooling and contract checks passed |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` and `node --experimental-strip-types apps/dsh-plugin/test/sandbox.ts` | 0 | Official Bundle lifecycle and code sandbox checks passed |
| `pnpm run security:deps`, `pnpm run sbom`, and `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. Dependency scans reported no known vulnerabilities, with six editable workspace packages excluded from the Python scan. |
| Redacted `gitleaks git`, scoped working files through `gitleaks stdin`, local archive through `gitleaks dir`, and `git diff --check` | 0 | No reported credential matches or tracked whitespace errors |

## Open acceptance

The study uses one predeclared model configuration on one development
archive. A periodic degradation review, versioned trained-model
registry, and trained-model paper validation remain open. The
independent SOLUSDT paper trial was still recording samples before
its scheduled Testnet funding event.
