# PostgreSQL 迁移命令验收

2026-11-25。PostgreSQL 迁移入口接收已配置的 libpq 服务名，核验库名、schema 和起始版本，并把升级和目标版本校验放进同一个事务。现有 SQLite 的候选副本和备份流程继续运行。 [设计](../features/DESIGN_POSTGRESQL_MIGRATION_COMMAND.md) · [操作说明](ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --offline --project python --locked --extra postgres python /tmp/bq-postgres-migration-cli-tests.py`，使用隔离的 uv 环境 | 0 | 真实 CLI 拒绝错误 schema 和起始版本。另一个服务别名持锁时拒绝升级。初始化、0024 到 0025、已在目标版本的重试均通过，拒绝非前向序列。 |
| `/tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-postgres-cli-restore.py`，加载临时 PostgreSQL 17.12 的 libpq | 0 | 以 `pg_dump` 生成受权限保护的逻辑备份，校验 SHA-256 后用 `pg_restore` 恢复到不同 system ID 的集群。使用新 CLI 将候选库从 0024 升到 0025，保留 3 条订单、6 条审计事件、序列和追加约束。源库的版本与记录保持原状。 |
| `python/.venv/bin/python -m pytest -q python/packages/quant-data/tests/test_migrations.py python/packages/quant-data/tests/test_sqlite_recovery.py` | 0 | SQLite 迁移与恢复回归 19 项通过。 |
| `pnpm db:upgrade`，显式传入新建临时 SQLite 文件 | 0 | 原根命令成功生成备份回执，实际查询到 `0025_testnet_account_scope`。 |
| `/tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-postgres-all-venue-tests.py`，启用已构建 DSH Host 探针 | 0 | PostgreSQL 执行、持久化与迁移组合 26 项通过，重复 Testnet UID 导致升级事务回滚，两条历史会话和 0024 版本保留。 |
| `pyright --pythonpath /tmp/bq-venue-venv.7w4VoX/bin/python python/apps python/packages` | 0 | 指定工作区解释器后 `0 errors, 0 warnings, 0 informations`。 |

首次运行恢复脚本通过 `uv` 传递本地库搜索路径，子进程未加载 libpq。改为对临时解释器直接设置该路径后完成恢复。迁移和恢复只运行于隔离的验证库。部署环境数据库恢复、授权切换与当前工作树的托管 CI 待验收。
