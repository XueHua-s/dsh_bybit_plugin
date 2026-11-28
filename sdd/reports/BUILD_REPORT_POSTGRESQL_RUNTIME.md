# PostgreSQL 行情运行、模拟盘事务与逻辑恢复

2026-11-25（新加坡时间）。公共行情入口可选 libpq 服务名。模拟盘准入与研究写事务共享 PostgreSQL 串行写入边界。所有 PostgreSQL 测试使用隔离集群和合成数据。 [设计](../features/DESIGN_POSTGRESQL_RUNTIME.md)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `python/.venv/bin/python /tmp/bq-postgres-schema-tests.py` | 1 / 0 | 6 项 PostgreSQL 用例通过。新增验证真实 libpq 服务文件、并发首写及过期数据、旧版本拒绝启动、固定故障信息，以及从独立连接竞争模拟盘风险准入和派发认领。首次测试把失去代次的预期拒绝当作异常，按现有 SQLite 合同断言这一结果后通过。 |
| `python/.venv/bin/python /tmp/bq-market-postgres-process.py`，通过独立 libpq 与 Psycopg 环境运行 | 1 / 1 / 1 / 0 | 真实 CLI 和 Uvicorn 进程从 PostgreSQL 提供历史溯源，注入确定性 Testnet 公共行情帧后提供实时溯源。停止 PostgreSQL 后，溯源返回固定 503，健康状态降级。重启数据库后确认服务重新写入并恢复就绪，数据库保留 19 位小数。复跑中调整了本地动态库回退路径、探针长连接的 pre-ping 和 Psycopg 的临时安装路径。 |
| `uv run --offline --project python --locked pytest -q python/packages/quant-data/tests python/apps/quant-engine/tests/test_market_persistence.py python/apps/quant-engine/tests/test_operator_telemetry.py` | 0 | 134 项通过，6 项 PostgreSQL 用例在本命令中跳过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm check` | 0 | 构建、Bundle、SDK、OpenAPI、静态检查、凭证扫描、依赖扫描、工具和原生进程通过。全量 Python 813 项通过，6 项 opt-in PostgreSQL 用例跳过，331 条既有弃用警告。 |
| `pnpm security:deps` | 0 | npm 与 PyPI 已恢复访问，扫描均未报告已知漏洞。Python 扫描按既有配置跳过本地 editable 项目。 |
| `pnpm run sbom`、`uv run --project python --locked --extra postgres python python/packages/quant-data/scripts/sbom.py` | 0 | 重建 TypeScript 和 Python CycloneDX SBOM。 |

## 逻辑备份与恢复

用 PostgreSQL 官方 17.12 源码包编译 `pg_dump` 和 `pg_restore`。两次下载超时后用 HTTP Range 续传，官方 SHA-256 校验通过。首次并行编译在生成的头文件出现前失败，依赖生成后复跑通过，两个工具均报告 17.12。 [官方源码](https://ftp.postgresql.org/pub/source/v17.12/)

`python/.venv/bin/python /tmp/bq-postgres-logical-restore.py` 退出 0。通过两个明确的 libpq 服务连接不同的临时集群，源库位于 0023。用 `pg_dump --format=custom` 归档，校验 SHA-256 后用 `pg_restore --single-transaction --exit-on-error` 恢复到空库。恢复库保留 3 条模拟订单、6 条审计事件、原始版本、序列和追加保护。恢复库独立升级到 0024 后，历史拒单成功回填，源库版本和记录仍一致。 [恢复流程](ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

生产执行仍使用现有 SQLite 所有者。PostgreSQL 执行所有权、已接入部署环境的恢复、托管 CI 与真实 Demo/Testnet 验收仍待完成。
