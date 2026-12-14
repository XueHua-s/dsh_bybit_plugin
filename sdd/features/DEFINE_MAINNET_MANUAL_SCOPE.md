# Single-symbol manual approval

When the operator supplies one explicit manual approval symbol, the owner must check that the symbol belongs to the original observation set, matches the policy exactly and has a dedicated control socket. The full set still governs preflight, reconciliation and the stored fingerprint. The owner must reject a missing policy, duplicate selections, a roster, order or proposal sockets, additional policy symbols and out-of-scope contracts. Without the option the previous exact equality rule remains mandatory.

An isolated observer → control → observer cycle must reopen the same account, expose one reviewed symbol to the preview, keep approval and dispatch counts at zero and advance reconciliation. Out-of-scope exposure must continue to block activation. No real order, automated approval or exchange write is part of acceptance.

## Verify gate

Run `python/.venv/bin/python -m pytest -q python/apps/quant-engine/tests/test_bybit_mainnet_{launcher,control_process,owner,preflight}.py` using isolated fixtures. Require exit 0, inspect any skipped cases and run the workspace lint, type and security checks. Check the desktop connection separately with protected observation and no approval confirmation. Roll back to the original observer on failure.
