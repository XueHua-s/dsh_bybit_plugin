# 定期复核在 DSH 的证据与调度

市场观察服务用 `--review-schedule SYMBOL SHA256` 请求指定标的的一个复核计划。每次读取只取得该计划最新的已提交报告和经过验证的原策略数据。SQLite 或 PostgreSQL 继续使用已有只读模型库。按默认上限投影签名反馈的比较组，返回覆盖和其余比较组的数量。账户会话、原始持仓、报告自由文本和交易能力不进入 API。时间字段以 UTC 毫秒校验，证据仅在下一个窗口预期可用前视为最新。

DSH 使用 Python OpenAPI 生成的 SDK。手动任务可展示只读证据。`aiScheduledReviewEnabled` 在 Testnet Profile 中显式开启每分钟检查，后台只读路径可以独立于交易循环运行。任务认领使用从计划摘要和报告摘要推导的 UUID，复用已有不可改写的启动和终态记录。碰到重复或中断的认领记录，跳过该摘要，等待下一份报告。定时过程只有一个在途读取，销毁时中止并等待读取释放。每次后台启动使用触发它的原始证据快照。

后台任务复用现有研究团队，并禁止产生方向性委托方案。它不会使用自动交易工具或更改许可。手动研究保持已存在的行情、候选策略和风控门槛。团队提交及保存机制继续由原有实现管理。

## LLM Prompts

手动研究使用 `research-team-v4`，后台复核使用 `research-team-scheduled-v6`。策略角色收到固定结构的模型误差、回放、签名覆盖和策略比较组。结构化提交须引用 `strategy`，Host 再将该轮次的完整证据摘要写入策略报告。当前行情和过往复核的相似性是检验条件。停用、权重、因子或参数均作为研究建议。组合经理沿用观望 JSON。证据缺失时通过结构化报告写明缺口。

首版提示在真实 DSH SDK 上遇到浏览器时区提示，情绪角色返回了澄清文本，Host 保存未完成终态。第二版在后台消息标明 UTC 毫秒格式和非交互任务约束。后台输入只保留当前公开行情、技术指标、资金费、持仓量、风控约束及钉住的复核。手动研究可继续读取新闻、讨论、外部仓库和实时策略目录。第二版的策略角色引用了证据键，但反复省略自由文本中的哈希片段。第三版由 Host 把已验证的完整摘要写入报告，模型只负责选择它使用的证据键和分析内容。

### v4 预测误差比较

实际 v3 研究员完成了证据引用和签名覆盖说明，但遗漏了预测基线比较。v4 使用同一份已证实的复核投影。Host 核对样本对齐，以等位十进制整数比较 MAE，把可读的比较和原始数值放在策略角色的证据开头。策略角色单独获得 `quant_submit_scheduled_review` 工具，提交现有分析字段及 `forecast_mae_relation`，Host 核验选择后把原值和关系写入封存报告。面板允许在旧记录中缺少该比较。

策略提示是单次结构化提交。输入是该轮公开行情、冻结评审和签名绩效聚合，输出是策略研究回执。范围解释采用同窗口的预测偏差。签名数据缺失时记录覆盖缺口，并继续提出可检验的研究。在实际安装的官方 SDK Profile 和既有本地 Qwen3-4B 上核验工具权限、误差关系、报告持久化及组合经理的观望。

### v5 可量化的后续研究检查

v4 实测缺少可测量的后续检查。v5 的策略提示接收由 Host 从封存报告推导的有限选项，提交一个数字编号和简短理由。Host 核对编号并保存完整条件。预测选项要求保持同一冻结模型及配对样本数，下一窗口第一条观测不早于本次标签成熟时间，以模型 MAE 低于训练均值为通过条件。签名数据不足时，覆盖选项要求在后续窗口看到完整覆盖和至少一笔已归属平仓。完整签名数据中的可比较组提供额外净收益检查，要求新的非重叠窗口、同一评审和开仓状态、至少原两组中较大的平仓样本数。恶化组以退化前收益为比较值，其余组以当前收益为比较值。

Host 的研究模块集中负责选项生成、封存投影及边界校验。选项和理由作为研究证据进入回执，面板呈现可测条件。这条路径使用既有 DSH 角色工具、研究账簿与原生定期复核投影，组合经理继续通过观望工具提交。实际模型验证包含缺签名反馈时的选项选择，并核对选项、理由和完整回执。

### 后续研究结果核验

