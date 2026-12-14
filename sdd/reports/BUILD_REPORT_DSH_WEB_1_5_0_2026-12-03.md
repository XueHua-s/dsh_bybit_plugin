# BUILD REPORT: DSH Web 1.5.0 independent interaction acceptance

## Metadata

| Attribute | Value |
|---|---|
| Date / validator | 2026-12-03, Asia/Singapore; independent acceptance worker who did not implement the DSH Client |
| Design | [Strategy economic acceptance](../features/DESIGN_STRATEGY_ECONOMIC_ACCEPTANCE.md) |
| Archive | `~/.local/state/bybit-quant/dsh-deployments/2026-12-03-1.5.0.bp0m8etj/bybit-quant-dsh-plugin-1.5.0.tgz` |
| SHA-256 | `89630dbf9eb57ff22c6ddfe6bbab58eeddb00d4400db2167accc0fa2f5f00512` |
| Evidence | Same deployment directory, `evidence/web-ui/` |
| Status | Independent Web/Chrome acceptance complete; overall workspace/release gate remains coordinator-owned |

## Mode Selection

The coordinator explicitly delegated normal UI acceptance after Python economic admission work. Official `plugin_manager` tools ran in a temporary Web Profile. Headed Google Chrome used `~/node_modules/puppeteer-core` with an independent temporary browser profile. The temporary `HOME`, `DSH_HOME`, browser state and work files were beneath `/private/tmp/bq-final-150.s8qwrrih/ui-accept`. No actual Desktop profile, credential contents, private exchange account or live order was accessed.

## Summary

The final exact archive was installed with official `plugin_manager install_bundle`, after official removal of the preliminary model package. Installed version was **1.5.0** and **379** regular archive files matched their installed bytes. DSH Web version was **0.2.3-alpha.3**. The Host was restarted before final acceptance.

Actual Chrome pointer/keyboard interaction passed in **English and Chinese**: registered Bybit sidebar, research job lookup, frozen proposal/evidence digests, independent counter-case and invalidation criterion, observed invalidation, clickable observation source job, ETHUSDT / Spot / 15m selection, refresh and plugin settings expansion. Actual Host market reads returned HTTP **200** with **180 candles** and the corresponding public Testnet ticker. API last price was 1664.11 USDT at the retained observation; the panel formatted it as 1,664.1.

## Task Execution

| Task | Result | Receipt |
|---|---|---|
| Official manager final installation | Applied, package command exit 0 | `install-final.json` |
| Exact bytes and digest | 379 files, all equal, expected SHA-256 | `exact-install-final.json` |
| Normal research submission at two times | Two completed sealed jobs, first invalidated | `research-fixture-final.json`, `normal-team-sealed/` |
| Chinese research display / source click | HTTP 200, expected job and full digest match | `zh-research-api.json`, `source-click.json` |
| Bilingual interaction / responsive checks | Probe exit 0, all assertions passed | `final-ui-accept.json`, `final-ui-accept.ts` |
| Screenshot inspection | English wide market and Chinese narrow challenge visually inspected | `final-*.png` |
| Official final uninstall | Applied, dependency absent | `remove-final.json` |
| Temporary profile / processes cleanup | All checks true | `cleanup.json` |
| Evidence secret scan | Exit 0, no leaks | Command below |

## Files Changed

This acceptance produced this report and protected local delivery evidence. It changed no DSH Client/Host implementation or managed profile files by hand. Installation/removal ran through the official Plugin Manager. Temporary probe overlays configured only the isolated profile. Generated research artifacts came from the installed package's normal team implementation.

## Research Fixture and Authority Boundary

The probe extracted the ordinary service fixture from `apps/dsh-plugin/test/research-thesis-challenge.ts`, importing the **installed final package**. It invoked `createResearchTeam.start` twice into that same isolated Host state directory. It did not edit or substitute Host API responses. Current provenance fields paired `market.price`, `market.priceObservedAt`, `referencePrice` and `dataTimestamp` from the same synthetic observation.

| Receipt | Value |
|---|---|
| Original sealed job | `bb501151-5f92-41c5-ad42-522b1bb1e3e6` |
| Subsequent observation job | `181b3631-468e-45cb-af87-535e5d02b8b0` |
| Frozen proposal digest | `04cec58046517b9e67a3568ee83a7db9b6c60897e665d743a8502643d8cab470` |
| Complete evidence digest | `99eca00080bd48130ecf2fdf5ca01320cf1a1048dd5241ef8ae6a421c25615f0` |
| Criterion | Price return ≤ −50 bps, one-hour horizon |
| Observation | 100 → 99, −100 bps, one second after the due time within the allowed observation window |
| Result | `invalidated`; source button actually loaded the subsequent sealed job |

