# 策略控制与 DSH Agent 接口验收

- DSH Web 的 `POST /api/v1/bybit/connect` 使用 Harness 托管的授权交互，并验证当前 Profile、认证、同源标记、阶段标识和重试。凭证交接保留专用一次性入口。
- DSH Web 的 `GET /api/v1/agents/status` 显示实际后台调度和研究运行状态。决策接口分页读取已写入的模拟日志，能检索指定已封存研究决策，不返回 Agent 原始上下文。
- Testnet 所有者的 `POST /api/v1/strategies/select` 返回绑定当前会话、行情和对账版本的真实计划，兼容原专用读路径。
- 策略激活只能在独立操作员授权、实时会话、开仓修订和已批准版本同时匹配时生效。激活持久化，重复请求返回原回执。自动模式可由同一控制入口恢复。激活依然经过后续独立交易准入，不能由 Agent 模型直接调用。
- 通过 Pydantic 与 FastAPI 生成契约，TypeScript Host 与 SDK 使用生成的模型。拒绝无授权、跨环境、过期、过量输入以及策略审批改变。证据应涵盖真实本机传输及隔离 DSH 生命周期。
