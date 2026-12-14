# Research final decision acceptance

- Only a completed job with a real terminal proposal supplies a unified research decision. A frozen draft is never a fallback for that field.
- Explicit existing unfinished/missing-final jobs return the existing 409 `not_ready`; latest returns 200 with null decision. Latest still selects the most recently started job and never scans back to an older completed job. Unknown IDs remain 404; corrupt/unavailable records remain 503. Existing authentication, origin and Testnet restrictions remain intact.
- Lawful old completed records remain readable without retroactively requiring today's independent-challenge fields. Keep original proposal/expiry; do not renew an expired record or impose a new expiry admission rule.
- The research panel separates final `proposal` from nullable `provisional_proposal`, including running, failed and unsealed jobs. The bilingual cards distinguish a final research suggestion, a frozen draft pending review, a draft retained after an unfinished run, and absence of a final suggestion. Expired suggestions and drafts remain clearly marked.
- No research-store rewrite, native engine/wheel change, model run, production account, trade or Profile access. Plugin version becomes 1.7.7; engine stays 0.4.1. Historical receipts retain their versions.
- LLM Prompts: false. Existing prompts, model selection, tools, permissions and job limits are unchanged.

## Verify Gate

```yaml
verify_gate:
  kind: test
  cmd: cd apps/dsh-plugin && node test/agent-api.ts && node test/client-research.ts && node test/research-thesis-challenge.ts && node test/research-team.ts
  pass_when: exit 0
  threshold: all selected normal Host/SDK, client, immutable research and historical compatibility scenarios pass
  manual_fallback: none
```

Build before running built-Host tests. Complement with plugin lint, production/test typechecks, formatting and diff checks. Coordinator owns independent browser/package/whole-workspace acceptance and release.
