# Public linear Testnet liquidations

## Detected drift and acceptance

Project brief §11 requires public liquidations for applicable products. The current independent market service subscribes to public linear ticker and depth topics. Its existing public connection authenticated neither with Bybit nor with an order authority. A Testnet probe confirmed that Bybit accepted the all-liquidation subscription. No events appeared in that sample.

- Subscribe to `allLiquidation.<symbol>` for each configured linear Testnet symbol. Keep ingestion in the supervised service.
- Only publish a view once the connection acknowledges the subscription. Withhold the view on disconnect. Start a new observation window on reconnect, even if it contains zero events.
- Validate every row of a batch before recording the batch. Return the exchange event timestamp, local receive timestamp, liquidated position side, executed size, and bankruptcy price. Preserve the two decimal values as strings at the HTTP boundary.
- Return the latest 60 received events per symbol, with an explicit flag when older events were evicted. Retain identical-looking rows since the venue supplies no per-event ID or sequence. The boundary reports observed data and the local acknowledgement time.
- Expose the observation through the existing local capability, OpenAPI, generated SDK, and read-only DSH tool. Unknown symbols return 404. A disconnected or unacknowledged subscription returns 503. Assert that subscription silence can produce a successful empty view.

## Implementation decision and manifest

The new `bybit_liquidations.py` owns the wire fields, batch validation, and per-connection buffers. The existing adapter shares its public connection, heartbeat, and recovery. The existing worker and engine expose immutable views. The shared `market_stream_api.py` owns the depth and liquidation HTTP models and routes, keeping `api.py` under its source-line budget. The SDK reuses the existing client, validation, and Host configuration in `packages/ts/quant-api-client` and `apps/dsh-plugin`. Update the generated artifacts, focused Python and Host tests, and bilingual README. This read is ephemeral and introduces no data migration or execution authority.

Use the authenticated market integration tests, Host read test, contract checks, full workspace checks, and a live public Testnet subscription. Live acknowledgement verifies transport; fixture batches verify event semantics until a real public liquidation is observed.

[Bybit all-liquidation topic](https://bybit-exchange.github.io/docs/v5/websocket/public/all-liquidation) · [Bybit subscription acknowledgement](https://bybit-exchange.github.io/docs/v5/ws/connect#understanding-the-subscription-response)
