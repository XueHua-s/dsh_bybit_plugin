# DSH Web 1.5.1 — independent incremental acceptance

2026-12-03, Asia/Singapore. Independent UI recheck of the formal 1.5.1 archive following the ninth-role report truncation fix. This work changed no implementation and did not rerun economic research. It reused the proven 1.5.0 interaction probe with a new temporary `HOME`, `DSH_HOME` and headed Chrome profile.

## Exact archive and official installation

| Item | Observed result |
|---|---|
| Archive | `~/.local/state/bybit-quant/dsh-deployments/2026-12-03-1.5.1.ws1e8url/bybit-quant-dsh-plugin-1.5.1.tgz` |
| SHA-256 | `5f31e4fbf91d97c08a14c99afe2c1f4cf18a9e0f017b79588fc8023d9f316f85` |
| Installation | Actual official `plugin_manager install_bundle`; package command exit **0**, `changed: true`, `restart-required` |
| Restart | Isolated Host restarted before final browser acceptance |
| Installed contents | **379** regular archive members compared byte for byte, all equal; installed version **1.5.1** |
| Runtime | DSH Web **0.2.3-alpha.3**, headed **Chrome/158.0.8127.91** |
| Temporary work | `/private/tmp/bq-ui-151-3rk8g3vg` |
| Persistent evidence | Deployment directory above, `evidence/web-ui/` |

The manager was invoked through a temporary Cordis probe; managed profile files were not edited by hand. Host environment contained only the temporary home/profile, ordinary executable path and probe configuration. No actual Desktop profile, credential contents or real exchange account was accessed. The isolated plugin used public Testnet market data and no private owner authority.

## Normal research and source navigation

The fixture was freshly extracted from `apps/dsh-plugin/test/research-thesis-challenge.ts` and imported the installed **1.5.1** package. Two normal `createResearchTeam.start` calls generated sealed research records in the same isolated Host state directory. The snapshot paired `market.price` / `market.priceObservedAt` with `referencePrice` / `dataTimestamp`. No Host response was intercepted or edited.

| Receipt | Value |
|---|---|
| Original job | `7a975adf-b19e-4421-b351-2911afd97327` |
| Observation source job | `c7e0a87a-e88d-4f8f-b09c-5571e3b59bc8` |
| Frozen proposal digest | `9c5f041f895cf03a7e26ec08890b5a0e15548c518b1b42dd8e8100c333955dc9` |
| Complete evidence digest | `e7ceece42fdb2f4e33aeb48c0ca08635c1fb2dc24e4ae5cd70f338881e76ab2b` |
| Criterion / outcome | Price return ≤ −50 bps after one hour; 100 → 99 at the due window triggered `invalidated` |

Actual English and Chinese browser interactions found the original job, displayed the proposal/evidence digests, seven analyst reports, independent counter-case, criterion, due window and invalidation. Clicking the observation-source button returned HTTP **200** and displayed the second sealed job. The original record could then be looked up again. The full Chinese Host response was checked against both complete frozen digests and the source job ID.

The UI honestly displayed cash **0 bps**, passive-long **gross** price change **−100 bps**, hypothetical target-exposure **gross** change **−10 bps**, and unavailable actual fills/costs/strategy net return. These are explicitly synthetic research interaction receipts. The separate model truncation reproduction/fix remains the coordinator's model evidence, rather than a claim that this fixture ran a real LLM.

## Market, settings and responsive interaction

Both languages passed actual pointer/keyboard actions for **ETHUSDT → Spot → 15m**, refresh and settings expansion. All four retained market selection/refresh responses were HTTP **200**, with **180** candles. Observed public ticker values were **1668.91** USDT in the English pass and **1668.49** in the subsequent Chinese pass; screenshots showed their normal formatted display.

| Language | Viewport | Document scroll width | Panel client width | Panel scroll width |
|---|---:|---:|---:|---:|
| English | 1440 | 1440 | 1160 | 1160 |
| English | 390 | 390 | 390 | 390 |
| Chinese | 1440 | 1440 | 1160 | 1160 |
| Chinese | 390 | 390 | 390 | 390 |

Responsive measurements waited for layout to settle. No horizontal page/panel overflow and no `pageerror` occurred. Initial stable Host load also recorded zero page errors. English wide market and Chinese 390px challenge screenshots were directly inspected. Fresh DSH welcome/login prompts were dismissed through their normal UI close control; no account was configured.

## Commands and exits

| Command / operation | Exit / result |
|---|---|
| Official install package operation | **0**, then required restart performed |
| `node --experimental-strip-types /private/tmp/bq-ui-151-3rk8g3vg/seed-research-final.ts` | **0**, two completed sealed jobs |
| `node --experimental-strip-types /private/tmp/bq-ui-151-3rk8g3vg/prepare-panel.ts` final stable run | **0**, registered sidebar opened, no page errors |
| `node --experimental-strip-types /private/tmp/bq-ui-151-3rk8g3vg/final-ui-accept.ts` | **0**, English and Chinese assertions passed |
| `node --experimental-strip-types /private/tmp/bq-ui-151-3rk8g3vg/zh-research-accept.ts` | **0**, full digests/source checked against actual Host response |
| Official `plugin_manager remove_bundle @bybit-quant/dsh-plugin` | **0**, `applied`, `changed: true`; dependency absent |
| Chrome close controller | **0** |
| Long-lived Chrome launch wrapper | **0**, normally resolved on browser disconnect; no unsettled-await exit |
| Isolated Host child | **0** |
| New evidence hash manifest verification | **0**, **35** payload hashes match |

An initial fresh-profile attempt hit DSH's welcome/login modal before the Bybit panel could open; normal dismissal and a stable post-restart browser run resolved it. No product implementation or acceptance assertion was weakened. The final exit-0 controller receipts are retained.

## Cleanup

Official removal completed before shutdown. Chrome and Host were closed normally; loopback port **18755** was confirmed closed. Temporary `HOME`, `DSH_HOME`, Chrome profile, browser endpoint and bootstrap URL files were removed. `cleanup.json` records all cleanup checks as true and both Chrome-wrapper and Host-child exit codes as **0**. No temporary profile remained active.

## Evidence scan

`gitleaks dir "$HOME"/.local/state/bybit-quant/dsh-deployments/2026-12-03-1.5.1.ws1e8url/evidence/web-ui --redact --no-banner --ignore-gitleaks-allow`

Exit **0**, approximately **60.49 KB** scanned, **no leaks found**. The protected evidence directory contains **35 payload files plus `manifest.json`**, including manager receipts, actual browser assertions, screenshots, normal sealed research records and executed probes. Bootstrap output was redacted while captured; bootstrap and browser endpoint files were not copied. Directories use mode 0700 and files 0600.

## Prior 1.5.0 evidence retained

Every one of the **29** payload hashes in the original 1.5.0 Web UI manifest was rechecked and remained unchanged, exit **0**. The result is retained as `previous-evidence-preserved.json` in the new evidence directory. The [1.5.0 UI report](BUILD_REPORT_DSH_WEB_1_5_0_2026-12-03.md) and its evidence were not replaced.

## Result

**PASS — independent exact-package 1.5.1 Web/Chrome interaction acceptance complete.** Overall workspace/security/release acceptance remains coordinator-owned. No implementation, actual Desktop installation, credential operation, real order, commit or push is claimed by this recheck.
