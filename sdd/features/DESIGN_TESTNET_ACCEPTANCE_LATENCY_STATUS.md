# Testnet order acceptance latency in status

The native owner already measures the elapsed monotonic time from
Nautilus submission to the matching OrderAccepted event. Its operator
heartbeat exposes this measurement, while the authenticated OpenAPI
status and DSH dashboard omit it.

Expose the existing per-node `native_acceptance_latency_ms` in the
authenticated Testnet status response. Validate it as finite and
nonnegative. Preserve null when this node has observed no acceptance,
including after native recovery. The field is optional so the updated
SDK can still read earlier services. The dashboard displays the latest
measurement when present. The existing owner keeps responsibility for
sampling, preserving the current credential and execution boundaries.

Regenerate the checked-in OpenAPI and SDK. Test the measured value in
the real process sandbox and through the built DSH Host bridge. Test
the missing value on the unmeasured or restarted node.
