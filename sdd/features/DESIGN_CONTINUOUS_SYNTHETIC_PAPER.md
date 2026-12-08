# Continuous synthetic paper market

Phase 7 requires a paper session to continue across multiple decision windows. The built-in Python fixture currently publishes one quote and one evidence digest at bootstrap. Both expire after 60 seconds. The registered instrument and independently reconciled account should stay with the same native worker while the built-in synthetic source advances prices and closes.

## Publication contract

- Keep a single active immutable bundle per built-in paper session. The existing Python owner loop alone advances it. Generate bounded candle history and a finite, price-aligned quote from a deterministic synthetic series and the server clock. Startup after an idle period can initialize the worker with the current generated quote.
- Publish only after the native worker confirms the exact quote timestamp, prices, and sizes under the same owner lock that admits orders. Reuse the ingestion and risk-mark paths to handle fills triggered by later quotes. Uncertain market advancement fences the session.
- Every published quote gets its own digest and unchanged freshness limit. The final admission fence compares the selected fixture depth to the native symbol quote under the owner lock. Superseded proposals fail closed without making the session unhealthy. Externally injected static registries retain their existing behavior.
- Existing request IDs resolve against their original durable identities before checking the current market digest. Exact replay returns the previous result and changed payloads conflict. A new request referencing a retired digest cannot dispatch. GET observation continues to have no execution effects.
- The first rollover process probe reached the new quote but rejected a zero-target close before admission. The canonical Python decision encoding treats exposure as a float, including integral values. The Host must hash the normalized exposure the same way while preserving existing Python digest validation and durable request identities.

## Verify gate

Exercise publication past the startup fixture lifetime, stable native identity, stale-request fencing, current-snapshot admission, and original receipt replay across refresh. Verify the normal process gates, including independent risk controls and recovery, and rerun the isolated DSH paper model suite. Clock-controlled coverage exercises market ticks and decision ordering without extending the production freshness limit. Timing of the model's choice and real exchange behavior remain separate acceptance areas.
