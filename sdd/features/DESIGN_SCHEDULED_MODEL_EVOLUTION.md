# Scheduled model evolution

AT-030 calls for a measured candidate experiment or an approved bounded adjustment when a scheduled review detects degradation. The existing scheduler freezes the incumbent and records a proposal. Running and recording the proposed study currently requires an operator.

Add the optional `run_candidate_experiments` schedule field. A review that enters degradation can queue a study using the registered model's fixed horizon and penalty grid. The schedule admits at most one study per episode and one pending study at a time. A study in progress survives an intervening recovery. Subsequent reviews keep progressing. The earliest eligible candidate holdout starts after the triggering review's final label, including the delayed feature lookback. The study selects a penalty in purged development folds and compares the resulting fit and frozen incumbent on identical observations and native replay inputs.

Store pending and completed receipts in the existing immutable review evidence. Preserve the trigger window and archive references in the receipt, retain the full study only at completion, and carry its reference in later reviews. The same transaction publishes both the review and the experiment. This reuses schedule ordering, backup, replay archives, and the SQLite and PostgreSQL owner locks without a second scheduler or schema change. An absent or false setting preserves the previous policy digest and review output. The version registry and venue approval pathways remain explicit, with their existing independent acceptance requirements.

The scheduler owns windows and publication. The candidate module owns experiment progression, eligibility, and comparison. The implementation reuses the study's window and lookback definitions to preserve compatibility with registered model code hashes.

The module design diagnostic scored 7.5 out of 10. The experiment currently depends on private window and feature definitions. Expose a study-level holdout provenance query when a new study code identity can be registered. The fraction of effort allocated to design improvement was unmeasured. Track that time in a future planned refactor if the project adopts the diagnostic as a recurring measure.

Acceptance exercises the normal scheduler, restart, provider and publication failures, exact archive identity, matched holdouts, prevention of successive studies on sustained degradation, and the absence of new model versions and venue approvals. Record public Testnet rehearsal and command results in a Build report.
