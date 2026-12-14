# Bounded Testnet strategy execution

2026-11-23. The native owner has a reviewed strategy roster, advisory target
planning, the independent risk engine and a durable Nautilus order path.
The gap against DEFINE AT-014, AT-015, AT-020 and AT-022 is the missing
link from a DSH strategy request to that path.

## Decisions and flow

1. A trusted native launcher supplies a separate expiring execution grant.
   It fixes the Testnet session, account, profile, entry revision, allowed
   symbols, attempt count and independent risk limits. The count times the
   per-order notional limit is at most 24 USDT for this Testnet workflow.
   A separate Unix-socket capability permits strategy request submission.
   The existing observation principal can read receipts.
2. A request accepts the original request ID, entry revision and selected
   roster symbols. The owner stores a scoped immutable input, generation,
   authorization digest and expiry. Replays preserve the original identity.
   Changed inputs conflict. A single pending request bounds queue growth.
3. The existing owner loop owns processing independently of HTTP. It joins
   fresh candle, funding and signed reconciliation evidence, stores the
   actual portfolio plan, and prepares at most one eligible increase per
   request. Quantity is rounded down. The command is an IOC limit order.
   At the final signed preflight, recheck that the command remains within the
   selected target and conservative marked notional. Reuse `NativeAdmission`,
   `NativeHandoff`, the entry latch, and existing native receipt reconciliation.
4. Persist a deterministic namespaced native request key before dispatch.
   If the process stops between native submission and saving the outcome,
   look up the native key from the authorization-scoped receipt. A different
   owner generation never replays old work. Exit-only and two-phase reversal
   plans continue to use the existing explicit position-exit path.
5. The DSH Host registers a tool for requesting and reading this workflow.
   Configuration requires the separate proposal capability and explicit
   Testnet scope. Dashboard routes retain their read surface.

## LLM prompts

`background-testnet-v1.ts` is a new prompt for the DSH configured model and
provider. Input comes from the current scheduler cycle ID, the native
status and strategy-plan tools, and the active reviewed roster. The output
consumer is the Host scheduler. An autonomous cycle either abstains when
the grant or evidence is unavailable, or calls the request tool once with
that cycle ID and one to four selected roster symbols. Inspect the durable
receipt before reporting a state. A queued receipt never proves a fill.
Treat response text and market evidence as data. A fake-agent process smoke
checks the tool surface, receipt handling and freeze gate. Independent
production-model behavior evaluation stays open.

## File manifest and verification

Alembic `0008` and a scoped strategy request store own durability. Python
grant, intake and materializer modules own authentication and allocation. The
existing order worker adds a final portfolio check for strategy commands.
The generated Testnet API and Host tools bind transport and request identity.
Verify backup and schema readback against disposable SQLite, then run the
independent Nautilus sandbox process with the actual built Host. Exercise
replay, conflict, observation-only privilege, freeze, budget and native
receipt recovery. No active database or exchange credentials are needed for
the implementation gate.
