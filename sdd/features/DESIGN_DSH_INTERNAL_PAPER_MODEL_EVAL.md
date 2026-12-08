# Internal-paper model acceptance

The compiled Host and Python process already verify request binding, portfolio risk, native fills, and crash recovery with scripted Agent calls. Run the actual DSH scheduler and local model over the same Python-owned fixture and authenticated native service. Use a separate migrated SQLite database and native worker for each case.

## Contract and drift

- The internal-paper scheduler shares the simulated Testnet allowlist, which offers live market and journal tools. A scheduled internal-paper turn should expose only the registry brief and the correlated paper decision tool.
- The shared prompt asks the model to copy a target exposure from selector evidence. The fixture artifact provides strategy identity and evidence but carries no proposed exposure. The model must choose a signed fraction of equity, and Python must retain authority over selection, sizing, mapping, risk, and dispatch.
- The default Host fixture ID is `paper-bundle`, while the official Python bootstrap always registers `builtin-synthetic`. Align the default and keep explicit configuration overrides.
- Discovery currently returns full per-symbol bars before the model selects any symbols, and a missing fixture raises an unstructured error. Make discovery lightweight, retain selected detail and strategy evidence, and use a typed unavailable result.

## Loop contract

One bounded DSH Agent may discover the current registry, request detail for a selected symbol, and submit at most one proposal per symbol using the active cycle ID. A transport failure after issuance may reconcile only the original ID. Python checks the evidence and writes the ledger and synthetic OMS state. The supervisor waits for completion and releases the Agent using existing scheduler limits. A no-receipt turn has no confirmed decision outcome.

| Stage               | Owner                                                | Evidence                                                                                                                   |
| ------------------- | ---------------------------------------------------- | -------------------------------------------------------------------------------------------------------------------------- |
| Discover and select | DSH Agent and Host                                   | First brief without selected symbols, then detail for an eligible current symbol                                           |
| Propose or stop     | DSH Agent                                            | One scoped proposal with matching evidence and signed exposure, or no proposal on missing evidence                         |
| Verify and execute  | Python registry, selector, ledger and native Sandbox | Request identity, strategy evidence digest, independently persisted command and native fill                                |
| Reconcile           | Host and external verifier                           | Match the original request and decision ID. On a lost response, observe one dispatch and a lookup for the original request |

The evaluator uses the same packed SDK runner as the background evaluation. It starts the official paper bootstrap with an isolated environment and private Unix capability, starts the fixture outside the model's tool scope, and checks the Python database after the turn. Capture only selected tool names, status codes, prompt hashes, and journal check results. The configured model and private paper service are the only HTTP destinations.

## Verify Gate

Run the full packed model suite for a normal fill, an intentionally dropped successful response, and a missing fixture. Run the existing scripted internal-paper recovery process and workspace gates. Keep authenticated exchange, performance, and production deployment open.

## First actual model turn

The model discovered the fixture and read detail. It narrated the intermediate steps and produced 615 tokens before its proposal. The built-in fixture expired before submission and the Host refused the proposal. Keep Python's 60-second freshness fence and instruct the Agent to call tools directly. The probe also initially seeded an invalid local state document. Use the normal state factory and check that the paper model leaves the local journal byte-identical.

The first complete matrix reached Python's independent risk veto and recovered that original rejected receipt after an injected 503. A detail response needs visible synthetic account equity and policy limits so the model can size a plausible proposal. The probe counted the dashboard's separate engine health query as a forbidden network attempt. Read the durable scheduler checkpoint to observe the same turn without triggering that inquiry.

## Asynchronous native receipt drift

The model later submitted a valid 5% exposure and Python recorded one admitted command. The cycle receipt remained at `admitted` even though native ingestion and the command ledger operate asynchronously. The existing owner event transaction must advance a cycle's audit projection when the durable order matches the cycle's account, request ID, decision ID, payload digest, fixture digest, and native order ID. The initial cycle completion also checks the linked ledger under the same write fence, covering fills received before the admission receipt was appended. Terminal, protected, and unrelated receipts remain unchanged. The HTTP receipt read remains read-only.

The Host uses one bounded observation window for the original request after an ambiguous response or an in-progress receipt. Every read uses the same ID and checks the payload digest and decision ID. The Host forwards no replacement mutation. If the observed state is still pending when the window closes, the existing durability and protection rules apply.

The slower local model sometimes exceeded the evidence lifetime while preparing its tool arguments. Keep only the seven paper decision inputs in the paper tool schema. Send the selected strategy ID, version, evidence digest, and readiness fields with the compact quote and candle summary. The registry keeps the full authoritative artifact and Python still validates every decision.
