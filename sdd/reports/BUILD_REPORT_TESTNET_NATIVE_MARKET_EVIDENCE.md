# Native Testnet market and wallet evidence

Date 2026-11-23. The native owner now subscribes to funding along with scoped
Bybit perpetual quotes. Before preparing an order, it verifies the cached
instrument, quote and funding identity, source and receive timestamps, funding
period, executable side, visible depth and minimum notional. The independent
engine uses its own evaluation time for risk freshness. Admission and native
handoff require positive funded preflight for the same instrument. The ledger
reserves the larger of executable price and limit and rounds fractional
exposure up to ledger precision on creation and partial-fill settlement.

The signed wallet reader now labels account-level totals as USD. It derives a
separate USDT risk-capital pair from priced and usable USDT collateral, caps it
by coin equity, excludes applicable locked balances and bonuses, and rounds
down. A signed report can still support settlement when its USD totals lack a
usable USDT conversion. Positive preflight balance evidence requires the
conversion. The transport and reconciliation regressions remain split to stay
under the repository's file length limit.
[Bybit wallet balance contract](https://bybit-exchange.github.io/docs/v5/account/wallet-balance)
and [Bybit market tickers](https://bybit-exchange.github.io/docs/v5/market/tickers).

| Verification | Exit | Result |
|---|---:|---|
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff and Pyright passed after correcting a stale test import and using a consistent set type in the wallet schema check. |
| `uv run --project python --locked pytest -q -W error::pytest.PytestUnraisableExceptionWarning python/packages/quant-execution/tests/test_bybit_{order_mapper,http_provider,report_reader,reconciliation}.py python/apps/quant-engine/tests/test_bybit_{admission,owner_process}.py python/packages/quant-data/tests/test_command_ledger.py` | 0 | 103 passed. The Nautilus sandbox refused missing market evidence before preparing a qualifying order and recording acceptance. Signed fixtures cover non-unit conversion, unavailable USDT capital, and continued USD reconciliation. |
| `pnpm python:test` | 0 | 606 passed, with the existing pandas and Starlette dependency deprecation warnings. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | DSH Bundle, TypeScript, SDK and tooling gates passed. |
| `pnpm run sbom && uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both CycloneDX inventories regenerated. |
| `pnpm run security:deps` | 0 | No known vulnerabilities reported. pip-audit skipped six editable workspace distributions. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` and a separate redacted stdin scan of the task diff and new files | 0 | No secrets detected. |
| `git diff --check` | 0 | No whitespace errors. |

The Testnet worker remains protected. A production risk context still needs
position and order exposure, independently observed equity/loss history,
liquidation risk, correlation and durable reservation coverage. Authenticated
Bybit order lifecycle, cancellation and real venue latency require separate
acceptance.
