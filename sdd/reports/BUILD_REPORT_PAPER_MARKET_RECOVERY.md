# Prospective paper market recovery

2026-11-23. [Design](../features/DESIGN_PAPER_MARKET_RECOVERY.md)

The second BTCUSDT trial reached five observations and exited 1 with `research_market_sample_unavailable`. Both sealed trials failed around two minutes after an hourly boundary. Four later public Testnet samples succeeded at book ages of 495–1,804 ms. The previous journals contain no finer provider diagnostic, so the reason for those outages is unverified.

The sampler now waits with bounded backoff and stops gracefully when requested. Failed reads cannot advance the simulated order book. Book timestamps, closed candles, native admission and funding checks retain their original requirements. On exhaustion, the protection event stores a sanitized cause code alongside the previous reason. The JSON payload change uses the existing append-only journal.

## Verify Gate

| Command | Exit | Result |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_paper_trial.py python/apps/quant-engine/tests/test_research_model_paper.py` | 0 | Ten tests passed. Added coverage for recovery after five failed reads, retry exhaustion, cancellation, sanitized failure evidence and preservation of native funding scenarios. |
| `pnpm run python:test` | 0 | 721 passed and one opt-in Host process test skipped. |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Passed after explicitly typing the new protected-event payload mapping. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python -u -` using `BybitPaperMarket.sample()` | 0 | Four validated public Testnet readings after the second terminal. |
| Sandbox launcher via `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 uv run --project python --locked python -u -` and `quant-engine-research paper-status` | Live | The read-only SQLite backup passed quick check, preserved the source file hash, held zero approval rows and revalidated the exact training artifact. The independent 45-observation trial started at 11:18 UTC. PID 95511 and its SQLite journal confirmed two samples by 11:28 UTC. |

The previous two trials remain sealed in their own directories. The new archive is `python/apps/quant-engine/dist/research/model-paper-btcusdt-forward-recovery-20261123`. The first forecast can resolve after 16:00 UTC, when the expected public funding settlement also occurs. Estimated finish is 18:38 UTC, with additional time possible if the bounded retries are needed. Terminal evidence and funding remain pending.

On 2026-11-24 Singapore time, a read-only query of `research_paper_events` found the 16:00 UTC funding settlement. The simulator posted a cash adjustment of −1.24150906 USDT using the preceding Bybit Testnet one-minute mark close. The launched process was still recording with 32 of 45 observations. Terminal model evidence and final forecast metrics remain pending.

## Sealed forward trial

The recovery session ran from 2026-11-23 11:18:08 to 18:43:51 UTC, exited 0, and sealed 45 observations. Eight hourly forecasts were recorded. Three had resolved by shutdown and five were still open. The sealed report recorded 3 native sandbox fills, final simulated equity of 9,999.2386257 USDT from 10,000 USDT, a −0.007613743% net return, and 0.024434743% maximum drawdown. On the three resolved labels, the frozen model's MAE was 87.7369 bps and the training-mean baseline's MAE was 85.9302 bps. The approval ledger remained empty.

`python3 python/apps/quant-engine/dist/research/model-paper-btcusdt-forward-recovery-20261123/verify-forward.py` exited 0. It recomputed the journal digest, checked forecast cutoffs and label opens, joined every fill to its native receipt and admission decision, and reproduced the exact funding charge from unsigned Bybit Testnet funding and mark-price history. The paper evidence digest is `e340a307bb846450258ca4b0e487cf86897ec2597106362cc94f156aab41abc2`. The registered model evidence digest is `cc4b17dfcfa6631feff634a34fc4b3e8cf51f3b9b7cc21fb1af62db706eefe73`. Completed evidence measures this trial and the resolved forecast subset. Promotion and broader model validation remain open.
