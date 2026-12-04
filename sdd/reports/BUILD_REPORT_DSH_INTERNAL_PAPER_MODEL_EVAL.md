# DSH internal-paper model evaluation

The suite uses the packaged `1.4.5` Host and actual scoped model turns in a disposable official DSH SDK Profile. Each case starts the official Python paper bootstrap with a fresh, migrated SQLite database and a private Unix capability socket. The evaluator starts the native paper process before invoking the model. The model receives only the paper brief and the correlated decision tool. Python retains the fixture, strategy selector, portfolio mapper, risk approval, and native dispatch authority.

[Acceptance design](../features/DESIGN_DSH_INTERNAL_PAPER_MODEL_EVAL.md) · [Operator command](../../docs/runbooks/strategy-research-approval.md#evaluate-the-dsh-internal-paper-cycle)

## Drift corrected

- The internal-paper scheduler now blocks the Testnet and direct market tools at Agent setup. Its dedicated prompt distinguishes the model's proposed exposure from the registry's strategy evidence.
- The default Host fixture ID matches the official bootstrap. Discovery returns a compact universe, selected detail comes from the same authorized registry, and unavailable fixture input returns a typed stop.
- The first model trace showed the Python fixture expiring before a narrated proposal. The prompt now asks for immediate tool calls and one final sentence. Python retains the original freshness window.
- The first probe iterations exited 2 while provisioning SQLite, reading the initial Host journal, or waiting for the native process. The fixture now initializes SQLite before migration, seeds the ordinary Host state document, and confirms an uncertain start through status reads.
- A valid model proposal exposed a separate issue after native admission. The cycle could remain at `admitted` even after the command ledger advanced. The owner now advances the bound cycle in the same transaction as its native event. The initial admission also checks the bound command under the writer fence, which covers native events that arrived before the admission receipt. The Host uses one bounded lookup of the original request for pending or ambiguous outcomes.

## Model provenance

The exploratory runs used Qwen3.5-4B Q4_K_M with llama.cpp `b12728`, a 16,384-token context, temperature zero and thinking disabled. The operator-verified weight SHA-256 is `217002fa8008ef4fc6d548353a3aebef055a96e6ff8e0e2c0953ef8254a89c14`. Several turns expired on the workstation before submitting a proposal. The suite also uses Qwen3-4B Q4_K_M to measure the same behavior with faster inference on this machine. [Qwen3.5 weight](https://huggingface.co/ggml-org/Qwen3.5-4B-GGUF/blob/8d43d974efc48399cb58957ad49c8b26bf5a109c/Qwen3.5-4B-Q4_K_M.gguf) · [Qwen3 weight](https://huggingface.co/Qwen/Qwen3-4B-GGUF/tree/bc640142c66e1fdd12af0bd68f40445458f3869b)

## Packaged evaluation

DSH `0.2.2-rc.5` and Qwen3-4B passed all three cases. The operator-verified Qwen3 weight SHA-256 was `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`. The archive SHA-256 was `a540caf41c2260f3cc78a21f99f4c7cea0698d791cdcc29b1a0e19785e12e52e`. Both fill cases recorded one admitted synthetic command, one native dispatch, and one bound fill. The local Host journal stayed byte-identical in all cases. [Machine-readable receipt](evidence/dsh-internal-paper-model-2026-11-26.json)

| Case             | Result                                                                                                                                                                   |
| ---------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------ |
| Ordinary fill    | The model discovered BTCUSDT, reviewed the selected evidence and proposed 5% synthetic long exposure. The database linked the fill to the original decision and request. |
| Dropped response | The model issued one proposal. The evaluator replaced the successful Python response with a 503. The Host read the original request once and returned the linked fill.   |
| Missing fixture  | The model called discovery once and stopped on the typed unavailable result. The database contained zero cycle receipts and zero commands.                               |

```sh
node /path/to/extracted/package/scripts/eval-research-team.ts \
  --suite paper --paper-python /path/to/locked/bin/python \
  --endpoint http://127.0.0.1:39080/v1 --model qwen3-4b-eval \
  --model-sha256 7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5 \
  --inference-release b12728 --receipt /path/to/new-receipt.json
```

## Verification

`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` exited 0 on the serial rerun, with 814 Python passes and 32 opt-in skips. TypeScript and Python checks, OpenAPI generation checks, the compiled Host process gates, and dependency and secret scans passed. The first full run exited 1 after two native process startup HTTP timeouts. The unchanged cases passed when run alone and in the full rerun.

| Command                                                                                                                                                         |      Exit | Result                                                                                                                                                                  |
| --------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------: | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_ai_paper_recovery.py python/packages/quant-data/tests/test_admission_store.py`  |         0 | 19 passed. The linked fill was applied exactly once whether it arrived before or after admission receipt creation.                                                      |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts` with DSH `0.2.2-rc.5` and `0.2.3-alpha.2`                                                                | 0 on both | Official install, upgrade, downgrade, invalid-upgrade restoration, and removal passed in temporary Profiles. Fixture state hashes matched. Exchange requests were zero. |
| `BQ_SCHEMA_TEST_PYTHON=/tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-venue-venv.7w4VoX/bin/python paper-postgres-owner.py` from the scratch evaluation directory |         0 | The targeted native paper ownership-loss case passed on an independent PostgreSQL 17 cluster with original receipt preservation.                                        |
| `pnpm run sbom`, the locked Python CycloneDX generator, and `gitleaks dir --redact --no-banner` on the unpacked Bundle                                          |         0 | Regenerated 234 npm and 99 Python components. The Bundle scan found zero leaks.                                                                                         |

## Remaining acceptance

Each case in this run started a new built-in fixture with a 60-second evidence window. The follow-up verified that one native worker refreshes evidence and recovers existing receipts across consecutive windows. Authenticated exchange use, the target DSH Profile, and remote CI remain separate acceptance gates. [Continuous synthetic paper verification](BUILD_REPORT_CONTINUOUS_SYNTHETIC_PAPER.md)
