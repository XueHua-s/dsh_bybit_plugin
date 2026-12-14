# Bybit Demo 原生交易边界

原始 §12 与 §25 分别要求内部模拟盘、Bybit Demo、Testnet 和经授权的 Mainnet。接入前，DSH 已能将 Demo 私有读取发往 `api-demo.bybit.com`，执行命令枚举也预留了 `demo`。Python 对账环境与 Nautilus 所有者当时只覆盖 Testnet 和 Mainnet。Demo 下单、撤单、回执和恢复缺少完整入口。

Bybit Demo 有独立 UID，签名 REST 使用 Demo 域名，私有订阅使用 Demo WebSocket，公共行情来自生产公共流。Demo 没有交易 WebSocket。锁定的 NautilusTrader 1.231.0 已接受 `BybitEnvironment.DEMO`。本机离线检查验证了编译后的环境解析将 Demo、Testnet、Mainnet 映射到三个不同 HTTP 源，安装源码中 Demo 下单和撤单走 HTTP。对 `https://api-demo.bybit.com/v5/market/time` 的无凭证、无代理、禁止跳转探针返回 HTTP 200 和 `retCode=0`，进程退出 0。私有账户与交易端点尚待验证。 [Bybit Demo 官方接口](https://bybit-exchange.github.io/docs/v5/demo) · [锁定的 NautilusTrader 发行版](https://github.com/nautechsystems/nautilus_trader/releases/tag/v1.231.0)

## 接入方式

- 将 Demo 建成独立的原生所有者，复用现有原生执行、对账、风险和准入内核。启动器配置预期 UID 和合约范围，经私有描述符提供 Demo 专用凭证及动作授权。端点由环境映射决定。账户和密钥仍由操作者在 Bybit 设置。
- 为 Demo 增加独立的持久化环境和所有权边界。迁移验证原 Testnet 和 Mainnet 会话、授权、命令和回报的完整性。核对底层账户、环境和会话三者之后才能接受私有流或读取回执。使用 Demo 环境的独立授权和风控输入，现有 Testnet 与 Mainnet 授权载荷均无法用于 Demo。
- 使用固定 Demo REST 起源完成经过签名的查询与对账。Nautilus 运行时使用显式 Demo 配置，订阅 USDT 线性合约公共行情。入口允许范围由当前签名账户、合约精度、资金、名义额和风险等证据决定。通过独立 Demo 本机能力端口向 DSH 提供账户、订单与原请求回执，并接收带 Demo 授权的请求。
- `quant-execution` 负责 Demo 客户端构造和 Nautilus 下单映射，`quant-data` 负责迁移与持久化环境，`quant-engine` 负责 CLI 所有权、对账与 Demo 服务契约。生成的 TypeScript SDK 和 DSH 插件接入同一 Demo 契约。Python 依赖与现有执行面相同。

## 验收

在隔离数据库、模拟 Demo 私有流、签名 REST 回报和 Nautilus Sandbox 中验证下单、撤单、重复请求、网络中断与同请求回执恢复。断言不同环境的凭证、授权和记录相互拒绝，且 Demo 的任何私有调用均不会发往测试网或实盘。验证风险拒绝、停止、升级保留、以及安装后的 DSH Demo 面板，执行工程 Verify Gate 与扫描。实际 Demo 端到端还需验证 Demo 专用凭证、独立 UID 和模拟保证金。Testnet 子账户及其凭证不承担这项验收。

## 账户对账与观察接口

第一步交付正常 CLI 入口和 Demo 专用能力端口。`quant-engine-demo` 从有环境和 Profile 标记的私有管道取得凭证。确认 Demo REST 返回预期 UID 和 Unified 账户后，才创建账本会话和认证私有 WebSocket。使用独立的按 UID 的进程锁、现有数据库锁及 Demo UID 唯一索引。迁移 `0023_demo_account_scope` 只增加索引，升级从旧库制作可验证备份。

Demo 进程持续生成对账世代并保持订单入口保护。与已签名的账户报告相符的站外订单可以标记为未受本系统管理并显示；缺少交易所订单编号、身份矛盾、过期观测或对账失败会使账户视图不可用。读取状态和账户快照需要同用户的本机 Demo 能力。状态日志与 OTLP 只提供健康、保护、对账、延迟及重连字段。已有的 Testnet 和 Mainnet 凭证帧、账本与 HTTP 契约继续使用各自配置。

本阶段改动位于 `quant-data` 的对账环境、存储模型与迁移，`quant-execution` 的签名读取和证据校验，`quant-engine` 的私有凭证、生命周期、能力 API 和 OpenAPI，以及 `quant-api-client` 的生成契约与 DSH 的账户视图。Demo Profile 通过本机能力访问只读状态和账簿。模型工具复用既有的组合、持仓和订单读取入口，仅在对应 Profile 读取 Demo。用临时 SQLite、签名 HTTP/私有流夹具和构建后的 Host 验证记录隔离、非法凭证帧、错误 UID、重连和关闭。Demo 下单、撤单与已安装浏览器验收分别记录。

## 原生订单与回执恢复

可信启动器可通过独立描述符为 `quant-engine-demo` 提供一份绑定环境、账户、Profile、会话、入口版本和有效期的 IOC 限价订单授权。Demo 所有者持有账号所有权和入口锁，先校验签名的账户归属、Read/Trade 权限、可用保证金、品种规则和当前对账，再临时打开与世代绑定的风控事务。普通 Demo 对账保持保护。订单审批、预留、派发与原请求 ID 去重沿用 Testnet 的账本内核。Demo 与 Testnet 的环境匹配从授权保持到 Nautilus 订单映射。

锁定版 Nautilus 通过 Demo REST 完成订单操作，运行时检查公共行情和认证私有流。Demo 的费率接口缺乏稳定支持，启动授权必须提供经过审核的 Demo 吃单手续费上限，由风控用于模拟压力估算。其他敞口、手续费缓冲、保证金、品种精度和名义额均保留独立检查。 [Nautilus Demo 兼容性记录](https://github.com/nautechsystems/nautilus_trader/issues/3742) · [Bybit Demo 支持的接口](https://bybit-exchange.github.io/docs/v5/demo)

原生节点异常时先关闭派发路径并使未确认订单进入对账，再以只读身份恢复。已有订单按首次分配的 ID 查询，重复授权返回持久回执。Demo 只读能力提供按原请求 ID 查询的接口。该增量校验沙箱下单、无盲重试、风险否决、跨环境隔离和故障恢复，保留独立授权的撤单与真实账户验收作为后续要求。

## 独立撤单的验收边界

撤单使用独立于下单的启动授权，绑定 Demo 环境、会话、账户、Profile、撤单请求 ID、现存命令 ID 和有效期。接入时复用 `NativeCancelStore` 的一次性持久化声明，并显式传入 Demo 对账环境。验收需要有未终结的已管理订单，并证明当前认证对账与 Nautilus 缓存指向同一交易所订单。外部订单、其他账户订单和已完成订单都不能触发撤单。Demo 的已锁定适配器支持 REST 撤单，只有取得声明并验证上述证据后才允许接触该执行路径。取消请求和原订单后续均按原有 ID 对账。 [Bybit 撤单](https://bybit-exchange.github.io/docs/v5/order/cancel-order)

下单与撤单在 CLI 中是互斥授权。Demo 复用原生撤单执行器和现有紧急事件账本。`quant-data` 核对会话环境、保护栅栏和签名快照，并原子地声明动作。`quant-engine` 在原生节点启动前识别重放、跨范围请求及已终结订单，撤单时复验签名权限。复用上述边界使 Testnet 与 Demo 的凭证政策继续由各自验证器执行，账本语义保持一致。此阶段复用既有表，无需新迁移。

`GET /api/v1/demo/cancellations/{request_id}` 与 `quant_get_demo_cancellation` 通过 Demo 只读能力将已声明的撤单请求关联到原订单状态。查询使用撤单请求 ID，返回原订单的命令和 Client Order ID。已声明或已交给适配器的请求可能仍在对账，只有终结回报能确认结果。沙箱固定一个已管理的未终结订单，暂缓终结报告，以验证发出撤单后断线、重启和恢复。正式 Demo IOC 通常很快终结，届时撤单授权返回已终结状态，实际交易所联调待独立验收。
