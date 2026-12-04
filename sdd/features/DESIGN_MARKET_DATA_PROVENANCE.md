# Typed market provenance without changing routing

Baseline `1e3fa0655e96e75db63d443c99e2751ce9254144`. Original issue evidence is the independently signed-off `PUBLIC_LIVE_UI_REVIEW.json` for official 1.7.7 archive `3ec2a8dc0a8584eb891578cdf4596a088e79c55c74300d56746d5a58ca82e421`. Ordinary chart requests actually go to `api.bybit.com`, while the selected Testnet native worker is a separate market feed. The drift is missing user-visible provenance, not an unintended route. No live price or raw captured response is copied into committed fixtures.

## Boundary and complexity decision

An existing client owns the market base; the Host classifies that base only after its ticker/candle request succeeds. A small pure Host module reuses `MARKET_ENDPOINTS` and returns only `bybit_public_mainnet`, `bybit_public_testnet`, `bybit_public_demo` or `unknown`. Scheme, exact official root origin, no userinfo/query/fragment/path/other port are required. URL-parser errors only become unknown. The browser never receives the base URL.

The source lives in the successful cached value, not in the Profile facts. Failed reads omit source. The optional snapshot field preserves old wire shapes. The browser validates this field against a finite label mapping and only displays it with a successful quote; old/malformed/failure values are unknown. Existing `snapshotHook` already clears obsolete data synchronously on a new selection and preserves only account/Profile facts across errors. Tests extend that invariant to market provenance.

Use one small React source-row component for finite source/status presentation. The main Client is already 483 lines, so keep it as wiring plus the explicit trading-environment prefix. Reuse existing text wrapping with a small source-row style. Native engine status already identifies Testnet and stays unchanged. No generic multi-feed registry, configurable routing, duplicate endpoint definitions or broader transport refactor is introduced. Baseline scoped software-design diagnostic is 6/8 (7.5/10): unclear output boundary and source knowledge leaked through a trading badge; the target is 8/8 with one owner and an explicit bounded display contract.

## File manifest

| Files | Purpose |
| --- | --- |
| `apps/dsh-plugin/src/lib/public-market-source.ts` | Closed enum and pure official-root classifier using existing constants |
| `apps/dsh-plugin/src/host-panel.ts`, `src/client-types.ts` | Successful/cached source projection, optional backward-compatible field |
| `apps/dsh-plugin/src/client-market-source.ts`, `src/client.ts`, `src/client-assets.ts`, `src/client-styles.ts` | Separate finite bilingual chart source/status row and explicit trading badge |
| `apps/dsh-plugin/test/{market-source-host,market-source,client-market-source}.ts` | Normal apply route, source classifier and bilingual source presentation regressions |
| `apps/dsh-plugin/test/{client-snapshot,render}.ts` | Selection/failure/old-Host and built Client integration checks |
| `apps/dsh-plugin/package.json`, root and plugin bilingual READMEs, plugin `docs/DETAIL.md` | Current 1.7.8 version and minimal user explanation |
| this Brainstorm/Define/Design and `sdd/reports/BUILD_REPORT_MARKET_DATA_PROVENANCE.md` | Drift, actual red/green, commands and limits |

## Verification boundaries

The old built Host must fail the new assertion that Testnet Profile public Mainnet quotes identify Mainnet. The normal registered Host mock denies all non-public/unsigned GET requests, uses synthetic data and disposable state, and covers cached values and failures. Pure classifier cases cover official Mainnet/Testnet/Demo and unknown custom/missing/ambiguous values without networking. Client cases cover both languages, old Hosts, unknown raw values, cache/loading/failure and state cancellation. Actual 390/1440 Chrome and official package provenance belong to independent acceptance, with no claim that offline markup alone proves geometry or actual public connectivity.
