# 策略控制与 DSH Agent 接口设计

DSH Web bridge 持有 OAuth 和 Agent 事实。独立 OpenAPI 规范描述这三个 Host 路由，由 Python FastAPI 和 Pydantic 导出，实际注册通过 DSH Connection 完成。现有 Plugin Manager 入口复用 DSH 的认证，Host 为变更请求保留同源和专用请求头检查。GET 只投影当前 Profile，分页边界绑定现有决策 ID。研究理由和模拟决策文案标为不可信数据。

Testnet 所有者在现有观察能力下运行策略选择。策略激活在同一所有者的独立控制边界内提交。启用指定版本应缩小已有批准集合，并且只对与原授权摘要、会话、代次和开仓修订匹配的计划有效。恢复自动选择也使用同一写入口。异步收集市场资料的计划应在分配前检查激活是否改变。排队或执行中的请求不能与策略控制变更交叉产生未经准入的新持仓。

兼容已有入口和既有持久数据。任何新增表均由 Alembic 管理，并验证升级与恢复。DSH Web 的 JSON 输入口采用 Host 的流式请求限额和清理语义。 [DSH Connection HTTP bridge](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/packages/client/connection/src/http-bridge.ts)

Alembic `0029_strategy_activation` 记录固定版本与恢复自动选择的事件。对账 ORM 到领域记录的映射集中到 `reconciliation_projection.py`，使原生风控读取能复用同一映射，并将对账存储降至 500 行以内。

## 研究决策的读取边界

`GET /api/v1/decisions?source=research_team` 只从最近启动任务的 completed 终态提案产生 decision。冻结初稿不属于决策。指定已有任务但无最终提案时，保持 `409 {code: not_ready}`；不指定任务时保持 `200 {source: research_team, environment: testnet, decision: null}`。latest 不扫描回退到旧的 completed 任务。不存在的任务仍为 404，损坏或不可读记录为 503。合法历史 completed 继续按原定义读取，不追加独立质疑要求；原始 `data_at_ms` 和 `expires_at_ms` 不变，读取不代表当前仍有效或有执行许可。[1.7.7 投影修正](DESIGN_RESEARCH_FINAL_DECISION.md)