后台轮询先核对最新的合格证据，再决定启动研究团队。核验从已完成的原终态回执读取条件，用新报告的标的、计划摘要和窗口核对归属。预测比较要求相同冻结版本和样本数。签名比较要求完整覆盖，按原评审、策略版本和开仓状态匹配样本。达到观察门槛后才能判断通过或未通过，净收益门槛使用精确十进制比较。启动期间模型可用性与结果核验独立。

继续使用不可改写的文件账簿。结果追加到同一任务 ID 的独立事件，并绑定原终态摘要与新证据摘要。并发写入时第一个可持久化的合法结果生效。目录按流读取，只有报告集合或目录变化时重新核对。中断或写入暂时失败的核验重试。读取结果时重新验证归属；面板保留原条件并呈现待核验、观察结果或结果读取失败。已归档的 v5 条件可直接进入核验。此路径仅处理研究证据，并沿用既有研究提示版本。

### v6 将核验结果纳入后续分析

合并核验与证据投影的目录遍历。Host 只选同计划及标的、在当前复核观测范围内的合法结果。每个策略轮次携带最近最多三项证据。预测结果使用匹配的冻结模型。同一后窗和同一检查对象的重复比较使用最新计划。已封存的指标、检查门槛及标识进入提示，旧模型的理由与摘要留在原回执。目录变更或瞬时持久化失败会触发重读，正式回执以该轮次已绑定的证据为准。

v6 的策略提示是单次工具提交。有证据时提交一个轮次内编号、与证据一致的分类，以及对本轮选定的研究检查有何影响。无证据时三项为空。Host 保存完整引用和限长分析及当轮证据，面板链接到原任务。定期组合经理使用专门的观望提示，直接提交既有的四字段工具回执。验证覆盖旧结果读取、交叉范围与未来时间拒绝、编号和分类校验、提示隔离、安装版实际模型引用。

## File Manifest

| 位置 | 用途 |
| --- | --- |
| `python/packages/quant-data/src/quant_data/model_evidence_store.py` | 限定单份读取并提供验证后的计划文档。 |
| `python/apps/quant-engine/src/quant_engine/research_scheduled_review.py` | 签名复核与模型指标的只读投影及明确范围。 |
| `python/apps/quant-engine/src/quant_engine/{bootstrap,api,research_lab_api}.py` | 操作员配置、认证路由和既有只读模型库。 |
| `python/apps/quant-engine/src/quant_engine/{research_model_review,research_model_schedule}.py` | 共用资料成熟时钟。 |
| `packages/ts/quant-api-client/src/{research-contract,research-lab,generated/*}.ts` 及对应 OpenAPI | 生成契约、响应校验和调用。 |
| `apps/dsh-plugin/src/{host-tools-research-team,host-scheduled-research,index}.ts` 和 `cordis.patch.yml` | 手动和后台复核的真实 Host 入口。 |
| `apps/dsh-plugin/src/lib/{research-team,research-team-agent,research-team-contract,research-follow-up}.ts` 和 `apps/dsh-plugin/src/prompts/bybit-quant/research-team-scheduled-v6.ts` | 证据绑定、一次认领、同样本误差比较、后续研究检查、已核验结果引用和后台提示。 |
| `apps/dsh-plugin/src/{host-research-panel,research-panel-contract,client-research,client-research-strings}.ts` | 面板显示复核窗口与证据摘要。 |
| `apps/dsh-plugin/src/lib/{research-follow-up-result,research-follow-up-tracker,research-follow-up-evidence,research-team-store}.ts` | 核验条件、保存结果证据、限制证据投影、重启和并发保护。 |
| `python/apps/quant-engine/tests/{test_research_scheduled_review_api,test_service}.py`、`apps/dsh-plugin/test/research-team{,-fixture,-scheduled,-scheduled-submission}.ts`、`apps/dsh-plugin/test/client-research.ts`、CI | 数据库、权限、OpenAPI 路由范围、调度、报告验证、证据传播和进程恢复。 |
| `python/apps/quant-engine/tests/{test_bybit_owner_process,test_bybit_strategy_adjustment_process}.py` | 全仓复验中出现两处子进程退出等待超时。测试外层允许 15 秒完成导入、原有启动超时及退出，业务断言继续检查保护状态和拒绝结果。 |
| `README.md`、`README.zh-CN.md`、研究运行手册、`sdd/reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md`、最终审计 | 配置和实际验收。 |
