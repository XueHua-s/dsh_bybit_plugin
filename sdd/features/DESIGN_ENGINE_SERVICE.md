# DESIGN: independent read-only engine service

Date: 2026-11-17. Supplement to the complete BYBIT_AI_QUANT Brainstorm, Define and Design and architecture brief sections 3, 5, 11, 16, 20. Parent task explicitly delegates this implementation; no new mode/permission prompt is required. This slice has no runtime LLM prompts.

## Scope and drift

The existing supervisor/adapter are an in-process foundation, not an independently runnable API. Implement a real FastAPI lifecycle and CLI with required explicit symbols, fixed public linear Testnet transport, read-only endpoints and loopback-only binding. Future account/orders/research/strategy endpoints, heartbeat/orderbook/reconciliation, OTel export and process-manager recovery remain unimplemented. Python services are expressly required by the architecture; the repository TypeScript rule applies to plugin/tooling source, not this Python engine.

## Decisions and boundaries

- MarketWorker hides the adapter plus queue consumer and stores at most one latest ticker per configured symbol. Its health reports failure when the consumer stops; supervisor applies its finite restart budget to the whole composed worker.
- EngineService composes worker generation with EngineSupervisor(factory=...). HTTP never owns or starts a separate trading loop. Lifespan alone starts/stops it.
- Pydantic response models are the only API schema source. Offline OpenAPI export constructs an app without entering lifespan or connecting a socket. SDK generation follows in a separate slice.
- Monitoring samples actual process RSS/CPU (psutil), ingress queue/reconnect facts and per-symbol receive freshness. Readiness requires running supervisor, connected healthy worker and fresh data for every configured symbol. Missing/stale data or restart/failure returns 503. Order latency/rejections/reconciliation stay explicitly unknown/null.
- Default 127.0.0.1; reject every non-loopback bind, since authentication is not implemented. No keys, private exchange APIs, order routes or mainnet switch exist.
- Software-design score target 10/10: the eight diagnostic rows are addressed by small documented interfaces, coherent modules hiding wire/lifecycle/config/measurement decisions, dependency injection and this explicit rationale; independent review must validate the score.

## File manifest

| Path | Action | Acceptance |
|---|---|---|
| python/apps/quant-engine/src/quant_engine/service.py | create | composed worker drains queue, bounded latest state, consumer failure observable, complete cleanup |
| python/apps/quant-engine/src/quant_engine/api.py | create | Pydantic /api/v1/health and /market/{symbol}; unavailable 503; lifecycle owner |
| python/apps/quant-engine/src/quant_engine/monitoring.py | create | real process metrics; health freshness; unknown execution facts |
| python/apps/quant-engine/src/quant_engine/bootstrap.py | create | validated required symbols and loopback CLI; uvicorn and offline schema export |
| python/apps/quant-engine/tests/test_service.py | create | real adapter + injected socket + consumer + lifespan; readiness, failure/restart/shutdown |
| python/apps/quant-engine/pyproject.toml | modify | FastAPI/Pydantic/uvicorn/psutil and scripts |
| python/pyproject.toml, python/uv.lock | modify | httpx dev dependency; one uv workspace |
| python/apps/quant-engine/project.json | modify | uncached serve, deterministic OpenAPI export/check and full-project Python typing (source plus tests) |
| .github/workflows/ci.yml | modify | blocking verify job executes offline OpenAPI consistency check |
| contracts/openapi/quant-engine.v1.json | create | deterministic schema exported offline |
| docs/runbooks/engine-service.md | create | reproducible run/check commands, limitations |
| sdd/reports/BUILD_REPORT_ENGINE_SERVICE.md | create | actual commands, exits and outstanding work |

## Acceptance / verification

