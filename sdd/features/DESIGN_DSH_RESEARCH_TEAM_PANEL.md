# DSH AI Research Team 面板

原始需求 §18 与 AT-028 要求在 DSH 内观察 Agent 进度、市场分析、多空观点、策略报告及决策理由。已有八个研究角色和完整任务回执，`quant_get_research_team` 通过任务 ID 可查，但 Bybit 面板只能看旧的模拟决策日记。此增量复用 §9、AT-023 的研究流程。 [产品定义](DEFINE_BYBIT_AI_QUANT.md) · [团队设计](DESIGN_DSH_RESEARCH_TEAM.md)

## 取数与客户端边界

- 面板默认展示当前或最近启动的任务，也允许通过聊天工具返回的 UUID 查阅归档。最近任务索引使用独立原子文件，仅保存任务 UUID。旧任务仍可按原 ID 查询。索引写失败时保留本进程的最近任务和不可变任务回执。
- 复用团队任务、运行中的角色票据和校验后的报告。角色进度由当前实际状态推导。已开始但无终止回执且无运行状态的任务显示为未封存。过期的组合建议保持历史展示并明确标记。显示任务使用的实际模型与提供方。
- 仅在 Testnet Profile 通过 DSH 的认证同源 GET 返回只读投影。报告、证据引用和决策理由是限定大小的文本；浏览器只以文本节点呈现。原始新闻、源码、执行票据、内部快照及凭证都在投影之外。默认面板入口可读取历史，即使该 Profile 已关闭启动新研究的选项。
- 页面展开后才查询，自动刷新正在观察的任务，切换任务或合上面板取消请求和轮询。无可用状态、查不到任务或持久化证据损坏时显示对应状态。面板不改变研究进程、模型选择、图表条件及交易权限。

| 组件 | 文件 |
| --- | --- |
| 原研究状态与最近索引 | `lib/research-team.ts`、`lib/research-team-store.ts` |
| 同源 GET 与显示契约 | `host-research-panel.ts`、`research-panel-contract.ts`、`index.ts` |
| 面板与翻译 | `client-research.ts`、`client-research-strings.ts`、`client.ts`、`client-assets.ts` |
| Verify Gate | 团队夹具、Client 与 SSR、临时官方 Web Profile、Bundle 生命周期、双语 README 和 Build Report |

同一团队服务负责报告事实，Browser 只消费固定显示契约。用确定性 DSH 测试角色验证活跃状态、八个角色和终止回执，以官方临时 Profile 验证登录边界、实际 Bundle 面板和已有研究记录读取。保持原 Model 与 Tool 入口的兼容性。本增量无新数据库迁移或模型提示。

## 1.7.7 终态建议与冻结初稿

`proposal` 只投影已完成任务的实际终态提案；运行中、失败或未封存任务返回 null。独立的 `provisional_proposal` 投影这些未完成任务中已校验的冻结初稿，供审查中或中断后的核查；不能回填到最终建议或统一 decision。已完成但缺失终态提案的任务同样没有最终建议。中英卡片分开命名，初稿明确不构成最终建议或交易授权，历史有效期原样保留。组合经理的草案回执可显示已接受，但不代表整个任务完成。[本轮设计与兼容规则](DESIGN_RESEARCH_FINAL_DECISION.md)
