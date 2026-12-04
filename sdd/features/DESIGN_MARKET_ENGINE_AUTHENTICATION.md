# Authentication for the independent market and research engine

AT-010 and the original API contract require authenticated loopback access. The current market application accepts direct requests to every route, including archive analysis and retained research writes. The DSH connection authenticates the browser-to-Host hop. Direct clients can reach the second hop without that connection.

Require a process-private observe capability on the independent HTTP listener. The launcher binds its loopback port before starting the existing same-user broker. Use a market-specific frame environment and fixed session so other owner sockets cannot supply authority. The API checks the exact Host, Origin and bearer before the body reader. The OpenAPI contract describes the authentication scheme and denial responses for all application routes. Documentation endpoints are exported offline.

The DSH Host needs `engineCapabilitySocket` and retains its current `engineBaseUrl` setting. It resolves the bearer through the private broker for each request. The existing SDK transport handles the header, origin binding, deadlines, redirect refusal and response validation. Profiles with no market socket get an explicit capability-unavailable result. This applies to engine tools and research calls. Other venue owners keep their existing capabilities and configuration.

Keep startup and cleanup in the existing launcher and API lifespan. Store only the nonsecret socket path in the Profile. A fresh process issues a fresh capability. The original implementation refused a preexisting socket. The shared broker now applies the [crash recovery design](DESIGN_CAPABILITY_BROKER_RECOVERY.md).

The file manifest covers the Python market API and launcher, the shared broker and standalone `quant-engine-health` probe, the SDK and Host engine wiring, generated contract and SDK, deployment documentation, and the Python and built Host tests. The diagnostic command reads its capability through the same broker without echoing it, then checks the typed health response. Reuse the shared HTTP capability checks and POSIX broker. The duplicated protocol values are limited to environment and session identifiers across languages. Verify them with the actual Host and Python server.

The design diagnostic scored 8.75 out of 10. Seven checks are met through shared local authentication, bounded request handling, explicit interfaces and the deployment rehearsal. Design effort as a share of total work was unmeasured. Future design reviews can record that allocation when it is tracked for the whole workstream.

Acceptance covers bare and forged headers, all route groups including pre-body checks, local capability delivery, a rejected bind with a live owner, independent Host disposal, graceful cleanup, and an authenticated request to the normal packaged launcher. No runtime LLM prompts or database schema changes are required.
