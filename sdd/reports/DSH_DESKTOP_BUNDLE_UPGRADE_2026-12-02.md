# DSH Desktop Bundle upgrade

## Result

The official DeepSeek Harness Desktop Plugins panel replaced the installed Bybit Quant Bundle with the corrected local archive `bybit-quant-dsh-plugin-1.4.10.tgz`. The desktop Profile manifest now references that archive, and the installed package reports version `1.4.10`.

The installed package was compared with all 285 regular files in the archive. Every file matched byte-for-byte. After restarting DeepSeek Harness, the Bybit Quant entry remained in the sidebar and the Plugins detail page reported `v1.4.10`.

No new crash log was created after the restart during this verification window. The previous renderer crash logs contained only `Desktop renderer exited: killed`, while the web-boot failure named DSH core `@deepseek-ai/dsh-client-ui-renderer` as the first failed entry. The redundant `@deepseek-ai/dsh-client-ui-workspace` injection was removed in the corrected Bundle.

## Remaining external blocker

Bybit Testnet signed `POST /v5/order/pre-check` continues to return HTTP 200 with business code `10024`. The account has positive available margin and zero open USDT-perpetual positions and orders. Real fill, close-only, and post-fill reconciliation acceptance remains blocked until Bybit confirms the account's eligibility. No real order was sent during this upgrade.

## Verification

| Check | Result |
|---|---|
| Official Desktop Plugins panel installation | `1.4.10` shown |
| Installed archive comparison | 285/285 files match |
| Desktop restart and sidebar entry | passed |
| Plugin detail version | `v1.4.10` |
| New renderer crash after restart | no crash log observed |
| Bybit Testnet order pre-check | external `10024` blocker remains |

## Installed Host follow-up

A subsequent read of the Desktop Profile found a local HTTP proxy override prepended to the installed `dist/index.js`. The other 284 archive members still matched, and the archived Host matched the workspace build byte for byte. The override is outside the release archive. Treat the Desktop copy as locally customized when comparing runtime behavior with the release build.
