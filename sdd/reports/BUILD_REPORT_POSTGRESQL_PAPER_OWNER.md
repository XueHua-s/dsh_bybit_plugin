# PostgreSQL 内部模拟盘执行验收

2026-11-25（新加坡时间）。`quant-engine-paper --postgres-service` 在 PostgreSQL 上运行独立 Nautilus 合成撮合。会话锁由保留的 PostgreSQL 物理连接持有。SQLite 保留同一启动契约和文件锁。 [设计](../features/DESIGN_POSTGRESQL_PAPER_OWNER.md)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --offline --project python --locked --extra postgres python /tmp/bq-postgres-paper-tests.py` | 0 | 隔离 PostgreSQL 17.12 上通过 8 项。两个 CLI 竞争同一数据库的不同服务别名时，第二个进程被拒。测试结束原锁后，旧进程保护撮合并拒绝新单。接替进程保持保护，能按原请求读取已经成交的回执。执行账本只保留原订单。 |
| 在同一 PostgreSQL 检查中启动带 `--telemetry-port` 的真实 broker 服务 | 0 | 通过本机 OTLP 接收器解码实际成交延迟、首次订单响应和风险拒绝计数，并核对最终保护指标。重复风控请求未重复计数。能力令牌和请求 ID 未进入遥测。 |
| `python/.venv/bin/python /tmp/bq-postgres-paper-cluster-restart.py`，使用临时 libpq 环境 | 0 | 停止整个 PostgreSQL 集群后状态返回固定 503。数据库重启后，旧进程保持保护并拒单。另一个进程读取相同的成交记录，原 native 子进程被正常回收。 |
| `uv run --offline --project python --locked pytest -q`，限定内部模拟盘准入、进程、broker 和遥测套件 | 0 | 该次 SQLite 快速回归 22 项通过，1 项 PostgreSQL 用例按预期跳过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm check` | 1 / 0 | 第一次 Python 漏洞查询在 PyPI 读取超时。复跑完整门禁通过，构建、Bundle、SDK、OpenAPI、依赖和凭证扫描通过，Python 813 项通过，8 项 opt-in PostgreSQL 用例在默认门禁中跳过，另有 331 条既有弃用警告。 |
| Ruff、`uv run --offline --project python --locked pyright python/conftest.py python/packages python/apps`、Oxfmt 与 `uv lock --offline --check --project python` | 0 | 源码、CI 与可重现依赖检查通过。直接调用 Pyright 时未选中项目 Python 环境，使用 `uv run` 后通过。 |
| `pnpm run sbom`、`uv run --project python --locked --extra postgres python python/packages/quant-data/scripts/sbom.py` | 0 | 重建 npm 与 Python CycloneDX SBOM。 |

首次进程用例中的测试请求使用了另一会话 ID，返回 403。首次直接运行 SQLite 子套件时，pytest 未加载工作区 PostgreSQL fixture。配置工作区测试根后复跑通过。首次 PostgreSQL broker 遥测用例缺少子进程的 libpq fixture 设置，显式传入测试配置后复跑通过。

已扩充托管 PostgreSQL CI 用例，覆盖模拟盘竞争和真实 OTLP 输出。连接交易所的 Demo、Testnet、Mainnet 所有者与控制入口仍使用 SQLite。部署环境的切换与真实交易所验收待完成。 [操作文档](../../docs/runbooks/paper-service.md#postgresql-storage-and-protected-restart)
