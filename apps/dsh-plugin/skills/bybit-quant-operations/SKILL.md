---
name: bybit-quant-operations
description: Diagnose the Bybit Quant Bundle, exchange environment, account reads, and independent engine status in DeepSeek Harness.
---

Identify the requested environment and service before checking status. Use `quant_get_engine_status` for the public Testnet engine, `quant_get_testnet_observation` for the separately configured native owner, and `quant_get_paper_status` for the internal synthetic service. Report evidence from each service with its scope. Public market readiness alone cannot establish account reconciliation, order readiness or execution authority.

Use `bybit_test_connection` for the public clock or pass `scope: signed` for an explicit account access check. For requested account facts, use `bybit_get_account`, `bybit_get_positions`, or `bybit_get_orders`. Follow `nextCursor` when the user needs additional pages. Return the environment and the relevant facts. Resolve scope mismatches before relying on the response.

Use the official `plugin_manager` for Bundle lifecycle operations. Check the loaded Bundle and then the relevant tools and service status. For timeouts, query status or the original request receipt before treating an operation as completed. Preserve the user-owned state directory and its separate backups during upgrades.
