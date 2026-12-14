---
name: bybit-quant-operations
description: Check whether Bybit Quant, its services and connections are working, or inspect requested account facts. Use for setup, status, connection failures and Bundle maintenance. 用于安装维护、运行状态、连接故障与指定环境的账户读取核查。
---

Begin with the requested service and environment; if either is missing, read this method before resolving the scope. The `quant_*`, `bybit_*` and `plugin_manager` names below identify business tools, not Skills. 先读本方法，再明确要检查的服务与环境；信息不全不妨碍读取方法。下文工具名用于业务调用，不是 Skill 名。

Identify the requested environment and service before checking status. Use `quant_get_engine_status` for the public Testnet engine, `quant_get_testnet_observation` for the separately configured native owner, and `quant_get_paper_status` for the internal synthetic service. Report evidence from each service with its scope. Public market readiness alone cannot establish account reconciliation, order readiness or execution authority.

Use `bybit_test_connection` for the public clock or pass `scope: signed` for an explicit account access check. For requested account facts, use `bybit_get_account`, `bybit_get_positions`, or `bybit_get_orders`. Follow `nextCursor` when the user needs additional pages. Return the environment and the relevant facts. Resolve scope mismatches before relying on the response.

Use the official `plugin_manager` for Bundle lifecycle operations. Check the loaded Bundle and then the relevant tools and service status. For timeouts, query status or the original request receipt before treating an operation as completed. Preserve the user-owned state directory and its separate backups during upgrades.
