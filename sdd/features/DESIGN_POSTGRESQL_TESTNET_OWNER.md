# PostgreSQL Testnet 执行与控制

原始规格 §19 要求交易、账户和审计持久化在 PostgreSQL。Testnet 原有的执行所有权和控制窗口依赖 SQLite 文件锁。本次使 Testnet 原生执行、私有状态和凭证入口接受 libpq 服务名，保持同一数据库的单所有者语义，并将 Testnet UID 固定到原持久会话。 [运行时差异](DESIGN_POSTGRESQL_RUNTIME.md)

PostgreSQL 长连接持有执行所有权。原生提交和撤销前再次核对长连接。开仓、策略开仓与急停清理还要检查各自控制窗口的锁。冻结、急停和恢复命令在持有控制窗口的 PostgreSQL 连接上提交。失去所有权停止该进程的 native 尝试，保留已经认领的订单标识，用接替进程的对账结果继续处理。SQLite 保留原文件锁和入口。libpq 名称仅用于选择既有迁移的数据库，凭证仍走现有私有描述符。 [PostgreSQL 锁说明](https://www.postgresql.org/docs/17/explicit-locking.html#ADVISORY-LOCKS)

对账成交、运行策略阶段和历史计划读取使用同一数据包的方言查询。评估登记、审批和回滚使用同一 Testnet 数据库。审批和回滚在与执行进程互斥的连接上提交，保持离线授权语义，兼容尚未创建账户会话的首次审批。验收使用隔离 PostgreSQL、既有签名证据替身和真实 Nautilus Sandbox。验证同库别名竞争、冻结与交接仲裁、保留 Sandbox 回执、连接丢失后关闭，以及接替进程拒绝重放。
