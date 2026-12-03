# Native tool output contract completion

## Requirement and drift

Original §17 requires explicit tool input/output JSON contracts. At baseline
`ca7d497`, the actual registered `quant_get_market_snapshot` output falls back to
the shared generic object schema, so arbitrary objects validate. The same gap
affects native status/book/liquidation reads, native Testnet projections and the
five paper tools. Existing trades, venue and instrument schemas cover only part
of this registrar. This is an authorized contract correction, not permission to
change a successful response, authority, scheduling, refusal or recovery rule.

## Boundaries and file manifest

- `apps/dsh-plugin/src/host-tools-engine.ts`: declare output for all 11 tools,
  including conditionally registered `quant_request_testnet_strategy`.
- `apps/dsh-plugin/src/host-tools-paper.ts`: declare output for all five tools.
- New `apps/dsh-plugin/src/lib/native-tool-output-schema.ts`: own native Host
  scope, result envelopes and local refusal/uncertain branches.
- New `packages/ts/quant-api-client/src/native-tool-schema.ts` and its public
  export in `src/index.ts`: resolve existing generated engine/paper/Testnet DTO
  schemas without copying fields. Preserve required/optional, null and enums;
  full numerical/string constraints remain in SDK wire validation. No OpenAPI rewrite or
  generated artifact changes are intended.
- Focused SDK/Host tests and small hooks in existing engine/paper tests: compile
  the actual registered output schema, validate returned fixture results, and
  reject arbitrary objects, missing required fields, added fields and wrong
  types/environments. Cover both Testnet observation projections and configured
  strategy submission, paper 202 versus 200 and unknown mutation recovery.

The SDK module hides schema-reference expansion; the Host module hides each
registrar's envelope knowledge. Existing SDK/engine runtime response validation
remains authoritative. The new declarations describe those values and do not
weaken permission checks or convert unknown state to success. A typed dynamic
map is a closed value contract, not an arbitrary object: only its declared value
schema is accepted before it reaches the Host. All fixed DTOs and envelopes
reject additional properties in their DSH declaration.

The official DSH schema subset supports `type`, `oneOf`, `properties`,
`required`, boolean `additionalProperties`, `items`, `enum` and `const`, not
typed dictionaries, `anyOf` or numerical/pattern limits. Nullable generated
branches are disjoint and become `oneOf`. The two existing Health per-symbol
dictionaries (`freshness_seconds`, `exchange_lag_seconds`) are the only dynamic
leaf exception: DSH declares their object shape with `additionalProperties:
true`. The SDK validates each value as number-or-null against generated OpenAPI
before returning a result to the Host, and its bounded-value policy still
applies. This is explicitly not a statically closed dictionary. Other new
dynamic dictionaries fail schema expansion pending review. Neither supported
symbols nor the historical response shape is narrowed to plugin defaults.

## Acceptance and focused reproduction

1. Build the SDK and plugin using the coordinator's normal build window.
2. Run `node apps/dsh-plugin/test/native-tool-contracts.ts`: enumerate actual
   registrar definitions, including configured strategy submission; compile
   each schema; require arbitrary objects/arrays/null to fail; exercise fixture
   successes, local refusals, SDK failures and uncertain recovery.
3. Run `node apps/dsh-plugin/test/engine.ts` and
   `node apps/dsh-plugin/test/paper.ts`: existing normal Host + loopback/Unix
   fixture results must fit their advertised output contracts.
4. Run SDK generation check, focused SDK schema tests, both TS typechecks,
   focused lint/format and diff/500-line checks. Record actual commands and exit
   codes here after execution. Full gates and packaging remain the coordinator's
   responsibility.

No models, real credentials, external account reads, exchange orders, database
migrations, version/CI edits, releases or Git mutations are part of this change.

## Executed implementation checks

The coordinator's normal `pnpm build` completed with exit 0 before Host tests.
The implementation checks below used that actual build; no replacement runtime
validator was added to product code. Test-only Ajv validates the declaration,
and separate probes call both real official DSH validators.

| Actual command/check | Result |
| --- | --- |
| `pnpm exec tsc -p packages/ts/quant-api-client/tsconfig.json --noEmit` | Exit 0 |
| `node scripts/generate.ts --check` from the SDK directory | Exit 0; generated OpenAPI artifacts unchanged |
| `pnpm exec vitest run test/native-tool-schema.test.ts` from the SDK directory | Exit 0; 2 tests passed |
| `node apps/dsh-plugin/test/native-tool-contracts.ts` | Exit 0; 16 real registrations including configured strategy request; SDK fixture outputs, status/command projections, 200/202, local refusals, recovery closure and arbitrary-object rejection |
| `node apps/dsh-plugin/test/engine.ts` | Exit 0; all existing loopback/Unix scenarios validate their advertised output, including ready/degraded/partial/null/failure/abort/unload |
| `node apps/dsh-plugin/test/paper.ts` | Exit 0; all existing normal/control-disabled/503/timeout/uncertain/original-ID recovery outcomes validate their advertised output |
| Plugin source and test-project `tsc --noEmit` | Both exit 0 |
| Focused `oxlint`, `oxfmt --check`, `git diff --check` | All exit 0; largest changed source/test is 492 lines |
| Actual official 0.2.2-rc.5 and 0.2.3-alpha.3 `assertSupportedJsonSchema` / `validateJsonSchemaValue` probes | Both exit 0; each accepts all 16 actual native declarations, rejects arbitrary objects for all 16, and validates 21 actual Host return values; no model/Profile/account |

The engine fixture independently proves the dynamic-leaf boundary: a normal
`SOLUSDT` key with numerical freshness and null lag survives the full
SDK-to-Host read. A string freshness and object lag each produce the structural
`invalid_response` SDK failure before Host exposure. No symbol enumeration is
introduced. Unknown execution health and null native queues retain their
existing meanings; command admission or HTTP 202 is never relabeled a fill.

First-run fixture failures were retained in the private implementation receipt:
the new synthetic capability strings were shorter than the existing SDK
minimum, and two new test values did not match the actual generated native
connection/request types. Only those new fixtures were corrected. Product
business logic, timeouts and original test success/refusal assertions were not
changed. Full workspace/release checks remain with the coordinator.
