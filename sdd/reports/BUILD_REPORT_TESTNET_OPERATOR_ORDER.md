# Testnet operator order build receipt

Date 2026-11-23. Build followed the existing native Testnet design and the
[operator authorization design](../features/DESIGN_TESTNET_OPERATOR_ORDER.md).
The work uses one local operator-launcher authorization for a Testnet USDT
linear IOC limit order. The execution process composes signed preflight,
private reconciliation, native market evidence, deterministic risk,
ledger claims and the pinned Nautilus strategy.

## Changes and evidence

- The packaged worker consumes the order scope, expiry and policy through its
  own inherited pipe. The worker holds the account protected until admission
  and protects it again before yielding after the handoff attempt.
- IOC intent is part of the immutable command fingerprint. The unchanged
  default serialization preserves fingerprints for earlier orders. No
  relational schema change or operator database migration was required.
- The subprocess regression loads the worker entry point, fixture signed
  replies, a private stream, a migrated SQLite database and the actual
  Nautilus sandbox. It reaches native acceptance and fill, folds the signed
  reports into the original ledger command, observes an identical request
  after process replacement, and refuses the changed payload.
- Sandbox execution exposed a timestamp precision mismatch. A millisecond
  venue timestamp from the same millisecond as a local nanosecond decision
  was interpreted as earlier than the decision. Settlement compares whole
  milliseconds now.
- Negative cases cover scope, expiry, extra input, missing signed order
  permission, operator risk cap and deadline expiration before native send.

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-testnet --help` | 0 | Installed console entry point exposes the launcher option |
| `uv run --project python --locked pytest python/apps/quant-engine/tests/test_bybit_operator_order.py -q` | 0 | 5 subprocess tests passed after the timestamp fix |
| `pnpm python:lint` | 0 | Ruff checks and formatting passed |
| `pnpm python:typecheck` | 0 | Pyright reported zero errors, warnings or information items |
| `pnpm python:test` | 0 | 641 tests passed with 11 existing dependency deprecation warnings |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | Build, Bundle, TypeScript, SDK and tooling gates passed |
| `pnpm run security:deps` | 0 | No known third-party vulnerabilities found by the configured scans. The Python scan skips six editable workspace packages |
| `pnpm run sbom` | 0 | npm CycloneDX regenerated |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Python CycloneDX regenerated |
| `gitleaks git --redact --no-banner --ignore-gitleaks-allow` | 0 | 36 commits scanned with no findings |
| Task patch piped to `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow` | 0 | Tracked patch plus untracked task files scanned with no findings |
| `git diff --check` | 0 | Tracked diff passed whitespace validation |

## Open acceptance

Authenticated Testnet exchange orders, partial fills, explicit cancel,
reduce-only and separate close-position authorization remain open. The
launcher path does not enable Mainnet or autonomous DSH scheduling. No
operator credentials were loaded, no exchange orders were sent, and there
was no commit or remote push.