1. Mock socket sends a real Bybit ticker into adapter, consumer drains it and HTTP returns it through FastAPI lifespan; no exchange network calls.
2. Missing symbol is 404, not-yet-seen or stale configured ticker is 503; healthy fresh feed yields ready health. CPU/RSS are measured and execution metrics unknown.
3. Consumer failure makes whole worker failed; finite supervisor restart budget eventually produces failed/unready state; shutdown closes socket/tasks and runtime.
4. Offline export and check match the checked-in schema; invalid remote bind and absent symbols are rejected.
5. `uv run --project python --locked ruff check python/apps/quant-engine`, Ruff format check, Pyright and pytest pass; parent executes full `pnpm run verify` and independent review.

## CI integration supplement

Parent authorized this necessary release integration: the blocking verify job runs the existing offline OpenAPI check. Nx engine typecheck covers source and tests, matching the full verification boundary; source-only typing previously missed test errors. Schema generation/check is provided; generated SDK remains a separate unimplemented gate.

## Public WebSocket transport

The clean-environment smoke test inherited the operating system's SOCKS
proxy in the WebSocket library and failed during setup. The same process
could reach the fixed Bybit Testnet public endpoint directly. The public
adapter uses a direct connection to that endpoint, consistent with the
existing private adapter's transport selection. This keeps the subscribed
public feed independent of system proxy behavior and optional SOCKS
dependencies. Verify the real connection, persisted symbols, resource and
queue metrics, and bounded shutdown from the documented CLI.

## Independent ticker and depth freshness

The public engine can report readiness while its configured depth endpoint
returns 503. After the first depth snapshot, continuous ticker traffic keeps
the connection alive even when depth stops. Advancing ticker sequence values
can also keep the connection alive while the exchange timestamp is stale.
These gaps affect the market data validity and recovery requirements in §11
and §20. [Bybit order book lifecycle](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook)

- Market readiness requires a fresh ticker and a usable, two-sided depth
  book for each configured symbol in the current connection. Share the
  depth availability rule with the order book endpoint. The ticker endpoint
  reports freshness for its own symbol and observation.
- Each ticker and depth subscription has its own monotonic inactivity
  deadline. A useful frame advances it based on the remaining lifetime
  from the venue event timestamp. Duplicates and unusable depth cannot
  extend a deadline. A quiet or interrupted depth feed is refreshed by
  reconnecting for a venue snapshot. This also covers quiet Level 50 books
  whose venue only pushes deltas when levels change.
- Exercise stale, missing and one-sided depth, healthy ticker traffic during
  a depth outage, replayed exchange timestamps, current-generation recovery
  and the existing HTTP and OpenTelemetry readiness surfaces. Run a public
  Testnet observation with a controlled depth interruption at the connector.

## Public WebSocket handshake limits

The market reader and the research tape launcher opened sockets without the
existing HTTP cooldown classifier. The library also followed redirects before
the reader could verify the venue. A short connection that sent one valid
ticker reset the reconnect delay. This left the connection limit requirements
in §11 and §21 incomplete for public data. [Bybit WebSocket IP limits](https://bybit-exchange.github.io/docs/v5/rate-limit#websocket-ip-limit)

- Share one Bybit handshake transport across the public market worker,
  passive tape capture and private owner. Keep the fixed destinations,
  connection deadlines, message bounds and heartbeat settings for each
  caller. A redirect yields a bounded failure at the original endpoint.
- Keep an observed HTTP 429 or explicit frequency-ban 403 deadline by
  WebSocket origin within the process. Use valid `Retry-After` values and
  the existing Bybit HTTP floors. Subsequent calls see only a fixed reason
  and the remaining duration. The continuous reader publishes `rate_limited`
  during the wait and uses the later of exchange and local backoff. Shutdown
  interrupts the wait.
- Reset the reader's backoff after a subscription has lasted a heartbeat
  interval and delivered a validated ticker. Cap local jittered backoff before
  applying longer venue delays. Tape capture keeps one continuous window
  and returns the remaining wait on an upgrade limit before publishing.
- Verify HTTP 429 and frequency-ban 403 over loopback through the default
  connector, direct endpoint binding, shared deferral, short connections,
  and clean shutdown. Check public Testnet recovery using a local handshake
  refusal and real Testnet market data. [Bybit error codes](https://bybit-exchange.github.io/docs/v5/error)
