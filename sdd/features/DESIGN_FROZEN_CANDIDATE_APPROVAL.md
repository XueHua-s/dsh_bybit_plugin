# Scoped approval of a frozen strategy candidate

DEFINE AT-024 and AT-025 require the exact candidate to retain its evidence and review, and approval history to recover the prior version. The retained Lab comparison and paper journal now identify that candidate. The Testnet roster currently loads installed defaults for every approved strategy and assumes that all signals use the latest closed candle and current funding.

## Evidence and review

- Add an operator replay command that verifies a retained candidate export and reruns the measured comparison from the original archive without a database or exchange connection. Compare the full bytes from the isolated replay with the durable validation, including both native traces. Retain the local operator isolation attestation and bind its runtime and file checksums.
- Add an explicit Testnet operator approval command. It reads a specified research database and terminal paper session, verifies the sealed journal, matches a positive simulated fill to its durable command, and checks the candidate, independent historical comparison, original archive and installed implementation. Keep the original validation, paper and isolation identities in a typed immutable review document. Research storage can be a separate database. The approval ledger stores the evidence and revision atomically under the existing Testnet owner fence.
- Require the operator's review reference, selector confidence, regimes and expected approval revision. Derive OOS score and execution assumptions from the retained evidence. Reuse the scoped rollback and freshness checks for default and candidate reviews. A candidate report cannot be supplied by the legacy report import command.

## Owner and planner

- Give the launcher a candidate digest in the reviewed roster entry. At startup resolve the exact frozen settings from the approved ledger document, including for an advisory candidate roster. The launcher may identify approved evidence. Its settings cannot substitute for that evidence. The existing distinct execution grant still governs any order submission.
- Reuse the candidate's recorded signal delay, settled funding at the causal cutoff and exposure cap. Preserve the current closed regime inputs for selection, and keep live quote and funding for the independent order risk check. Combine older feature windows and existing default strategies on the same symbol. Audit the selected strategy's data window and its approval reference. Fence plan expiry at the next live hour.
- Reuse the existing append-only evaluation and approval tables. Use a separate typed document version for a frozen candidate and preserve reads of existing approval history and roster entries.

## Verify gate

Use the local saved candidate, a pinned credential-free isolated replay, and the saved prospective fill to exercise review in a disposable database. Verify policy refusal before approval, altered or incomplete proof, mixed default and delayed candidate inputs, an approved sample in the actual Testnet owner against fixtures, and rollback restoring the original settings and rejecting the superseded roster. Run the local workspace gate, PostgreSQL approval cases and official Bundle smoke. Keep authenticated venue activity outside these approval rehearsals.
