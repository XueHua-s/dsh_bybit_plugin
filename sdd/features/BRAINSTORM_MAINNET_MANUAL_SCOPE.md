# Manual approval within an existing observation session

## Drift

The owner and operator policy both require exact equality with the observed symbols. An operator can review a single instrument while retaining a broader reconciliation scope. Changing the observed set changes the persisted account fingerprint and fails on restart. Adding symbols to the policy would increase the operator's authority.

## Decision

Keep the ledger, account identity and observation set. Provide an explicit single-symbol manual approval binding at owner startup. The policy must exactly match that binding. Exclude order and proposal sockets and strategy rosters in this mode. Leave existing launches unchanged.
