# Native paper order observation latency

The monitoring requirement includes measured order latency. The current public
market service has no execution authority, so its exchange latency is unknown.
The independent native paper worker does emit real order events for its
synthetic session, but the authenticated paper status currently omits latency.

Measure the monotonic interval from dispatch in the process facade to the
first accepted, filled or rejected event consumed from that worker. Include
the local process transport and event polling delay. A sample is scoped to
one native worker and carries no order identity. Keep outstanding observation
timers bounded by the configured native event capacity. Requests rejected
before native dispatch, missing events and pure cancels do not create a sample.

Manifest: native paper runtime and snapshot, paper admission status and API schema,
generated paper contract and SDK, dashboard status parser and readout,
existing Python and Host process tests, the paper runbook, and the bilingual README. Verify through the deployed paper
CLI and generated-tooling gates. Keep actual Bybit venue latency open until
the live Testnet execution adapter can supply it.

Execute o **SDD Build by RDD**.
