# BUILD REPORT: DSH OAuth bridge 403 repair

## Scope

The expired Mainnet OAuth attempt returned a generic 403 before the authorization
action reached the Host. The DSH browser bridge can serve its page from a local
loopback authority and dispatch plugin requests to `dsh.internal`. In that
configuration Fetch Metadata reports `Sec-Fetch-Site: cross-site`, which the
previous origin fence rejected before checking the trusted local relay.

## Change

`apps/dsh-plugin/src/lib/dashboard-origin.ts` now evaluates the Origin and Host
relationship first. It permits only the DSH internal relay with an HTTP(S)
loopback or `dsh.internal` origin and a local or `dsh.internal` Host authority.
External origins, missing origins on cross-site requests and malformed
authorities remain rejected. The OAuth, Agent API, repository and strategy
routes all share this fence.

## Verification

| Command | Exit | Result |
|---|---:|---|
| `pnpm --filter @bybit-quant/dsh-plugin run build` | 0 | Host and Client rebuilt |
| `pnpm --filter @bybit-quant/dsh-plugin run typecheck` | 0 | strict source types pass |
| `pnpm --filter @bybit-quant/dsh-plugin run typecheck:tests` | 0 | test types pass |
| `pnpm --filter @bybit-quant/dsh-plugin run lint` | 0 | existing warnings only |
| `pnpm --filter @bybit-quant/dsh-plugin exec node test/dashboard-origin.ts` | 0 | local bridge and external-origin cases pass |
| `pnpm --filter @bybit-quant/dsh-plugin exec node test/oauth.ts` | 0 | 10 OAuth mock cases pass, no exchange request |
| `pnpm --filter @bybit-quant/dsh-plugin run test:unit` | 0 | unit suite pass, including the new fence test |
| `pnpm --filter @bybit-quant/dsh-plugin run bundle:check` | 0 | Bundle metadata and credential boundary pass |

The user completed Chrome OAuth after the Plugin Manager installed 1.7.8 in
the desktop Profile. The DSH permission check verified a signed read and
reported wallet transfer permissions. The desktop had no Mainnet owner
observation binding and the scheduler remained off. The candidate Bundle 1.8.0
passed the official manager lifecycle in temporary profiles. It has not been
installed into the desktop Profile.

## Remaining acceptance

The independent owner needs an OAuth-selected account whose signed V5 key
permissions meet the owner policy. The local terminal OAuth flow can provision
that account without manual API key creation. The desktop authorization reported
wallet transfer permissions during the check above. Signed owner preflight and
protected observation are pending before the local first-order acceptance.
[Mainnet OAuth setup](../../docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

## Mainnet OAuth setup correction

The operator clarified that setup should use OAuth. The previous runbook
prescribed manual key creation. Bybit's local AI subaccount flow issues the
V5 HMAC signing pair through PKCE and account selection. The existing Mainnet
launcher can read that encrypted account file. The signed permission gate
continues to require the expected subaccount and the approved contract scope.
The DSH-managed Mainnet connection and the standalone owner use different
credential stores. [Bybit OAuth guide](https://www.bybit.com/en/learn/ai-subaccount/agent-connect)

| Check | Exit | Evidence |
|---|---:|---|
| `pnpm run verify` | 0 | Build, source checks, Bundle metadata, DSH unit tests and generated SDK checks passed |
| `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_mainnet_launcher.py python/apps/quant-engine/tests/test_bybit_mainnet_preflight.py` | 0 | 23 tests passed, including encrypted OAuth source for preflight and startup and UID mismatch before execution |
| Local Node/Python interoperability smoke | 0 | The built TypeScript OAuth account selection wrote an encrypted fixture. The Python launcher accepted the matching UID and refused a different UID. Bybit HTTP was mocked |
| `uv run --project python --locked --offline pyright python/apps/quant-engine/tests/test_bybit_mainnet_launcher.py` | 0 | No type errors |
| `pnpm bundle:check` | 0 | Rechecked the Bundle after the bilingual documentation edits |
| `git diff --check` and `node scripts/git-hooks.ts check-secrets` | 0 | Workspace diff checks and secret scan passed |

The previously started full Python run exited 0 with 1,205 passing and 86
skipped. A duplicate full run was interrupted after the earlier result was
collected. The 23-test launcher and preflight run covers the changed Python
test file.

Bybit documents permission scoping on the web platform. Whether Bybit will
return the required signed scope for this selected OAuth-issued key remains
unverified. The existing desktop permission result still blocks Mainnet owner
acceptance. No exchange orders, OAuth scope changes, credential migration or
production data migration were performed during this correction.
