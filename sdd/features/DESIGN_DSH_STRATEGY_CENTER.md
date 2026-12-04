# DSH 策略中心

原始需求 §18 与 AT-028 要求策略库、版本、运行状态、策略切换记录、权重、回测报告和候选算法。当前 DSH 只有对话工具。Python 运行进程分别保留策略目录、归档回放、受保护的 Testnet 授权及策略请求和研究候选，但浏览器缺少受控的读取契约。 [产品定义](DEFINE_BYBIT_AI_QUANT.md) · [策略工具设计](DESIGN_DSH_STRATEGY_TOOLS.md)

- 策略库和每个版本的参数、策略状态以及已完成 Nautilus 回测复用当前引擎的 `catalog`、`detail`、`performance`。回测按具体策略版本和归档读取。未测量的组合保持明确状态，展示请求只读取回执。
- 研究服务为候选提供最近 12 条的只读索引。只从既有带摘要校验的候选记录投影版本、数据、参数及独立验证状态。冻结候选、审批状态与运行版本由各自的来源提供。
- 原生 Testnet 观察接口提供当前已授权的策略版本和最近 12 个带计划回执的策略请求。按当前 session 过滤。每条记录返回核验过的选择版本、原权重及计划权重，以及原生订单与反向订单的对账状态。授权版本、计划权重和成交状态分别显示；当前没有执行授权时仍可读取历史。复用现有 SQLite 迁移后的记录，新增端点无写入或调单能力。
- 通过当前生成 SDK 及受 DSH 认证的 GET 渲染三个来源。研究目录与原生观察可分别降级。未配置、有错误、未测量和已读取但无记录的状态分别保留。图表过滤、观察列表和 Agent 的运行状态无须参与取数。文字一律以文本节点显示。

| 层 | 主要文件 |
| --- | --- |
| 证据读取 | `quant_data/research_artifacts.py`、`quant_data/native_strategy_store.py` |
| 受控 API | `research_lab_api.py`、`research_lab_models.py`、`bybit_strategy_history.py`、`bybit_status_api.py`、`bybit_status_server.py` |
| 契约 | 引擎及 Testnet OpenAPI、生成的 TypeScript SDK 和校验模块 |
| DSH | `host-strategy-center.ts`、`strategy-center-contract.ts`、`client-strategy-center.ts`、翻译和接入 |
| 验收 | 数据边界、SDK、Host、实际 DSH Web Bundle 与双语 README |

验证同一策略的不同版本、候选摘要、同一账户 session 的历史隔离、无授权时的状态、历史断点及过期源、缺失回测和不完整数据。使用归档 Testnet 或合成记录验证，本增量不改变研究或交易运行权限。
