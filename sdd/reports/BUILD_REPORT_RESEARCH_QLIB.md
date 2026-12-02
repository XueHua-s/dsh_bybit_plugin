# Qlib factor and model research on Bybit archives

The optional research command uses Qlib 0.9.7 from PyPI. It builds a
temporary hourly feature store from closed Bybit candles, evaluates five
released Alpha158 formulas, and fits Qlib's ridge model on purged data.
The study reserves the terminal holdout for the selected penalty.
Nautilus evaluates those predictions under the archived execution and
funding assumptions. [Design](../features/DESIGN_RESEARCH_PURGED_MODEL.md#qlib-research-on-bybit-archives)

## Public archive

The fixture is the sealed `bybit-testnet-btcusdt-training-cut-20261120`
USDT perpetual archive with 314 closed hourly bars in
`python/apps/quant-engine/dist/research/frozen-model-review-btcusdt-20261123/training-input.json`.
Its input file SHA-256 is
`8eeb7381db4c2a2b52cbad1e4b38bd2a6dc3ea45ee7a44120f49c647d5ff5f6c`.
The adjacent four-hour study spec has file SHA-256
`db125d62a35720d76995eea1f3da42719608d4a013a3a9262b119e84e6506102`.

Two development folds selected penalty 10.0. The final model fit used
129 admissible training rows and the holdout had 47 forecasts. The model
MSE was 16,355.11 bps² compared with 16,284.69 bps² for the training-mean
forecast. Nautilus recorded 13 fills for the model exposure path and 34
for the deterministic factor baseline under the same assumptions.

## Verification

| Command | Exit | Observed result |
| --- | ---: | --- |
| `uv lock --project <probe> --python 3.12`, `UV_OFFLINE=1 uv lock --project python --check` | 0 / 0 | Resolved 254 packages. Qlib is locked to supported CPython 3.12 wheels. |
| `uv sync --project <probe> --python 3.12 --locked --no-install-workspace --extra qlib` | 0 | Installed the released wheel and its locked dependencies on macOS arm64. The Qlib model import required Homebrew's OpenMP runtime. After staging the verified bottle in the scratch directory, the direct CPython import, hourly factor extraction and Qlib model smoke all passed. |
| `uv run --project python --python 3.12 --locked --extra qlib pytest -q <Qlib tests> <model-study tests>` in the scratch environment | 1 | The library search path for the staged OpenMP bottle was unavailable to the pytest executable. Direct invocation of the same environment's CPython with that path resolved both failures. |
| `<probe>/.venv/bin/python -m pytest -q python/apps/quant-engine/tests/test_research_qlib_study.py python/apps/quant-engine/tests/test_research_model_study.py` | 0 | Seven passed with the staged OpenMP library. A change starting on the first holdout signal cutoff left development, the selected fit and first forecast unchanged. The next forecast changed. |
| `python -m quant_engine.research_cli qlib-study --input <archive> --spec <spec>`, twice on macOS arm64, followed by `cmp` | 0 / 0 / 0 | Reports matched byte for byte. Report file SHA-256 `18049ca822ce010bd6ab25610f06a7e3b3e422287d22c2f7a546924c84b3d798`. |
| `sandbox-exec` with networking and reads of the Bybit state directories denied, `env -i`, built wheels, and the same archive CLI, followed by `cmp` | 0 / 0 | The sandboxed macOS study produced the same report bytes. The package and archived data came from the scratch directory. |
| `uv export --project python --locked --no-dev --extra qlib --no-emit-workspace`, container `pip install --require-hashes --no-deps`, then `uv pip sync --python-platform x86_64-manylinux_2_36 --target <scratch-site> --require-hashes` | 0 / 1 / 0 | The first Linux dependency download timed out. The targeted uv retry installed 206 hash-checked packages for CPython 3.12. The Linux image used Debian's `libgomp1` 12.2.0-14+deb12u1. |
| Two Docker archive studies with the built wheels and Linux dependency target, followed by `cmp` | 0 / 0 / 0 | The non-root Linux x86-64 runs used an input volume and root filesystem mounted read-only, networking disabled, and bounded CPU and memory. Both reports had file SHA-256 `db7c1c88cd207ff8f58672275d9317a05a33d7d34f78658609ad78a7b5b07368`. |
| `python -m quant_engine.research_cli model-study --input <archive> --spec <spec>` with the prior VectorBT-stage wheels and current code, followed by `cmp` | 0 / 0 / 0 | Existing model report matched byte for byte across the Qlib change. Report file SHA-256 `7454c053a2a950bd3d93a82e1f8a161eab623894369059ad388ac4185978d2bd`. An older report retained alongside the fixture has the older strategy implementation hash and its corresponding artifact hash. |
| `uv build --project python --all-packages --wheel --offline`, metadata inspection and `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow <extracted-wheels>` | 0 / 0 / 0 | All six project wheels built and passed the credential scan. PyQlib is a research workspace extra outside the project wheels. |
| `pnpm run sbom` and `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | Rebuilt the CycloneDX documents with 234 npm and 252 Python components. The Python SBOM includes PyQlib 0.9.7. |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official DSH 0.2.2-rc.5 installed, upgraded, downgraded and removed the Bundle in a disposable Profile. The malformed upgrade was rejected and rolled back. State and managed OAuth preservation checks passed. |
| `pnpm --dir apps/dsh-plugin pack --pack-destination <scratch>`, `bundle:check --archive <archive>` and `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow <extracted-bundle>` | 0 / 0 / 0 | The candidate Bundle declared its Host and Client, passed patch validation and had no credential findings. Bundle SHA-256 `d3f2e63fe7154a8e2e4d32052d826df1b911ac4a42ccb8acbd9c45c2f0113d89`. |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | Build, SDK/OpenAPI drift, source checks, and credential scan passed. npm and Python dependency audits reported no known vulnerabilities. Default Python reported 1,036 passed and 57 skipped. |

The Linux x86-64 and macOS arm64 runs selected the same penalty and
generated identical target exposures, native execution traces and
benchmark results. Their maximum forecast difference was
`0.000000000011` bps. Each platform reproduced its own report bytes.
Reports are retained in `python/apps/quant-engine/dist/research/qlib-btcusdt-20261129/`.

The installed `desktop` Profile's package metadata reports Bundle 1.4.6
with the package resolved outside the source checkout. This research
slice used public archive data. The latest signed Testnet preflight
remains denied on IP binding, scope and observed available funds. A real
Testnet order and post-fill signed reconciliation are pending.
[Testnet account evidence](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
