# Funding settlement in prospective paper trials

AT-024 through AT-026 require retained paper evidence and valid execution
costs. The existing trial deliberately fences itself to one funding period.
That leaves a gap when a candidate carries a position across settlement.
[Define](DEFINE_BYBIT_AI_QUANT.md) · [Prior design](DESIGN_PROSPECTIVE_PAPER_EVIDENCE.md)

## Accounting and timing

- Keep the contract funding interval fixed for a trial. At an observed
  scheduled rollover, fetch the exact settled rate from public Testnet
  history and the close of the one-minute mark candle ending at settlement.
  Record that candle as the valuation source. Its close is a public proxy
  for the exchange's per-position settlement mark. Predicted ticker rates
  continue to inform order risk. A missing exact record, unexpected change
  in funding schedule or ambiguous observation stops the trial.
- Apply the signed funding cash flow for the carried position before
  evaluating the next quote. Inspect native and durable positions and cash
  with no resting order or reservation. Let the pinned native simulation
  adjust its own USDT wallet. Verify native total cash, free cash and stable
  position. Then commit the cash movement and immutable funding event in
  one SQLite transaction under the same owner's lock. Keep funding cash
  separate from order commission and trading P&L. Any mismatch protects
  the session. An interrupted session cannot dispatch again under the same
  identity.
- Include funding events in the sealed evidence digest. Count market
  observations independently of funding events and retain compatibility
  with completed journals from revision 0011. The append-only journal
  already accepts this event type and requires no new schema revision.

## Files and checks

| Files | Responsibility |
| --- | --- |
| `quant_data/admission_contracts.py`, `paper_trial_store.py` | Typed settlement math, owner scope, atomic funding journal and balance change |
| `quant_execution/bybit_paper_market.py`, `bybit_http_provider.py` | Exact settled funding and bounded public mark-price reads |
| `quant_execution/paper_native.py`, `paper_runtime.py`, `paper_worker.py`, `paper_sandbox.py` | Private funding command and native Sandbox wallet change |
| `quant_engine/paper_admission.py`, `paper_observations.py`, `research_paper_trial.py` | Reconcile funding before the first post-settlement order and seal funded trial metrics |
| Funding, paper research and legacy process tests, runbooks, bilingual README and Build report | Verify both signs, missing/duplicate settlement, balance agreement, legacy receipts and public source wiring |

Verify a funded trial through the spawned Nautilus worker under a controlled
rollover clock. Query a completed public Testnet settlement separately. A
live trial across a real funding time requires observations before and
after that time.
[Funding fee formula](https://www.bybit.com/en/help-center/article/Funding-fee-calculation) · [Funding history](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [Mark price kline](https://bybit-exchange.github.io/docs/v5/market/mark-kline)
