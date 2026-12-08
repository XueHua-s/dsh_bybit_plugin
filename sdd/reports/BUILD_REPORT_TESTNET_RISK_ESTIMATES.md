# Native Testnet risk estimates

Date 2026-11-23. The concrete native estimate source now builds the risk
context used by admission from a read-only Bybit reference, the Nautilus
market cache and the same signed risk book later checked by the ledger. The
reader checks Unified cross-margin mode, one-way symbol leverage, fee rates,
maintenance tiers and out-of-scope positions or open orders. The source
acquires references off the order loop. Native leverage is checked separately
from the existing full-notional reservation assumption.

The stress estimate charges simultaneous adverse motion on gross positions,
pending orders and the proposed order, taking each symbol's maintenance tier
at the stressed notional. It includes adverse fill basis, mark drift, entry
and close costs, and one funding period. It searches within a 100 percent
shock and rounds the covered distance down. The result applies to this
scenario and account scope. Bybit controls actual account maintenance and
liquidation. The correlation source validates 49 closed hourly mark candles
per needed symbol and calculates Pearson correlations over 48 paired returns.
[Bybit cross-margin rules](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process?tabIndex=2),
[scoped position reads](https://bybit-exchange.github.io/docs/v5/position),
[tier inputs](https://bybit-exchange.github.io/docs/v5/market/risk-limit) and
[mark-price candles](https://bybit-exchange.github.io/docs/v5/market/mark-kline).

A read-only public Testnet probe used the locked Python runtime with the actual
tier and mark-candle decoders. Both BTCUSDT and ETHUSDT returned 35 usable risk
tiers and 49 correctly aligned closed hourly marks. Signed account and fee
reads were exercised on a fixture transport. The SQLite admission test uses
the concrete source, records a valid simulated risk approval, and verifies
refusals for cumulative exposure and configured leverage. The Nautilus
sandbox test exercises the actual cached mark-price boundary.

The first checks found two Ruff pairwise-iteration findings and a Pyright
Decimal sum type issue. All three were corrected before the final gate.
Activation wiring, authenticated Testnet account reads in an operator profile,
and actual order and cancel acceptance remain open. The native worker remains
protected during observation.

| Verification | Exit | Result |
|---|---:|---|
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff and Pyright passed. |
| `uv run --project python --locked pytest -q -W error::pytest.PytestUnraisableExceptionWarning python/packages/quant-execution/tests/test_bybit_{risk_reference,http_provider,order_mapper}.py python/packages/quant-risk/tests/test_risk.py python/apps/quant-engine/tests/{test_bybit_admission,test_native_risk_estimates,test_native_risk_context}.py` | 0 | 124 passed. |
| `pnpm python:test` | 0 | 634 passed. The 11 warnings were existing Starlette and pandas deprecations. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | DSH Bundle, TypeScript, SDK and tooling gates passed. |
| `uv run --project python --locked python -` with `_tiers` and `_mark_closes` reading Testnet's public endpoints | 0 | BTCUSDT and ETHUSDT each yielded 35 tiers and 49 closed mark bars parsed by the implementation. |
| `pnpm run sbom && uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Regenerated both CycloneDX inventories. |
| `pnpm run security:deps` | 0 | No known vulnerabilities reported. pip-audit skipped six editable workspace distributions. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` and a separate redacted scan of the task diff and new files | 0 | No secrets detected. |
| `git diff --check` | 0 | No whitespace errors. |
