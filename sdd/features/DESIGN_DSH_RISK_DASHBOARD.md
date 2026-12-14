# DSH 风控页

§18 和 AT-028 要求显示持仓、杠杆、日亏损和回撤限额、敞口、风险事件及紧急停止。现有系统卡和账簿提供部分状态。缺少风控专用的账户证据，AI 模拟配置与交易所所有者的实际限额也需明确区分。 [定义](DEFINE_BYBIT_AI_QUANT.md) · [停止审批](DESIGN_DSH_TESTNET_STOP_APPROVAL.md)

- 原生 Testnet 和 Mainnet 所有者通过既有观察凭证返回配置生效范围、持仓和杠杆上限、亏损和回撤上限，及绑定至本会话最新对账版的净敞口、总敞口、预留和损失。只展示已校验且在 30 秒内的账户证据。估值和权益缺失保留为空，当前保护状态和历史事件仍可查看。AI 模拟限额以独立来源展示。
- 风险事件最多 20 条，读取现有原生拒绝决策、应急事件和主网授权变化。只投影时间、事件类型、代码与可用标的，不暴露订单、凭证、授权摘要或任意原始事件负载。
- 紧急停止入口用 DSH `uiWorkspace.startSession` 准备明确环境的对话草稿。操作员发送后由现有 `quant_emergency_stop` 发起当前调用的一次性审批，独立控制能力与持久回执保持原流程。草稿保留已有内容，不自动发送。页面不从对账结果推断控制权限。
- 读取层在 `quant_data/risk_observation.py`、对账存储和两种原生所有者中。HTTP 契约由 FastAPI 生成 SDK。Host 与 Browser 使用单独的风控桥接和面板模块。无需迁移既有交易账本。

验收覆盖有权限与错误作用域、缺失和过期证据、精确读值、原有事件、浏览器草稿及已有审批沙盒。 [官方审批约束](https://raw.githubusercontent.com/deepseek-ai/deepseek-harness/dsh-v0.2.2-rc.5/packages/interaction/user-approval/README.md) · [官方草稿入口](https://raw.githubusercontent.com/deepseek-ai/deepseek-harness/dsh-v0.2.2-rc.5/packages/client/ui-workspace/src/client/navigation.ts)
