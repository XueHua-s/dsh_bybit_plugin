# PostgreSQL 内部模拟盘所有权

原始规格 §19 要求生产执行状态和审计使用 PostgreSQL。当前 Alembic 与模拟盘账本已通过 PostgreSQL，`quant-engine-paper` 的进程所有权与统计仍绑定 SQLite。此次需要通过同一个服务入口在 PostgreSQL 上启动合成撮合、记录订单、保护失去所有权的进程，并读取历史回执。 [数据层验收](../reports/BUILD_REPORT_POSTGRESQL_RUNTIME.md)

`--postgres-service` 接受预先配置的 libpq 服务名。数据库级共享互斥范围与 SQLite 文件锁一致。PostgreSQL 由单独保留的物理连接持有会话锁，使用固定锁标识在同一数据库的不同服务别名之间仲裁。持有连接从连接池分离，重连不会继承所有权。启动、派发和合成市场推进前查验该连接；运行期间定期查验。失去锁会保护现有 native runtime，持有者进程不会自动重领。 [会话锁](https://www.postgresql.org/docs/17/explicit-locking.html#ADVISORY-LOCKS) · [锁确认视图](https://www.postgresql.org/docs/17/view-pg-locks.html)

派发认领继续先写入持久账本。认领后的失败保持不确定，接替进程以原会话进入保护状态，保留已确认订单和已派发标识。只有新会话可重开合成撮合。独立的已提交监控查询导出成交和风控统计，原 SQLite 入口保留。数据库故障、同库竞争和不同别名需通过实际进程验证。交易所侧所有权、集群主从切换和实际 Demo/Testnet 验收继续独立验证。
