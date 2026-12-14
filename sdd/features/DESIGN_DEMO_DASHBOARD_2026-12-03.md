# Demo account risk, records and scoped stop

The frozen [review](../reports/DEMO_DASHBOARD_REVIEW_2026-12-03.md) records a routing defect: Demo risk reads internal paper and prepares an internal-paper stop draft. Demo recent fills and venue history are hidden. This implements the original §18 account panel requirements and AT-016/AT-028 without granting authority from observation.

The existing account environment selects the default risk owner. Internal paper remains an explicit separate selection, requested as `environment=internal_paper`; invalid or another account environment is rejected. Failure never changes the owner. The response identifies both selected and account environments. Generated SDK validation binds every Demo risk/history/book response to its environment and configured session; clock, history window/page and receipt checks stay in the SDK.

Python owns `/api/v1/demo/risk`, `/api/v1/demo/venue-history`, bounded reconciled `recent_fills`, and optional `DemoOwnerStatus.entry_control`. Shared native risk/history shapes add Demo. A missing/null control status is unknown, not permission. Demo control uses a separate `demoEntryControlSocket`, same Demo origin/session and existing canonical broker protocol. Observation and control paths must differ; a control path without complete observation scope is invalid configuration. The provider never exports a token to Client or model.

Only `freeze` and `stop` are supported by `DemoEntryRequest`/`DemoEntryReceipt`. The tool derives a durable idempotent ID from its actual DSH call identity and requests the existing `allowed-once` approval. It then uses the separately configured control provider. The browser only prepares an environment-specific draft. Demo does not fall back to paper, Testnet or Mainnet. No resume, position exit, order admission or generic order writer is added.

The risk panel distinguishes an unavailable observation, a read-only connection with Demo control unset, and independently configured/confirmed Demo control. Cancellation requires the owner's separate scope; absent/unknown cancellation means pending orders may remain. Show managed pending, outside native scope, other-order unknowns and the last cancellation outcome without claiming cancellation succeeded. Existing internal-paper controls and references remain available through explicit selection.

The exchange panel displays Demo fills with the existing reconciliation freshness policy and shares the bounded history UI. Missing fills mean unavailable; an explicit empty list means verified empty. History filters freeze the time window while paging; changing a filter, closing or changing environment aborts outstanding work. No fresh market mark means unknown valuation, not zero exposure.

## Scope and validation

Files: `packages/ts/quant-api-client/src/{demo,demo-control,native-risk,venue-history,validation,research-contract,index}.ts`, generated OpenAPI/SDK outputs once Python declares the source frozen; `apps/dsh-plugin/src/{lib/engine-demo,lib/trading-approval,host-tools-trading,host-risk-panel,risk-panel-contract,client-risk,client-risk-strings,host-venue-history-panel,client-venue-history,client-exchange-book}.ts`; plugin configuration/use documentation and focused SDK/Host/React tests. Python, versions, locks, SBOM, release and actual user deployment belong to other owners. No new runtime LLM prompt is introduced; the environment-specific navigation draft remains a non-executing user draft.

Use offline fixtures for wrong environment/session, malformed/late/future evidence, timeout/abort, unknown control and cancellation, one-time approval rejection/cancellation, durable IDs, pagination and no-price states. Exercise actual registered Host routes/tools and bilingual React rendering, preserving other environments and paper. Regenerate schemas only after Python's final assertion signal; run SDK build/tests, plugin strict types, targeted Host/Client tests and build. Record real commands/exits and unresolved private-account/installed-UI checks in the build report. No private account or order is used by automated acceptance.

## Complexity decision

Baseline diagnostic: 6.25/10 (five of eight design diagnostics). Failed rows: environment policy leaks into multiple UI branches; a control implementation cannot grow without exceeding the existing 500-line module; the Demo observer does not document the observation/control boundary. Centralize environment/response knowledge in the owner SDK and Host bridge, extract the existing approval/caller identity boundary as one shared deep module, and document the Demo scope. Target eight of eight; final score and actual design-effort fraction remain unmeasured until review. No parallel control framework or duplicated wire DTO is introduced.

The Demo-specific approval admission lives in `apps/dsh-plugin/src/lib/demo-entry-control.ts`, separate from transport provisioning and shared approval identity. This keeps the trading registration below its 500-line ceiling and hides the Demo configuration/status/approval conjunction from registration and UI code.

## Compatibility correction after first contract freeze

Independent acceptance used the exact old 1.5.2 observer against the new owner and reproduced strict-schema rejection of an unsolicited `entry_control` field. The default `/api/v1/demo/status` must retain its exact prior shape. New SDK reads explicitly opt in with `include_entry_control=true`; older owners ignore this query and still yield a readable legacy status with unknown control. The coordinator approved a second source export/generation after the corrected dual-shape Python tests. No validator is relaxed and missing control metadata never grants control.
