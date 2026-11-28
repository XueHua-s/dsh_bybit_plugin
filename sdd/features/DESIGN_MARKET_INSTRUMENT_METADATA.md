# Durable public instrument specifications

Original §§11, 19 and 25 require usable exchange instrument metadata and persistence. The current catalogue reads venue specifications for display and the market store keeps ticker projections. Add a durable observation path for the market engine's configured symbols in Testnet spot and USDT-margined perpetual markets. [Bybit instruments](https://bybit-exchange.github.io/docs/v5/market/instrument)

- The authenticated instrument endpoint resolves only a configured symbol and one explicit category. The observer refreshes through the existing fixed, credential-free Bybit GET transport. It parses only identity, venue status, precision, order limits and funding cadence. It treats spot base and quote precision and minimum quote amount separately from derivative quantity and funding rules.
- Alembic `0028_market_instrument_metadata` adds a revision history to the existing market database. Identical normalized specs extend their latest observed time. Each actual change creates a new revision, including a return to earlier rules. A transaction serializes writers, ignores older observations, and refuses contradictory observations at the same timestamp. A checksum covers scope and spec. History guards protect retained observations and a populated table refuses downgrade.
- The observer refreshes on authenticated demand after a five-minute freshness period. Failure retains the last valid record with an explicit stale state and a bounded retry delay. Read calls never grant execution authority. The engine remains usable with an earlier market schema and reports the metadata endpoint unavailable until migration.
- `quant_get_instrument_metadata` uses the generated SDK and existing market capability. The separate account and execution owners continue to verify their own current instrument and account evidence. Both readmes and the engine runbook describe the operational scope and migration.

| Location | Responsibility |
| --- | --- |
| `quant-data` migration, `models`, `market_store`, `market_instrument_store` | Retain and validate time-ordered specifications in SQLite and PostgreSQL |
| `quant-engine` public decoder, metadata API, app and bootstrap | Bound the Testnet read, freshness and startup integration |
| Market OpenAPI, SDK and DSH engine tool | Preserve scope, decimal values, source state and research-only authority |
| Targeted tests, CI, runbooks and build report | Exercise changed and failed reads, wrong category, restart, a real market capture, and guarded migration |
