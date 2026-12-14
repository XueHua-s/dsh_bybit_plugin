# Market-data provenance acceptance

- Successful ordinary-chart responses carry a closed, non-secret market-source enum derived from the actual `client.marketBase`. Recognize only known official HTTPS root endpoints. Custom, absent, malformed or ambiguous values become unknown. Never return the endpoint or its private query as source metadata.
- Cache the source with the successful ticker/candles, so cached reads retain the source of those values. Failed responses do not claim an observed source. Preserve current cache timing, market routing and snapshot failure/selection behavior.
- The trading Profile badge explicitly says **Trading environment / 交易环境**. Chart/price source is a separate, always visible row near the chart, with **Market data · Bybit public Mainnet / 行情来源 · Bybit 主网公开行情**, equivalent Testnet/Demo labels, and unknown fallback. Show observation/loading/cache/unavailable states separately. Old Hosts that omit source metadata remain readable and display unknown.
- Preserve the immediate clearing and abort of quotes on symbol/category/interval changes, and failure clearing. The previous account/Profile facts must never supply a market source. Reject arbitrary wire values into the unknown display state without rendering raw URLs.
- Direct source identification must remain readable at 390 and 1440 widths in both languages. Source must not require opening runtime details or a tooltip. Installed browser acceptance belongs to independent reviewers; SSR alone is not a viewport proof.
- Plugin becomes 1.7.8, engine remains 0.4.1. No model or research-grade changes, no trading, no real Profile installation, no commit/push. Preserve archived acceptance records.
- LLM Prompts: false.

## Verify Gate

```yaml
verify_gate:
  kind: test
  cmd: cd apps/dsh-plugin && node test/market-source-host.ts && node test/market-source.ts && node test/client-market-source.ts && node test/client-snapshot.ts && node test/render.ts && node test/client.ts
  pass_when: exit 0
  threshold: normal built Host source/cache/failure tests and Client provenance/selection/bilingual regressions pass
  manual_fallback: none
```

Build before tests that import dist. Complement with strict production/test types, lint, format, package presentation/version check, `git diff --check` and changed handwritten TS file line counts <=500. Coordinator owns independent installed Chrome/Manager, whole-workspace/CI and distribution acceptance.
