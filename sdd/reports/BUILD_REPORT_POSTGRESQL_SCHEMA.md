# PostgreSQL 迁移与审计验证

2026-11-25（新加坡时间）。PostgreSQL 17.12 在只监听本机私有 Unix socket 的临时集群中，以 peer 认证运行 Alembic。探针结束后停止集群并清理临时数据。使用合成会话、命令和审批记录。 [基线与发行包来源](BUILD_REPORT_WORKSPACE_COMMANDS_AND_HOOKS.md#postgresql-验收基线) · [设计](../features/DESIGN_POSTGRESQL_SCHEMA.md)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| 隔离探针执行 `command.upgrade(cfg, "head")`、`command.downgrade(cfg, "base")` | 0 | 原始基线在 0006 遇到 SQLite 语法。修正触发器方言后，首次复跑在 0018 发现 PostgreSQL 保留字用作别名。修正后 24 个修订均可升级，空库可降级。 |
| `python/.venv/bin/python /tmp/bq-postgres-schema-tests.py` | 0 | 4 个 PostgreSQL 用例通过。覆盖空库往返和重升、64 位时间字段、审计更新或删除或清空被拒、拒绝降级时事务回滚、审批在两个重叠快照中的跨流水去重，以及历史 Demo 统计回填与后续提交或回滚。首次带数据实测发现未初始化的 Demo 统计外键阻挡订单回执，已修正投影顺序。 |
| `python/.venv/bin/python -m pytest -q python/packages/quant-data/tests -k 'not postgresql'` | 0 | 128 项 SQLite 回归通过。新增覆盖早期关闭外键时产生的孤立 Demo 投影，升级后从权威订单事件重新计数。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --offline --project python --locked pytest -q python/packages python/apps` | 0 | 全量 Python 回归 813 项通过，用时 420.57 秒，含 331 条既有弃用警告。4 项 PostgreSQL 用例在默认运行中跳过，已用独立 PostgreSQL 进程全部通过。 |
| `PSYCOPG_IMPL=python DYLD_LIBRARY_PATH=/tmp/bq-postgres17.TVsBS3/server/lib python/.venv/bin/python /tmp/bq-postgres-offline-restore.py` | 1 / 0 | 停止隔离 PostgreSQL 17.12 源库并为整个集群归档计算 SHA-256。校验归档后在新目录恢复，补齐数据目录的 `0700` 权限后启动成功。核对 3 条订单和 6 条审计事件，恢复副本从 0023 升到 0024，验证拒单统计和审计删除保护，原库重启并保留原版本和记录。 |
| `uv build --offline --project python --package bybit-quant-data --wheel`，再从临时 wheel 安装运行 PostgreSQL 用例 | 0 | Wheel 包含 Alembic 环境、修订和约束辅助模块。安装包路径通过 4 个 PostgreSQL 用例。 |
| `uv sync --offline --project python --locked --package bybit-quant-data --extra postgres`，从新环境运行 PostgreSQL 用例 | 0 | 与新增 CI 任务使用相同的包和 extra，4 个用例通过。整个 Python 工作区另作离线全新安装时，缓存缺少对应平台的 Nautilus wheel，该次安装退出 1。 |
| `uv lock --offline --check --project python`，Ruff lint 和格式检查，Pyright | 0 | 锁定 Psycopg 3.3.8。全 Python 工作区静态检查通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm security:secrets`、`git diff --check` | 0 | 构建、Bundle、SDK、仓库工具与凭证扫描通过。 |
| `pnpm run sbom`，`uv run --offline --project python --locked --extra postgres python python/packages/quant-data/scripts/sbom.py` | 0 | npm SBOM 234 个组件，Python SBOM 99 个组件，含 Psycopg。 |
| `pnpm audit --audit-level high`、`uv run --offline --project python --locked --extra postgres pip-audit --skip-editable --timeout 10` | 1 / 1 | npm 和 PyPI 的 TLS 请求失败。Python 改用 OSV 重试也遇到 TLS 失败。本次依赖漏洞扫描未通过验收。 |

GitHub Actions 配置了独立的 PostgreSQL 17 服务，本地已解析工作流并核对测试入口。托管 CI、生产连接和所有者切换、部署环境恢复及外部交易所验收待验证。现有服务中的 SQLite 文件锁、Paper 写事务和只读统计查询都需要各自的 PostgreSQL 运行时验收。此次没有迁移用户数据库。 [离线恢复流程](ADR_MIGRATION_BACKUP.md#postgresql-offline-recovery)
