# Verified Testnet equity history

Date 2026-11-23. The signed Testnet wallet reader records a separate economic
equity sample when it can verify a single USDT coin wallet and its cash plus
unrealized PnL. The signed Unified transaction reader queries bounded time
intervals without a currency or category filter. It validates cash changes,
scope, stable identities, and the balance chain from the previous sample.
Fees and funding stay in trading results. Verified transfers adjust the
observed equity series. Rechecking the prior covered interval catches later
corrections, including offsetting changes that preserve cash at both ends.
[Bybit transaction log](https://bybit-exchange.github.io/docs/v5/account/transaction-log).

The reconciliation store derives loss checkpoints under the account write
fence and preserves the raw input digest for replay. No schema migration is
needed for the optional wallet fields. A backup and restore fixture retains
the adjusted high-water mark and the preceding flow receipt across a process
generation change. The engine requires a loss checkpoint for the order's
current revision. A failed cash history read still permits independent order
and position reconciliation, and the worker reports loss readiness separately.

The series begins at the first supported observed wallet. At UTC rollover it
uses the preceding covered mark when the gap is at most 60 seconds. Larger
gaps keep the prior reference. Coverage starts at the first monitored mark
and tracks sampled peaks. Latest Bybit transaction responses can still receive
late entries. The previous-window check stops advancing the loss series when
reported history changes.

An initial Pyright check failed on the iterator type of the new SQLite test
fixture. The fixture type was corrected before running validation. The
end-to-end Testnet order lifecycle and the remaining production liquidation
and correlation estimates still require acceptance.

| Verification | Exit | Result |
|---|---:|---|
| `pnpm python:lint && pnpm python:typecheck` | 0 | Ruff and Pyright passed. |
| `uv run --project python --locked pytest -q -W error::pytest.PytestUnraisableExceptionWarning python/packages/quant-data/tests/{test_equity_history,test_native_risk_book,test_reconciliation_store}.py python/packages/quant-execution/tests/test_bybit_{equity_logs,http_provider,report_reader,reconciliation}.py python/packages/quant-risk/tests/test_risk.py python/apps/quant-engine/tests/{test_native_risk_context,test_bybit_admission,test_bybit_owner_process}.py` | 0 | 155 passed, including signed pagination, loss thresholds, offsetting late transactions, restore continuity and process status. |
| `pnpm python:test` | 0 | 626 passed. The 11 warnings were existing Starlette and pandas deprecations. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | DSH Bundle, TypeScript, SDK and tooling gates passed. |
| `pnpm run sbom && uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both CycloneDX inventories regenerated. |
| `pnpm run security:deps` | 0 | No known vulnerabilities reported. pip-audit skipped six editable workspace packages. |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` and a separate redacted scan of the task diff and new files | 0 | No secrets detected. |
| `git diff --check` | 0 | No whitespace errors. |
