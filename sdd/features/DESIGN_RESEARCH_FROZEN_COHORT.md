# Point-in-time membership for multi-instrument research

Original §15 requires protection against survivorship bias. The historical
engine verifies closed candles and funding for each individual input. The
existing side-by-side studies had no time-stamped instrument roster or
rule verifying that every originally selected instrument was still in the
study. A result computed against today's catalogue cannot establish an old
cohort's membership.

## Acceptance

- The public Testnet catalogue is paginated to completion and its observed,
  trading USDT-perpetual roster is sealed with the predeclared symbols,
  strategies, costs and split sizes. The first evaluated signal cutoff is
  the first UTC hour following that observation.
- Given the frozen plan, data collection and native replay require the
  full fixed interval and a complete archive for every member. Missing,
  substituted and duplicated members refuse the study. Early and shifted
  windows also refuse it. Closed warm-up candles may precede the snapshot.
- Use the same sealed costs and splits for every symbol and strategy.
  Retain per-instrument Nautilus results and hash provenance. The report
  is eligible for research comparisons within its declared cohort.
- Keep the current public archive file and the historical inputs as
  evidence. The capture timestamp is a local observation of the official
  endpoint. A digest binds the captured bytes. Historical constituent
  data from before this recording remains a separate evidence problem.

## Implementation

- Reuse the validated complete catalogue from `InstrumentCatalog` and
  atomic evidence publication from `research_files.py`. Keep the frozen
  plan format within the research CLI.
  [Bybit instrument metadata](https://bybit-exchange.github.io/docs/v5/market/instrument)
- Extract the existing public candle and funding archive serializer
  from pair capture so the two paths use identical native input rules.
  Validate the whole cohort before starting Nautilus. A member whose
  required data or contract rules are unavailable prevents a comparative
  result for the entire cohort.
- Add commands to freeze the catalogue, collect the exact planned
  periods when they close, and run the sealed comparison offline.
  Focus regressions on pre-observation replay, stale or partial
  catalogue pagination, a missing member and unchanged per-symbol
  native replay semantics.
