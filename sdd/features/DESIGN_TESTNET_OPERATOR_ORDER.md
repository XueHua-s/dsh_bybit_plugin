# Operator-authorized Testnet order

Date 2026-11-23. The current worker can connect a real Nautilus Testnet node
and reconcile an account. The signed preflight, deterministic risk source and
durable handoff are still disconnected from the packaged command. This is drift
from the execution authority and recovery requirements in AT-012, AT-014,
AT-015, AT-016 and AT-021 of the Bybit AI Quant Define.

The process launcher can optionally provide one immutable Testnet limit order,
its explicit account/session/profile scope, expiry and its trusted risk policy
through a separate inherited pipe. The existing credential pipe carries only
credential material. The worker has no listener. A launcher can start it
without order authority, as before. The new command is immediate-or-cancel
(IOC) because the operator acceptance path does not yet own resting-order
cancellation. Carry that fact in the canonical intent. Preserve the existing
canonical form for ordinary orders so historical fingerprints still validate.

The worker waits for a healthy, drained private stream and connected native
node. It requires the signed account, permission and instrument preflight and
one current complete signed reconciliation revision with a loss checkpoint.
Load risk references off the owner loop, recheck the private generation and
reconcile again. Verify signed and native instrument rules agree. The owner
temporarily activates only the current generation/revision, evaluates the
existing admissibility policy, reserves the order and invokes the native
one-shot handoff. Protect the account again before yielding the loop. Stop,
changed generation and expiry prevent dispatch. A supplied request ID already
in the ledger is observational. A payload conflict is refused. After an
ambiguous handoff the worker continues to reconcile the original client ID
without another submit. Public status reports the durable command state
separately from the local handoff and native acceptance metric.

Manifest covers the operator frame/owner-loop composition, packaged worker,
native runtime forwarding, canonical command and mapper, CLI sandbox
regressions, bilingual README, runbook and build evidence. Keep launcher
authorization distinct from account credentials and from future AI proposals.
Mainnet, explicit resting-order cancellation, automatic AI/Host activation
and live Testnet venue acceptance retain their separate gates.

[Bybit key information](https://bybit-exchange.github.io/docs/v5/user/apikey-info),
[Testnet WebSocket endpoints](https://bybit-exchange.github.io/docs/v5/ws/connect)
and [NautilusTrader Bybit integration](https://nautilustrader.io/docs/latest/integrations/bybit/).
