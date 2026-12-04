# PostgreSQL Demo 执行验收

2026-11-25。Demo 已接入 `--postgres-service`，保留 SQLite 启动和本地 UID 锁。PostgreSQL 的独占数据库锁覆盖同库服务别名。迁移沿用 `0023_demo_account_scope` 和 `0024_demo_order_metrics`。测试使用临时 PostgreSQL、签名夹具和 Nautilus Sandbox。 [设计](../features/DESIGN_POSTGRESQL_DEMO_OWNER.md)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --offline --project python --locked --extra postgres python /tmp/bq-demo-matrix.py` | 0 | 12 项通过。运行真实 CLI、本地能力代理、已构建的 DSH Host，覆盖 SQLite 与 PostgreSQL 的 IOC 成交、撤单恢复和原回执重放。 |
| 同库别名和原生发送前断开数据库所有权 | 0 | 别名竞争进程单独使用本地锁目录，仍无法取得同一 PostgreSQL 数据库的所有权。准备原生订单后终止锁连接，旧进程关闭能力套接字、没有调用发送。接替进程保留命令和客户端订单 ID，并将未确认状态保留为待对账。 |

首轮故障用例把未确认命令对应的账户判断为 `ready`，导致回执已经可读时仍等待完整账户证据。改为按原请求查询持久回执后通过。

交易所认证 Demo 验收仍待完成。CI 已纳入对应的 PostgreSQL 用例。 [操作说明](../../docs/runbooks/demo-reconciliation-owner.md#postgresql-storage)
