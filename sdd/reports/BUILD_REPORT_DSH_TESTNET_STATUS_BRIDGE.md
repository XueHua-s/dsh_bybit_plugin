# DSH Testnet status bridge build report

## Metadata

| Attribute | Value |
| --- | --- |
| Date | 2026-11-23 |
| Feature | Authenticated Testnet observation and DSH scheduling fence |
| Define | [Bybit AI Quant](../features/DEFINE_BYBIT_AI_QUANT.md) |
| Design | [DSH Testnet status bridge](../features/DESIGN_DSH_TESTNET_STATUS_BRIDGE.md) |

## Mode selection

Direct build with isolated Testnet fixtures. The native process uses the
actual Nautilus sandbox. The cross-process check loads the built Host
and invokes its registered observation tool and dashboard Fetch route.

## Summary

The optional status server runs on the independent Testnet owner's event
loop. It binds numeric loopback, verifies the same-user private socket
scope and accepts only scoped observation requests. It reports the
current entry latch, connection, reconciliation and pending managed
order count. Request lookup is limited to durable native commands in
the configured session. No migration was required.

The generated TypeScript SDK validates the response shape, origin,
environment, session and original request ID. The DSH Host keeps
the capability out of the tool and dashboard output. The dashboard
displays entry control and reconciliation through its existing engine
check. When configured, Testnet research checks the current entry
revision before starting an Agent and before writing simulated
decisions. A later resume does not revive an earlier cycle.

## Files changed

| Area | Work |
| --- | --- |
| Native observation | Added `bybit_status_api.py`, `bybit_status_server.py` and `local_capability.py`; wired optional owner startup and shutdown. Paper retains its protocol through a compatibility entry point. |
| Durable reads | Added session-, account- and environment-scoped `native_request` lookup in `ledger.py` |
| Contract | Added Testnet FastAPI export, OpenAPI and generated SDK. The Nx drift gate checks all three engine contracts. |
| DSH | Shared local capability transport, Testnet observer, Host read tool, authenticated dashboard view, visible status and scheduler entry-revision checks |
| Verification | SDK shape/scope and scheduler regressions. Native plus built-Host process smoke added to CI. |

## Verify gate

| Command | Exit | Evidence |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-openapi --testnet --output contracts/openapi/quant-testnet.v1.json` | 0 | Testnet contract exported without starting the process |
| `pnpm sdk:generate` | 0 | Generated Testnet API types and runtime validators |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check` | 0 | All three checked-in OpenAPI contracts match FastAPI |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache` | 0 | Real built Host read status and original receipt before and after a freeze from the separate native sandbox process |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript build, lint, types, tests, SDK and Bundle checks |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Host test sources typechecked |
| `pnpm python:lint` | 0 | Ruff checks and formatting passed |
| `pnpm python:typecheck` | 0 | Pyright reported zero errors, warnings or information items |
| `pnpm python:test` | 0 | 656 tests passed with 11 dependency deprecation warnings |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 1, 0, 0 | First attempt requested a restart during Host install without a captured reason. Two subsequent attempts verified the packaged CLI and hot Host lifecycle, failed-update restoration, six unchanged synthetic state files, and clean SDK shutdown. The probe now captures official restart reasons. |
| `pnpm run security:deps` | 0 | No known third-party vulnerabilities found. Six editable workspace packages were skipped. |
| `pnpm run sbom` | 0 | npm CycloneDX regenerated |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Python CycloneDX regenerated |
| Tracked patch and untracked task files piped to `gitleaks stdin --redact --no-banner --ignore-gitleaks-allow` | 0 | No findings |

## Installed Web profile

Installed the packed 1.4.5 Bundle with `dsh plugin --profile web add
<archive>` (0) in a disposable `DSH_HOME`. Started `dsh --profile web
--patch <observation.patch.yml> --no-open --host 127.0.0.1 --port 0`
with an invocation-only observation overlay. The Web launcher authorized
the temporary browser session, then returned it to the loopback root.
The browser opened Bybit Quant from the sidebar and used Check engine.
The first read reported unavailable after the initial fixture worker exited.
With a new native Nautilus sandbox worker, the installed Client displayed
fresh reconciliation and open entry mode. Running
`quant-engine-testnet-control freeze --database <fixture> --session
owner-fixture-session --account-ref fixture-account --request-id
web-acceptance-freeze` (0) applied revision 1. A second Check engine
displayed “测试网开仓已冻结” and zero pending managed orders.

A cookie-jar HTTP probe exited 0 after checking the official bridge returned
401 without a session, 403 with a foreign Origin, and 200 with a redacted
frozen-status response in an authenticated session. The native worker used
fixtures for private transport and execution. The browser loaded public
Bybit chart data. The temporary package was removed with
`dsh plugin --profile web remove @bybit-quant/dsh-plugin` (0).

## Open acceptance

DSH execution proposal submission, automated Testnet order authorization,
authenticated Bybit venue acceptance, and active-profile upgrade
acceptance remain open. The DSH bridge has status and receipt permissions.
The scheduler's decision contract remains simulated. No operator
credentials were loaded, no exchange orders were sent, and there was
no commit or remote push.