The UI displayed cash **0 bps**, passive-long **gross** price change **−100 bps**, and hypothetical 10% proposal **gross** change **−10 bps**. It explicitly displayed that actual fills, fees, funding and strategy net returns were unknown. The source job retained its own pending challenge. These are synthetic research interaction receipts, not venue fills or economic strategy approval.

## Verification Results

### Official lifecycle and exact installation

The temporary Host probe invoked the actual registered `plugin_manager` tool with `remove_bundle` for the model package, then `install_bundle` targeting the final archive. Both final operations reported `application: applied`; the underlying install package command exited **0**. Earlier preliminary installation required a restart, which was performed. The final package was restarted and all 379 installed regular files were compared against the archive bytes with Python `tarfile` and SHA-256.

### Actual Chrome interaction

`node --experimental-strip-types /private/tmp/bq-final-150.s8qwrrih/ui-accept/seed-research-final.ts`: exit **0**, two completed sealed research jobs.

`node --experimental-strip-types /private/tmp/bq-final-150.s8qwrrih/ui-accept/zh-research-accept.ts`: exit **0**, original job/digests/invalidation/source verified against actual Host GET responses.

`node --experimental-strip-types /private/tmp/bq-final-150.s8qwrrih/ui-accept/final-ui-accept.ts`: exit **0**, both languages passed. Actual market-selection and refresh requests to `/api/bybit-quant` returned HTTP **200** for ETHUSDT, `spot`, interval `15`. The panel showed the matching ticker, candles, selected controls and settings. No `pageerror` occurred. Initial final-Host load also recorded no page errors.

### Responsive layout

Each viewport was allowed to finish responsive layout before measurement.

| Language | Viewport | Document scroll width | Panel client width | Panel scroll width |
|---|---:|---:|---:|---:|
| English | 1440 | 1440 | 1160 | 1160 |
| English | 390 | 390 | 390 | 390 |
| Chinese | 1440 | 1440 | 1160 | 1160 |
| Chinese | 390 | 390 | 390 | 390 |

Long IDs, counter-case, due window, source button and price metrics fit the narrow challenge screenshot without horizontal page/panel overflow. English wide market and Chinese narrow challenge screenshots were directly inspected.

### Cleanup

`plugin_manager remove_bundle @bybit-quant/dsh-plugin` reported **applied / changed**, and the profile dependency ceased to exist. The Chrome close controller exited **0**. The isolated Host terminated with child exit **0**; port **18754** was confirmed closed. Temporary `HOME`, `DSH_HOME`, Chrome profile, local browser endpoint and bootstrap URL files were removed. `cleanup.json` records every check as true.

The original long-lived Node browser-launch wrapper used an intentionally never-resolving top-level await; after Chrome was externally closed by the cleanup controller, Node reported its unsettled-await warning and exited **13**. The actual UI acceptance controller and Chrome cleanup controller had both already exited **0**. No browser/profile remained. This wrapper diagnostic is retained as a probe limitation, not reported as a successful wrapper shutdown.

### Evidence scan

`gitleaks dir ~/.local/state/bybit-quant/dsh-deployments/2026-12-03-1.5.0.bp0m8etj/evidence/web-ui --redact --no-banner --ignore-gitleaks-allow`

Exit **0**: approximately **61.11 KB** of text scanned, **no leaks found**. The subdirectory retains **29 payload files plus a SHA-256 manifest**. Boot output was redacted while captured. No bootstrap token or browser endpoint file was copied to delivery evidence. Evidence directories use mode 0700 and files 0600.

## Advisor Ledger / Issues

No product implementation changes were made during this independent check. Preliminary probe mistakes were corrected before final acceptance: a Puppeteer API name, initial onboarding dismissal, old-vs-new research tool-form compatibility, the API ticker field (`last`) and waiting for the responsive layout transition. The exact final artifact and current fixture were then exercised successfully. The final acceptance result is the retained exit-0 controller receipt, not those preliminary attempts.

## Deviations and Blockers

No unresolved Web/Chrome acceptance blocker. The read-only public market was used; private account, live execution and model economic quality are outside this UI receipt. The optional independent engine endpoint was intentionally unavailable in the isolated profile; no real owner authority was configured. Broader official SDK lifecycle and workspace/security gates remain separate coordinator receipts.

## Final Status

### Overall: INDEPENDENT WEB ACCEPTANCE COMPLETE

Exact final archive installed and checked; bilingual actual interactions and responsive screenshots passed; official uninstall and temporary profile cleanup completed. No real Desktop upgrade, credential operation, live trading, commit or push is claimed.
