# PostgreSQL 服务接入

原始规格 §19 约定 PostgreSQL 持久化交易、账户、策略、决策和审计，SQLite 可用于轻量开发。已验证的 Alembic 架构还未改变服务运行路径。当前公共行情从本地文件创建连接，模拟盘和研究事务使用 `BEGIN IMMEDIATE`，执行进程依赖本地文件锁保护单所有者。 [架构验收](../reports/BUILD_REPORT_POSTGRESQL_SCHEMA.md)

## 公共行情

`quant-engine` 接受现有 SQLite 文件或显式 PostgreSQL libpq 服务名。连接凭证通过 libpq 配置，不进入应用参数。两种入口使用相同的 Alembic 版本检查和 HTTP 契约。PostgreSQL 在一个语句中处理同一交易对的并发首写和更新，较旧的交易所时间不会覆盖已持久化的新行情。查询、写入和启动时的数据库故障返回固定信息。新进程仍从公开流接收新行情，并将已持久化的记录识别为历史证据。现有 SQLite 写入语义继续适用。

## 模拟盘与研究写事务

数据包的模拟盘准入、回执、模型证据和研究事务依赖独占的检查与提交顺序。统一事务入口保存 SQLite 的 `BEGIN IMMEDIATE` 语义。PostgreSQL 使用数据库范围的事务级 advisory lock，在读取决策上下文前获得锁，并以 READ COMMITTED 读取前一位写入者的结果。回滚释放事务锁，外部撮合调用仍在自己的服务所有权边界。测试在独立连接间并发重复准入，验证只有一个命令、风险决策和保留项。 [PostgreSQL 事务锁](https://www.postgresql.org/docs/17/explicit-locking.html#ADVISORY-LOCKS)

内部合成撮合已验证 PostgreSQL 所有权。数据库事务锁负责序列化账本写入，进程所有权由单独的会话锁担保。 [内部模拟盘切换](DESIGN_POSTGRESQL_PAPER_OWNER.md)

## 交易所执行与控制边界

Demo 所有者当前同时使用 UID 文件锁和 SQLite 数据库文件锁。Testnet 的最终开仓窗口和冻结、急停命令共享 `BybitEntryGate` 的文件锁。PostgreSQL 切换须让执行进程和控制 CLI 在同一数据库中竞争同一控制窗口，并保留冻结版本、续期、权限与排队限制。按环境和已验证的账户 UID 绑定进程所有权；不同本地会话名和服务别名仍指向同一账户范围。

接入点包括开仓、策略切换、单笔撤单、急停清理、减仓和平仓。每次 native 交接前均查验持有的所有权和当前授权。若连接丢失或结果不明确，保留此前创建的派发认领和客户端订单标识，接替进程从已签名的对账证据继续保护与恢复。选用 PostgreSQL 本身不会授予任何交易动作。测试覆盖两个进程的争用、冻结与最终交接竞态、挂单及退出动作的连接中断、保留记录的切换和独立的状态读取。还需将策略阶段和订单统计的只读查询接到相同的数据库作用域。
