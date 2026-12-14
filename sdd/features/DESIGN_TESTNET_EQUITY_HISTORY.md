# Verified Testnet equity history

Date 2026-11-23. The risk book already binds signed current margin and holdings.
Its loss history still comes from the estimate source. Persist a monitored
performance series with the reconciliation snapshots for a supported USDT
Unified wallet. Separately retain spendable capital and economic wallet equity.
Require a cash and unrealized-PnL equality before accepting a wallet observation.

The signed transaction history read spans the previous accepted wallet time to
the current one. Request the whole Unified log for the interval so asset or
category filters do not conceal unsupported activity. Bound pagination and
normalize cash changes, fees, funding and transfers. Validate unique identities,
time scope, cash-flow arithmetic and the cash balance chain across the two
wallet observations. Recheck the preceding covered interval on each read and
withhold the next checkpoint if its transaction fingerprint changes. This can
detect later-posted offsetting entries that cash balances alone miss. Only
proven transfers adjust the performance series.
Unsupported or incomplete windows withhold loss evidence while the independent
order and position reconciliation remains usable.

Start the observed series at the first verified wallet. Carry its adjusted
equity and high-water mark across process generations. Use the last covered
observation before a UTC day change as the new daily reference if it is within
60 seconds of the next observation. Retain the prior reference when rollover
coverage is uncertain. The observed series cannot backfill equity marks from
before the first observation. The daily gate uses equity change including
realized and unrealized PnL after removing verified transfers. The drawdown
gate uses an absolute transfer-adjusted index and its positive high-water mark.

Store the evidence and derived checkpoint with the immutable reconciliation
receipt. Existing SQLite migrations and historical wallet payloads remain
readable. Recompute derived fields inside the account's write fence. Require
the recorded loss evidence for native admission. Existing offline and paper
risk callers retain their original equity calculations.

Manifest covers wallet facts, the bounded Testnet history reader, the signed
report provider, reconciliation and risk integration, tests, and the build
receipt. Verify finance arithmetic, pagination and scope, missing coverage,
transfers around rollover, and restart continuity on an isolated SQLite copy.
[Bybit wallet balance](https://bybit-exchange.github.io/docs/v5/account/wallet-balance)
and [Unified transaction log](https://bybit-exchange.github.io/docs/v5/account/transaction-log).
