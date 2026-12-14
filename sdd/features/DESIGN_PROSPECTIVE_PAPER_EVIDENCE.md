# Prospective internal-paper strategy evidence

2026-11-23. [Define](DEFINE_BYBIT_AI_QUANT.md) AT-024 through AT-026
require paper evidence after historical validation and ahead of promotion.
The existing Internal Paper service is a static synthetic fixture. It
exercises Nautilus and risk admission but cannot substantiate prospective
performance for the strategy and historical evaluation in the research ledger.

## Decisions

- Start a bounded research-only trial from a recorded evaluation digest with
  qualified historical receipts and the installed built-in implementation.
  Require a new Internal Paper session and observe market data after the trial
  starts. Read public Bybit Testnet instruments, closed-hour candles, top of
  book and funding information through an unauthenticated GET-only source.
  Match symbol, increments and timestamps and reject stale or duplicate book
  observations. Read the first execution quote after the native worker is
  ready. Bind each sample to its candle digest and delivered quote and archive
  each distinct candle window.
- Use the existing spawned Nautilus Sandbox, paper admission and durable order
  ledger. Feed fresh public snapshots through the owner's serialization lock.
  Target the installed strategy's signed default signal within the paper risk
  policy. Cancel and reconcile any resting remainder before the next market
  update. The trial emits no exchange operation. The legacy synthetic HTTP
  service does not acquire a public feed or any new mutation route.
- Use independent process clocks and request identities for start, decisions
  and order outcomes. Keep immutable trial start and sample evidence alongside
  the paper order ledger. Derive fill count, equity return and drawdown from the
  reconciled paper states. Seal the new evaluation digest and trial completion
  in one transaction after the native worker cleans up. Stop, stale data,
  protection or a dirty exit preserves observed evidence without certifying a
  passing trial. An interrupted native session is never replayed on restart.
- Bound a passing trial by the public funding settlement boundary. Current
  Internal Paper accounts reconcile native cash and commissions but do not
  apply funding transfers. The trial stops at a funding change to avoid
  recording an unfunded paper result as qualified. Duration, public book
  evidence and actual simulated fill count stay reviewable. The independent
  scoped Testnet approval and execution grants still apply afterward.

## Files and verification

| Files | Responsibility |
| --- | --- |
| `quant_execution/bybit_paper_market.py`, `bybit_http_provider.py` | Validate public Bybit instrument, closed candles, funding and top-of-book observations |
| `quant_engine/paper_admission.py`, `paper_observations.py`, `paper_context.py` | Receive a trusted newer quote under the native lock, track depth and settle orders while retaining existing paper HTTP behavior |
| `quant_data/paper_trial_store.py`, `models.py`, `research_ledger.py`, Alembic `0011_paper_trial_evidence` and migration tests | Retain and seal prospective samples with the derived evaluation digest |
| `quant_engine/research_evaluation.py`, `research_paper_trial.py`, `research_cli.py`, strategy snapshot conversion | Bind the candidate, run a bounded independent trial and read its receipt |
| Public market and research trial tests, Testnet and research runbooks, bilingual README, Build report and architecture audit | Exercise recorded timestamps, native dry-run fills, interrupted and invalid trial paths, sealed results and retained approval gates |

Use forecast-free synthetic fixtures for deterministic CI and run a separate
prospective smoke with public Testnet data. Keep synthetic fixtures and smoke
research sessions out of deployable rosters. [Bybit orderbook](https://bybit-exchange.github.io/docs/v5/market/orderbook) · [Bybit tickers](https://bybit-exchange.github.io/docs/v5/market/tickers)
