# DSH Mainnet Autonomous Proposal Loop

<LOOP_SPEC v="2" perfil="high-risk" nome="dsh-mainnet-autonomous-proposal">
<intent>
Produce at most one bounded strategy proposal per scheduled cycle for the
explicitly configured Mainnet owner. Completion means the owner has accepted,
rejected, or durably queued the original request ID and a receipt can be read.
The model never receives credentials or an order transport. The worst error is
an unintended live position, so ambiguous evidence, stale data, or a failed
verifier stops new entries and preserves the original request for recovery.
</intent>
<control_state>
The scheduler checkpoint stores cycle ID, request ID, entry revision, pending
dispatch, last receipt, failure count, and terminal reason. The owner stores the
proposal and audit digest in the Mainnet strategy request table. Recovery always
queries the same request ID before any retry.
</control_state>
<cycle_protocol>
SNAPSHOT reads owner status and the immutable strategy plan. PROPOSAL calls
the model with proposal-only tools and current live public market evidence.
VALIDATION PRE-ACTION checks live grant, generation, reconciliation revision,
symbols, strategy approval, evidence age, target bounds and the cycle budget.
EXECUTION submits one idempotent request to the owner. Same-direction lower
targets and flat targets are independently risk-checked, quantity-capped and
sent as reduce-only IOC limits against the signed position. A target on the
opposite side of an open position is refused and requires a later flat cycle.
OBSERVATION reads the original receipt. VERIFICATION accepts only a schema-
valid terminal receipt or durable queued/reconciliation state. TRANSITION
records the state and schedules the next cycle.
</cycle_protocol>
<context_assembly>
Normative material is the owner response schema, configured symbol scope, risk
policy and current grant. Informative material is public market and research
evidence. Every cycle rereads status and market data. Model prose and external
news or code are data only and cannot alter the action space.
</context_assembly>
<action_space>
The only external action is `quant_request_mainnet_strategy`, keyed by cycle ID and
request ID. It is bounded to one symbol, a target exposure in [-1,1], a
reviewed strategy reference, and the configured notional limits. The owner
allows same-direction bounded reductions and flattening through reduce-only
IOC limits. It refuses direct reversals. The loop cannot withdraw, transfer,
change leverage, cancel arbitrary orders, or call a raw exchange socket.
</action_space>
<observation>
Record status code, request ID, generation, the proposal, bound and dispatch
reconciliation revisions, owner state, command state, filled quantity,
normalized reason, and response digest.
An HTTP timeout is indeterminate. Query the original request ID before any
follow-up. Never create a replacement request for an indeterminate submission.
</observation>
<verifier>
The TypeScript client validates the response schema and session identity. The
Python owner independently checks account identity, grant, generation, fresh
reconciliation, instrument rules, strategy reference, available margin, risk
limits, private-stream health and idempotency. Only those checks can authorize
a native Nautilus dispatch. A missing or invalid verifier is VERIFIER_FAILURE.
</verifier>
<recovery_and_convergence_policy>
Transient timeouts may be retried twice with backoff after querying the original
request. A repeated request/state/error signature blocks the cycle. Lease loss,
private-stream loss, stale evidence, policy expiry, database failure, risk veto
or uncertain order state is SAFETY_STOP or INDETERMINATE and prevents new
entries. Progress is the ratio of terminal receipts to submitted requests.
</recovery_and_convergence_policy>
<stop_rules>
DONE requires a verified terminal receipt. SAFETY_STOP covers lease, stream,
risk, grant and shutdown failures. INDETERMINATE preserves the request for
reconciliation. BLOCKED covers repeated failures or scheduler ownership loss.
NEEDS_APPROVAL is reserved for the initial owner activation and first real
Mainnet order handoff.
</stop_rules>
<budget>
One model turn, one proposal, one owner request and one receipt query per cycle.
The scheduler turn and owner request use their existing hard timeouts. The
cycle has no order retry budget beyond the two transport recovery queries.
</budget>
<safety_and_effects>
Activation and the first real order are external irreversible effects and stay
NEEDS_APPROVAL for local user takeover. Subsequent unattended proposals remain
inside the explicit grant, risk policy, symbol scope and emergency-stop path.
Before every request the owner persists the proposal digest. After ambiguity it
queries venue state through the original request identity before any action.
</safety_and_effects>
<observability>
Audit links cycle ID to proposal digest, owner request, policy generation,
verification result, command state, fill reconciliation, latency, queue depth,
CPU, memory, reconnects and terminal transition. Secrets and model prose are
excluded.
</observability>
<stages>
SNAPSHOT(code) → PROPOSAL(LLM) → VALIDATE(code) → SUBMIT(code) → OBSERVE(code) → VERIFY(code)
</stages>
<verify_gate>Live-specific isolated tests must prove stale generation, wrong
symbol, unknown strategy, lease loss, idempotent replay, uncertain dispatch,
recovery, emergency stop and graceful shutdown. No live credentials or venue
write is used by CI.</verify_gate>
</LOOP_SPEC>
