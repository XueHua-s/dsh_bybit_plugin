# DSH strategy tools

2026-11-23. Implements the six named Strategy entries in §17. [Design](../features/DESIGN_DSH_STRATEGY_TOOLS.md)

The built-in catalogue contains 11 exact strategy versions with registry metadata. The research API reads validated archives configured by the operator. The native service runs installed versions on the same archive and returns funding, commission, partial fills, execution friction, realized episode metrics, drawdown, turnover, exposure and tail metrics in chronological windows. Completed results are available to the performance tool for the life of the process. A newly started engine can reproduce them from the retained archive. Selection uses the protected native Testnet plan. The tool returns the reviewed strategy and evaluation reference or the recorded reason for abstention.

## Real archive verification

The built Host compared `sma_cross` and `ts_momentum` using the retained 386-hour public Testnet BTCUSDT archive. Both exposed five matching window spans. All ten execution trace digests matched the earlier archives. Separate native recalculations using the current metric implementation matched all ten current artifact digests and all exported metric values. The earlier archives predate the expanded trade-episode, tail and execution-cost metrics, so their full window artifact digests differ. New results include a metrics source digest. The test did not use an authenticated exchange connection.

## Verify Gate

| Command | Exit | Result |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Nx projects, lint, TypeScript checks, unit tests, Bundle verification, generated SDK and Git tooling passed after the final schema change. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check` and `pnpm run python:lint && pnpm run python:typecheck` | 0 | OpenAPI contracts, Ruff and Pyright passed. Initial targeted runs found two lint issues and type annotations for response maps and the paper event payload. The final checks ran after the fixes. |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_history.py` | 0 | Five tests including native replay, causal inputs, local API validation and the built DSH Host across loopback. |
| `pnpm run python:test` | 0 | 721 passed. The one opt-in built-Host test was skipped in the ordinary Python run and passed in the explicit process gate. On the first full run the exact OpenAPI path expectation still listed only the earlier routes. Updated it to cover the four new research routes and their allowed methods, then reran the full suite. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | 19 process tests passed. The protected selector succeeded via the native observation capability and returned unavailable after the native freeze. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python -u -` starting the loopback engine and calling `node apps/dsh-plugin/test/strategy-research-process.ts` | 0 | Five research operations and the disabled-unconfigured selection path passed against the real Testnet archive. The first independent localhost comparison used the system proxy and exited on 502. The final independent comparison disabled proxy inheritance and checked original execution traces and newly reproduced artifact digests separately. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 registered all six named tools after install, hot upgrade and automatic restore. Uninstall removed them. Downgrade worked via the official CLI. Synthetic user state hashes were preserved. Each installed strategy tool also rejected an unsupported input without an exchange request. |
| `uv run --project python --locked python -` with a controlled second-replay failure | 0 | An overlapping replay received 409. No partial result was visible while the comparison was running or after it failed. A subsequent clean comparison completed both measurements. |
| `git diff --check`, `gitleaks git --no-banner --redact --log-opts='--all'`, and redacted `gitleaks stdin` of tracked and non-ignored working text | 0 | No whitespace issues or credential findings. |
| `pnpm run security:deps && pnpm run sbom && uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. No known dependency vulnerabilities reported with six editable packages skipped in the Python audit. |

## Open acceptance

The archive-backed entry points cover installed versions. Research-generated code, model and forward validation, production deployment, and the remaining AI Research and Trading entries in §17 have separate acceptance. The selection tool was exercised through the native Testnet owner with simulated venue responses and its freeze gate. Production-profile installation and remote publication remain pending.
