# 终验循环台账

日期：2026-12-03，新加坡时间。用途是在目标需求达到完成条件时逐项终验，并在发现问题后按同一证据条件复核。本文件只建立人工审查台账，不新增产品自动化、交易授权、审批或研究成绩。

原 §25 的清单取自仓库中[脱敏原范围审查](ORIGINAL_SCOPE_AUDIT_2026-11-17.md)的“25. 最终验收标准”，保留工程 8、Bybit 7、量化 8、AI 7、交易 8，共 **38 条**，按原顺序固定为 `F25-01` 至 `F25-38`；后续补证不重编号、不合并条目。需求解释仍以[项目 Define](../features/DEFINE_BYBIT_AI_QUANT.md)及用户后续明确决定为准，历史报告中的旧缺口不能覆盖新证据，新实现也不能自行删减原要求。

## 聊天评测入口更正

复查 1.7.5 D 的普通聊天驱动时发现，驱动直接向 DSH 提交了缺少 `id` 与 `role` 的消息。两版官方宿主实测均显示，按正式桌面流程构造的用户消息能绑定本轮仓库目标，读错仓库时会拒绝请求并提示正确目标。原有 0/4 保留为旧驱动的观测值，其输入不符合桌面消息契约。修正入口后的逐题结果与产品自身的 Agent 消息修复见[后续验收](ACCEPTANCE_1_7_6_2026-12-03.md)。

## 本轮输入和判定口径

首次评审回执 G0：`pnpm run check` 退出 0；Python 1,109 passed / 57 skipped；独立 PostgreSQL 53 项通过。首轮独立抽验核对归档六项 Skill 与源码逐字一致、命名工具可注册、五项研究/表单/UI/恢复测试退出 0，确认普通研究九角色、旧记录不推定反方认可、定期研究保持零敞口。这里引用这些已报告结果；编制本台账没有重新执行全部主门，也没有实时查询远端 CI。跳过项不得当成通过，PG 与扩展测试不得与全套计数简单相加来冒充覆盖率。

下表“已证”均指写明的版本、样本和环境范围，不等于整项原要求全范围关闭。“待项”为空也必须经过独立复核；缺失、未到期、拒绝和负收益保留原状态，不用已有代码或测试数量填补。

**当前候选为 Bundle 1.7.8、引擎 0.4.1。** 在 1.7.7 的 GitHub 归档上，用 Testnet Profile 打开的普通图表只标明交易环境，未显示其实际读取的主网公开价格来源。1.7.8 在价格旁标注公开行情来源，并区分缓存和更新；缺失报价或未知来源时显示相应状态。两个官方宿主的临时 Profile 已用最终本机归档验证升级、恢复、回滚及卸载。[本轮实测](ACCEPTANCE_1_7_8_2026-12-04.md)

**上一轮为 Bundle 1.7.7、引擎 0.4.1。** 1.7.6 的 GitHub 下载包在真实超时任务上暴露出初稿被作为决策返回的问题。1.7.7 本机归档在两版官方宿主上完成升级、回滚和卸载，浏览器与独立请求处理器都用同一组已封存任务复验。按 ID 查询未完成任务得到 409，最近任务的决策为空，双语界面保留冻结初稿及原到期时间。已完成的历史提案保留原返回值。[本轮验收](ACCEPTANCE_1_7_7_2026-12-04.md)

**此前本机构建为 Bundle 1.7.6、引擎 0.4.1。** 两版官方 Plugin Manager 均已从保留的 1.7.5 D 归档升级到 1.7.6、重启、回滚并卸载，每阶段的 17 份私有测试文件一致。1.7.6 浏览器完成 18 次仓库查询，返回的 68 条文件记录有 67 条匹配，1 条因上游不可用被明确标出。前版 §17 的 27 项指定工具均有实际成功调用。固定研究团队场景和普通聊天成绩各按相应版本、模型及真实入口记录。发布裁定继续追踪 X1 至 X5。[本轮交付与消息验收](ACCEPTANCE_1_7_6_2026-12-03.md) · [前版 27 项工具矩阵](evidence/official-scope-1.7.5d-2026-12-03.json)

**Bundle 1.7.4 和引擎 0.4.1** 复核命名仓库的实际来源、许可证和公开行情响应。1.7.3 的两道聊天原题、独立新题、异常行情样本及正式安装回归可从[本轮验收](ACCEPTANCE_1_7_4_2026-12-03.md)查阅。

**Bundle 1.7.3 和引擎 0.4.1** 的实装复核发现了目录说明、运行状态及配置入口的三个用户可见问题。各自的旧包反例和最终归档记录见[本轮验收](ACCEPTANCE_1_7_3_2026-12-03.md)。

**Bundle 1.7.2 和引擎 0.4.1** 的[历史验收](ACCEPTANCE_1_7_2_2026-12-03.md)记录了研究角色回执的反例、修正后双语实装复验，以及原生回放的负收益。

**Bundle 1.7.1 和引擎 0.4.1** 的[本轮验收](ACCEPTANCE_1_7_1_2026-12-03.md)补查窄屏账户表的真实可读性。上一轮以 **Bundle 1.7.0 和引擎 0.4.1** 验证安装、界面、凭证、数据库与公开行情恢复。下方的材料号保留各轮历史输入。当前实测、未通过项和复验命令可从[1.7.0 综合验收](ACCEPTANCE_1_7_0_2026-12-03.md)查阅。

初次循环的归档为 **1.5.1**，归档摘要 `sha256:5f31e4fbf91d97c08a14c99afe2c1f4cf18a9e0f017b79588fc8023d9f316f85`。源代码 head、六个 wheel、提示/模型、研究输入与时窗分别记录，不能用相同版本号代替相同内容。

## 材料索引与可重跑入口

| 材料号 | 可复核材料 |
| --- | --- |
| M1 | [本轮综合验收](ACCEPTANCE_2026-12-03.md)，含工程、真实模型、账户、环境及限制 |
| M2 | [精确包双运行时生命周期](BUILD_REPORT_DSH_LIFECYCLE_1_5_1_2026-12-03.md)、[脱敏机器回执](evidence/dsh-lifecycle-1.5.1-2026-12-03.json)、[安装版 Web 交互](BUILD_REPORT_DSH_WEB_1_5_1_2026-12-03.md) |
| M3 | [策略库验证矩阵](STRATEGY_VALIDATION_MATRIX_2026-11-29.md)、[冻结质量审查](STRATEGY_QUALITY_REVIEW_2026-12-02.md) |
| M4 | [因果选择器研究](BUILD_REPORT_CAUSAL_SELECTOR_STUDY_2026-12-03.md)、[v4 完整复跑索引](evidence/selector-study-native-2026-12-03-v4-evidence.json) |
| M5 | [经济准入及旧证据兼容](BUILD_REPORT_STRATEGY_ECONOMIC_ADMISSION_2026-12-03.md)、[审批/回滚手册](../../docs/runbooks/strategy-research-approval.md) |
| M6 | [冻结论点与独立反方](BUILD_REPORT_RESEARCH_THESIS_CHALLENGE.md)、[已有经济验收设计](../features/DESIGN_STRATEGY_ECONOMIC_ACCEPTANCE.md) |
| M7 | [精确 1.5.1 五项真实模型评测](evidence/research-challenge-qwen-1.5.1-2026-12-03.json)；M1 解释固定模型、受控行情与失败旧稿 |
| M8 | [组合目标](BUILD_REPORT_PORTFOLIO_ALLOCATION.md)、[策略切换](BUILD_REPORT_TESTNET_STRATEGY_TRANSITIONS.md)；实际净值贡献另见 M4 |
| M9 | [确定性风控](BUILD_REPORT_QUANT_RISK.md)、[原生风险账簿](BUILD_REPORT_TESTNET_NATIVE_RISK_BOOK.md)、[应急停止](BUILD_REPORT_TESTNET_EMERGENCY_STOP.md) |
| M10 | [原生 Testnet owner](BUILD_REPORT_TESTNET_NATIVE_OWNER.md)、[私有流](BUILD_REPORT_TESTNET_PRIVATE_STREAM.md)、[对账](BUILD_REPORT_TESTNET_READ_RECONCILIATION.md)、[条件退出](BUILD_REPORT_TESTNET_CONDITIONAL_EXITS.md) |
| M11 | [Demo 原生能力](BUILD_REPORT_NATIVE_BYBIT_DEMO.md)、[Demo 退出夹具](BUILD_REPORT_BYBIT_DEMO_POSITION_EXITS.md) |
| M12 | [Testnet 操作边界](../../docs/runbooks/testnet-reconciliation-owner.md)、[Demo 操作边界](../../docs/runbooks/demo-reconciliation-owner.md)、[Mainnet 操作边界](../../docs/runbooks/mainnet-reconciliation-owner.md) |
| M13 | [事前冻结前向名单](BUILD_REPORT_RESEARCH_FROZEN_COHORT.md)、[未成熟时窗回执](evidence/forward-cohort-progress-2026-12-03.json) |
| M14 | [主网私有连接](evidence/mainnet-private-channel-2026-12-03.json)、[保证金预演](evidence/mainnet-margin-preview-2026-12-03.json)；限 M1 描述的已授权只读/预演范围 |
| M15 | [控制与 Agent API](BUILD_REPORT_CONTROL_AND_AGENT_API.md)、[AI 与 UI 决策边界](BUILD_REPORT_AI_DECISION_UI_BOUNDARY.md) |

命令均为**复核入口，不是已在本台账执行的命令**。只在隔离临时目录、匹配的运行时及 Demo/Testnet/Mock 夹具中使用；不读取凭证内容，不把真实交易 owner 命令混入通用重跑。

| 入口号 | 重跑方法 |
| --- | --- |
| K1 | 同一源码 SHA 执行 `pnpm run check`，保留分命令退出码、跳过原因和依赖/secret 扫描；原 Define 的 `pnpm run verify` 继续保留，但它不是完整外部产品验收。 |
| K2 | `pnpm exec nx show projects --json` 与 `pnpm exec nx graph --file=<临时目录>/nx-graph.json`；核对真实项目及依赖边。 |
| K3 | `pnpm --dir apps/dsh-plugin run bundle:check --archive "$FINAL_ARCHIVE"`；安装、回退、卸载和 Web 操作按 M2 的精确归档隔离步骤重跑，不改现用 Profile。 |
| K4 | `python/.venv/bin/python -m pytest -q -p no:cacheprovider <测试路径>`；表中短测试名位于 `python/apps/quant-engine/tests/`，包测试目录另写全路径。外部 PG/扩展环境选择沿用 M1 配置。 |
| K5 | `node apps/dsh-plugin/test/<名称>.ts`，采用 M2/M7 声明的 Node 及构建输入；测试文件名在各行给出。 |
| K6 | `quant-engine-research selector-study-replay --study "$FROZEN_STUDY" --input <归档> ...`，完整八输入与两成本 argv 见 M4；使用匹配 wheel/source manifest，不能截取赢家或修改旧封印。 |
| K7 | 归档内既有 `eval:research-team` 入口，采用 M7 的确切模型权重、提示、情景、证据及预算；缺少匹配模型时标未重跑，不用模型桩充当真实推理。 |
| K8 | 只读查询 `gh pr view 1 --json headRefOid,statusCheckRollup`，并查相应 `gh run view <run-id> --json headSha,conclusion,status,event,workflowName`；另核对实际 checkout SHA 与产物清单，不复用别的 head 的绿灯。 |

## 原 §25：逐条循环台账

### 工程（8 条）

| 稳定编号 | 原条目能力（保留原文） | 材料/重跑入口 | 当前可证范围 | 外部待项或关闭条件 |
| --- | --- | --- | --- | --- |
| F25-01 | 正式 Nx + pnpm Monorepo | M1；K1/K2 | 已报告发现 9 项目、9 内部边及锁文件安装成功 | 同一 head 的图、锁与 CI 复核；不接受根目录伪单项目 |
| F25-02 | TypeScript 严格类型检查 | G0；K1 的 typecheck、typecheck:tests | 本地主门退出 0，包含生成 SDK 与测试类型入口 | 精确 head 的日志及无新增豁免核对 |
| F25-03 | tsdown 正常打包 | M1/M2；K1/K3 | 1.5.2 Host/Client 打包并逐文件比对，正式归档锚点见本轮复验 | 新运行时 JS/归档变化须重新构建并验精确产物 |
| F25-04 | Oxlint / Oxfmt 检查通过 | G0；K1 的 lint、format:check | 本地主门通过，历史失败另留档 | 复核最终 head 的分命令退出码，不拿缓存摘要替代日志 |
| F25-05 | Python uv Workspace 正常 | M1；`uv lock --project python --check` | 工作区锁及六个交付 wheel 隔离安装有记录 | 六 wheel 摘要与本次 source/dependency manifest 绑定 |
| F25-06 | Ruff / Pyright / pytest 通过 | G0/M1；K1/K4 | 1.7.6 本地 `pnpm run check` 退出 0，Python 1,187 passed、83 skipped。分环境的 PG 和可选扩展另见对应 CI | 每个 skip 对应环境/未证范围；同 head 重跑，不能算全部已测 |
| F25-07 | CI 完整运行 | M1、K8 | 1.7.5 的三项必需作业通过，非阻塞 Testnet 行情在 GitHub 返回 403。[对应运行](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/47115433194) | 1.7.6 以本提交的工作流、实际检出 SHA、父提交、上传作业和下载包逐项核验。[草稿检查](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1/checks) |
| F25-08 | DSH 插件正常安装 | M2、K3 | 1.7.5 D → 1.7.6 → 重启 → 回滚 → 卸载在两版官方 Profile 通过，设置、加密凭证及用户文件保留。[实装回执](evidence/bundle-install-1.7.6-2026-12-03.json) | 日常带代理的 1.4.10 依用户选择保留，现场测试使用隔离 Profile。 |

### Bybit（7 条）

| 稳定编号 | 原条目能力（保留原文） | 材料/重跑入口 | 当前可证范围 | 外部待项或关闭条件 |
| --- | --- | --- | --- | --- |
| F25-09 | 用户可以直接连接自己的 Bybit API | M1/M12/M14；K4 `test_bybit_mainnet_preflight.py`，K5 `oauth-managed` | API/OAuth 连接与隔离边界有测试，指定主网只读接口/WS 已有现场回执 | 实际用户身份、环境和执行权限分别准入；Demo 私有凭证待项 X2 |
| F25-10 | 能动态读取交易品种 | M1/M2；K5 `ai-universe`，K4 `test_market_instrument_metadata.py` | 目录分页、交易状态、精度及读取失败有公开实测。品种与观察列表按其环境读取公开目录，普通图表另行标注其价格来源 | 新类别、目录不完整或规则变化须复验，不能退回静态默认名单 |
| F25-11 | 能选择一个或多个币种 | M2/M15；K5 `client-instruments`、`ai-universe` | UI 显示筛选及 AI 候选集分离；双标的冻结研究有记录 | 界面选择不成为交易参数；更大集合另验容量、预算与相关暴露 |
| F25-12 | 能获取实时行情 | M1/M2/M10；K4 `test_public_market_stream.py` | 公开 ticker、蜡烛、流消费、过期、恢复及切换有实测。1.7.7 现场复现了图表缺少来源的问题。[1.7.8 双语价格与交易环境复验](ACCEPTANCE_1_7_8_2026-12-04.md) | 数据新鲜度、积压和所需深度随环境另验，不以历史 K 线代替实时盘口 |
| F25-13 | 能读取账户和持仓 | M1/M14；K4 `test_bybit_private_stream.py` | 指定主网签名余额/持仓/挂单读取、私有认证及正常关闭有回执 | 不充当执行准入、真实 Demo 私有证明或完整成交账本证明 |
| F25-14 | 能管理订单 | M10/M11；K4 `test_bybit_owner_process.py`、`test_bybit_conditional_exit.py` | 原生提交/撤销/条件退出/幂等/对账的受控流程已测 | **未关闭**：真实获准账户的成交、撤销、只减仓及恢复链，见 X1/X2 |
| F25-15 | 能处理网络和交易所异常 | M2/M10；K4 `test_bybit_owner_process.py`，K5 `oauth-managed` | 限流、超时、未知结果、重连和对账夹具；包内冷却已测 | 真实成交后的断连/恢复现场仍待，不能把拒单当成交后恢复 |

### 量化（8 条）

| 稳定编号 | 原条目能力（保留原文） | 材料/重跑入口 | 当前可证范围 | 外部待项或关闭条件 |
| --- | --- | --- | --- | --- |
| F25-16 | 有真实可运行的策略库 | M3/M4；K4 `test_builtin_strategies.py` | 19 默认小时策略及特殊数据路径有运行证据，含失败和空结果 | 每个家族按适配数据/容量验收；可运行不等于有盈利优势 |
| F25-17 | 有统一策略接口 | M3/M5；K4 `test_strategy_registry.py` | 元数据、配置、生命周期与 ready/目标接口受统一验证 | 新版本/模型和外部代码需复验合同与隔离，不能直接加入可执行名册 |
| F25-18 | 有回测系统 | M3/M4；K4 `test_research_history.py`，K6 | 同归档、原生事件撮合、费用/资金费与指标可复算 | 历史规则/盘口缺失保留限制；不得把合成深度称历史成交质量 |
| F25-19 | 有市场状态识别 | M10；K4 `test_strategy_selector.py`、`test_testnet_market_regimes_process.py` | 因果闭合行情分类、异常拒绝与状态证据有测试 | 历史 candle 无法核验实时 top-of-book 全部条件；新状态须预定范围 |
| F25-20 | 有动态策略选择 | M4/M5；K4 `test_research_selector_study.py`，K6 | 真实选择器按小时含弃选/滞后/切换重放；非正净分不入选 | 当前样本组合亏损，**研究方法通过、盈利/部署优势未通过**；前向见 X3/X4 |
| F25-21 | 有策略组合和目标仓位计算 | M8/M4；K4 `test_portfolio.py` | 目标规划/安全切换及标的净 P&L、实际权重/回撤贡献可核对 | 净额/部分成交下家族批次归因不可识别；投票权重不当真实风险分散 |
| F25-22 | 有风险管理 | M9/M15；K4 `test_bybit_emergency_control.py`，包 `python/packages/quant-risk/tests` | 确定性 veto、限额、应急停止及授权边界在受控路径可证 | 不批准增资、扩大风险或越过身份/余额/精度；真实运行范围需独立验收 |
| F25-23 | 有算法研发和验证机制 | M5/M6；K4 `test_research_economics.py`、`test_research_approval_process.py` | 隔离、留出、控制组、后续 folds、paper 证据、审批/重载与旧哈希有拒绝回归 | 具体候选仍需完整原始证据和前向成熟；研究结果不能自行成为交易准入 |

### AI（7 条）

| 稳定编号 | 原条目能力（保留原文） | 材料/重跑入口 | 当前可证范围 | 外部待项或关闭条件 |
| --- | --- | --- | --- | --- |
| F25-24 | 多 Agent 能正常协作 | M6、M7、K7 | 两款宿主的六条受控消息路径通过。相同的五个场景中，真实 Qwen3-4B 在 GitHub 的 1.7.6 包获 2/5，三题超时；在 1.7.7 包获 5/5，三题完成九角色研究，另两题按预期在分派前终止。 | 1.7.7 普通聊天完整有据的首次正例为 0/4。所测模型对引用与许可判断的可靠性仍有缺口。[逐项结果](ACCEPTANCE_1_7_8_2026-12-04.md) |
| F25-25 | AI 能分析用户指定币种 | M2/M7；K5 `ai-universe`、`client-research`，K7 | 指定标的、环境/时效匹配、双语查询及受控数据真实推理可证 | 不推定所有币种/市场/模型均有效；缺数据必须弃选或标缺失 |
| F25-26 | AI 能根据市场状态选择策略 | M6/M7/M15；K5 `research-team`，K4 `test_strategy_selector.py` | AI 可给研究选择/零敞口提案，代码侧仍校验研究可用列表与风控；实际执行另需独立审批 | AI 提案不替代确定性选择、经济准入及独立执行授权 |
| F25-27 | AI 能解释策略变更 | M2/M6/M10；K5 `client-research` | 1.7.7 的本机包与 GitHub 下载包都在相同的封存历史任务上区分最终建议与冻结初稿。过期标记、理由和证据可读。 | 旧版合法历史仍按其原有证据显示。策略变更解释需要可追溯的实际决策。[同一记录的跨版回归](ACCEPTANCE_1_7_7_2026-12-04.md) |
| F25-28 | AI 能研究候选算法 | M5/M6/M7；K5 `research-team`，K4 `test_research_approval_process.py` | 候选提案与隔离验证、真实模型反方、旧失败记录均有证据 | 新算法需单独验证/许可/审批；上游便利不构成自动执行许可 |
| F25-29 | AI 不能绕过风控 | M9/M15/M7；K5 `trade-cutover`、`research-team` | 可用工具隔离、恶意材料/越权输入拒绝及确定性 veto 已测 | 每次工具/schema/Agent 权限变更重验；不得用模型置信度放宽硬限制 |
| F25-30 | AI 不能直接获得 API Secret | M2/M15；K5 `oauth-managed`、`research-team` | Owner/Vault 与研究角色分离、脱敏和注入夹具在已测路径可证 | 只核验权限合同/脱敏结果，不读取秘密；日志/导出/新工具随 head 再扫描 |

### 交易（8 条）

| 稳定编号 | 原条目能力（保留原文） | 材料/重跑入口 | 当前可证范围 | 外部待项或关闭条件 |
| --- | --- | --- | --- | --- |
| F25-31 | 支持历史回测 | M3/M4；K4 `test_research_history.py`，K6 | 冻结原始输入、native 填单与损益/费用轨迹可重放 | 历史样本非前向；负收益保持负值，不能调口径称盈利通过 |
| F25-32 | 支持内部模拟交易 | M1/M5/M7；K4 `test_paper_process.py` | 内部模拟、原生 paper 成交与证据链、恢复有受控记录 | paper 成交不等于 venue fill；普通研究提案及 scheduled 零敞口另列 |
| F25-33 | 支持 Bybit Demo | M11/M12；K4 `test_bybit_demo_owner_process.py` | Demo 原生夹具/隔离 DB 流程与实际 public 端点可证 | **未关闭**：真实 Demo UID 的签名账户/持仓/挂单与私有订单现场证据 X2 |
| F25-34 | 支持 Bybit Testnet | M10/M12；K4 `test_bybit_owner_process.py` | public、原生 owner 夹具及真实拒单路径有记录 | `10024` 不是成交；获准账户的成交、退出/恢复现场仍待 X1 |
| F25-35 | 经用户授权后支持 Mainnet | M1/M12/M14；K4 `test_bybit_mainnet_preflight.py` | 已授权只读、私有流及保证金预演；执行准入仍拒绝过宽权限 | **未关闭**：独立账户绑定和合规执行准入后才谈实际操作；不为验收补交易 |
| F25-36 | 所有真实订单可追踪 | M10/M14；K4 `test_bybit_position_attribution.py`、`test_bybit_owner_process.py` | 持久 ID、订单/成交/持仓归因与未知结果对账在夹具中可证 | 真实成交→仅减仓退出→故障恢复的同订单证据仍待；预演无订单不充抵 |
| F25-37 | 所有策略支持回滚 | M5/M8/M10；K4 `test_strategy_registry.py`、`test_bybit_strategy_transitions_process.py` | 枚举 27 个出厂版本，均处研究状态且各只有一版；不存在的审批回滚均被拒绝。另用有历史的审批复验恢复和重载 | 按策略 ID×版本×环境枚举覆盖；包回滚不等于全部策略/在途头寸回滚 |
| F25-38 | 所有风险事件可审计 | M9/M10/M15；K4 `test_bybit_emergency_control.py`、`test_bybit_owner_process.py` | 旧包连续保护会丢失首因。修复后的 data 0.1.1 / engine 0.2.1 安装包在两次独立运行中均保留两因、时间、前态和重启可读记录 | 全环境事件枚举、保留/恢复及真实成交后的审计链仍须逐证闭合 |

## 审查如何形成可终止的循环

采用上游固定提交 `121265d` 的方法原则，并以已有 M4/M6 设计落实本地合同：

- [thesis-review](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/thesis-review/SKILL.md)：反方基于同一封存提案及证据 ID 独立判断，记录认可、反驳和不能判定的点。本地已采用独立反方；按学科轮换、pre-mortem 和 consensus 检查只是上游扩展参照，**不是新增本地原 MUST**。
- [performance-comparison](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/performance-comparison/SKILL.md)：同标的/日期/窗口/指标比较，缺值明确留空。本地再固定资金、延迟、费用、资金费及 cash/passive/default 控制；压力情景重选路径与固定交易路径成本敏感性分开。
- [portfolio-review](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/portfolio-review/SKILL.md)：按实际价值权重、相关性及风险贡献评估组合。本地采用可对账净值贡献，无法识别的家族归因明确保留；不照搬其特定美股基准或再平衡假设。

每轮固定执行以下顺序；这是人员/Agent 的交付纪律，不是新产品任务调度器：

**审查只读 → 实现另人 → 同一条件重跑 → 独立复核。**

1. **只读审查**：独立审查者锁定源码 SHA、PR head、归档/wheel SHA、模型/提示版本、原始输入与时窗。按 `F25-*` 写发现，不改实现、旧归档、审批或账户；允许隔离临时复算，禁止秘密内容进入上下文。
2. **实现另人**：协调者将发现交给不同实现者，先写可证伪的失败条件、受影响编号和最小改动范围。需求冲突先记录 drift；不得以现状倒改原要求，不让审查者自己改后自己验。
3. **同条件重跑**：使用同一输入/成员全集/成本/延迟/随机种子/模型/预算及环境，先重现失败再复验。改变条件必须新版本封存并说明差异，保留旧失败；新结果不可覆盖原 SHA/时窗。
4. **独立复核**：由非实现者核对结果、退出码、日志和实际入口，逐项关闭或驳回发现，再检查新改动造成的回归。关闭意见必须引用证据 ID/摘要和对应 `F25-*`；文字总结不替代原始回执。

每个发现至少记录：`轮次/发现号 → F25编号 → 反例及失败条件 → 实现者 → 源码/产物/输入摘要 → 时间与环境 → 实际命令/退出码/skip → 独立复核人 → 结论/下一触发`。研究失效条件另写标的/环境、可观测指标、阈值、到期与观测允许窗；无匹配观测时保持 pending/expired_unknown，不补采窗外价格制造结论。

### 终局触发与停止条件

当实现者声称目标需求已完成、PR head/依赖/权限/提示/归档发生变化、或外部证据到期可取得时，启动对应行复核；源或产物变化使受影响旧通过失效，但不销毁旧证据。

终局同时要求：38 条均按原范围关闭；没有未处置实质发现；必须 CI 与**当前 PR head** 绑定成功，并记录 run ID、事件 head 和实际 checkout SHA；若展示的是 merge SHA，需明确证明它对应当前 head，否则待验。安装/UI/模型/生命周期使用同一被声明归档 SHA；六 wheel、源码/依赖 manifest、数据与评测时窗也匹配。旧 head 的绿灯、缓存摘要或同名版本不满足这些条件。

出现新的实质反例、源/产物不匹配、必须检查失败/未运行时，停止发布判断，回到对应发现的实现与复核。没有新改动、新证据或到期条件时，不反复刷测试、调留出参数或重发请求寻求“绿灯”。仅剩外部待项时停止该路径执行，标明下一可触发条件；可以结束本轮交付，**不能宣布全部目标完成**。

## 外部与经济结果单列

工程/功能机制与具体策略的经济准入分开判断。正确拒绝亏损候选可以证明拒绝逻辑，但不能证明盈利或授予部署资格；X4 不给原 §25 新增“保证盈利”的要求，也不要求把有效的淘汰结论反复优化成正收益。

| 待项号 | 关联编号 | 当前状态及下一触发 | 不得替代的证据 |
| --- | --- | --- | --- |
| X1 真实成交/退出/恢复 | 14/15/34/35/36/38 | Testnet 有 `10024` 拒绝；主网读取/WS/保证金预演不产生真实成交。仅在既有独立授权、账户绑定、权限/余额/精度/风控均满足且实际有相应证据时再审；本台账不发单。 | 夹具、paper、无订单的预演、拒单或只读 WS 都不是 venue fill，也不是成交后恢复 |
| X2 Demo 私有现场 | 09/13/14/33 | 实际 Demo public 可用，私有 UID/凭证与签名接口现场待验。只有正确 Demo 环境的独立授权及脱敏私有回执到位才重审。 | 主网 OAuth、public 行情、Demo Mock 不充抵 Demo 私有验收 |
| X3 冻结前向成熟 | 20/23/31/32 | 新加坡时间 12 月 4 日 05:00，两标的各有 102/122 根已收盘小时线。两次公开采集逐字相同，原生收集器返回 `cohort_window_open`。12 月 5 日 01:00 收盘后按原定义对完整行情重放。[本次采集](evidence/dashboard-market-source-1.7.8-2026-12-04.json) | 完整前向的评分须有两个品种全部已收盘的数据。 |
| X4 盈利/相对优势 | 16/18/20/21/23/31 | M4 动态组合两成本均亏损，基础约 −0.895%、重估成本约 −0.237%；方法可复核不代表盈利通过。新预先声明的独立证据按 M5 再评，可结论为淘汰/空仓。 | 不筛掉坏日期/空成交、不把置信度加成或票数当收益，不持续调同一留出直到变正 |
| X5 当前草稿提交与 CI | 01–08 及所有受改动行 | 1.7.7 草稿提交 `1e3fa06` 的五个作业均核对了合并提交，四项必需作业通过。已下载并核验 ZIP、六个 wheel、两份 SBOM、锁定清单和 Bundle。1.7.8 的分发验收按自身提交与归档核对。[1.7.7 实测](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/47189763247) · [当前草稿检查](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1/checks) | 各归档、提交和执行环境的验收结果分别记录。 |

这些待项不能倒逼用户入金、开仓、平仓、授权更多权限、关闭风控或启用 Mainnet。授权改变只是新的前提，不能替代结果；未授权或外部拒绝时保留未完成。负收益、弃选、未成熟与未知结果都是有效终止结论，不构成财务操作指令。

## 本文件自查与下一步

### 1.5.1 首轮复审实际发现

`F25-38` 在独立 SQLite 账本中出现可重复的反例。原生引擎先后报告订单准备失败和读取对账失败，第二次保护状态写入后，第一项原因已无法从数据库找回，当前保护时间也停在此前激活账户的时间。相同测试复现两次。出厂的 27 个策略版本均处于研究状态，每个只有一个版本。正常命令对 27 项都正确拒绝回滚到一个从未存在的审批修订。另一个通过正常审批路径的运行夹具验证了恢复上一修订及重新加载审批名册。[修正前保护记录](evidence/native-protection-before-2026-12-03.json)

独立的 DSH 普通 Agent 自然选路抽验对应 `F25-24` 至 `F25-28` 的使用体验。1.5.1 的六项技能都能注册并按名称读取。固定 Qwen 在六个不含技能名称的中英请求中，首次正确选择并读到完整正文的有两项。研究想法、组合风险、仓库审查和运维四个场景没有主动读取。Tool 名称、Agent 响应和正文摘要均来自实际会话。这项实验使用只读技能入口，不包含交易业务执行。[修正前选路回执](evidence/skill-routing-baseline-1.5.1-2026-12-03.json)

本轮只编制本文件并自查编号/分组、引用路径与材料范围；未改产品、旧报告、归档、经济产物或账户。独立审查者接下来应核对 38 行是否忠实覆盖原 §25、材料是否支持相应范围、G0 与当前 head 日志是否一致、以及未证项是否被错误抬升为通过。其意见按上面的发现格式另行记录；本文件不自行批准终局完成。

编制自查（一次性 `python/.venv/bin/python -` 编号/链接脚本，退出 0）：

```json
{"all_qualifiers_and_mainnet_authorization_preserved": true, "groups": {"AI": 7, "Bybit": 7, "交易": 8, "工程": 8, "量化": 8}, "literal_capabilities_equal_original_section_25": true, "local_reference_occurrences": 35, "missing_local_references": 0, "node_test_entries": 7, "original_standards": 38, "product_tests_run_by_this_document_task": false, "python_test_entries": 20, "stable_rows": 38, "trailing_whitespace": false}
```


### 原生保护记录的独立复验

`F25-38` 的首因丢失已有同条件复验。独立环境安装新 wheel 后，通过账户会话触发旧包的两个失败原因，关闭数据库连接，再开新会话。两次完整复验均从只读风险视图取回最新与此前的原因，同一个事件标识重试可保持当前状态。冻结的八份研究输入也从新版 wheel 成功重放。尚未发生的真实成交后审计链继续列在 X1。[改动设计](../features/DESIGN_NATIVE_PROTECTION_AUDIT.md) · [安装包复验](evidence/native-protection-installed-0.2.1-2026-12-03.json)


### 双语 Skill 的独立盲测与 1.5.2 归档

`F25-24` 至 `F25-28` 的选路发现由另一名作者提出一组修改。六个技能的注册名称和原有操作正文保留，修改描述并增加首段中英文说明。独立评审冻结六道新增正例、两道对照和一道权限歧义题，连同原六题在官方 DSH 中分别运行两组。原题同条件各为 3/6 和 4/6，盲题各为 1/6 和 4/6。新说明满足预设采用条件，两个盲题仍未首次读对。资金歧义回答遗漏主体与授权范围，原始失败及翻译对照失败均已封存。两个版本均未挂载交易工具。[逐题对比与模型参数](evidence/skill-routing-comparison-2026-12-03.json)

正式包 `1.5.2` 的 SHA-256 为 `957ec521de863d5792e77a8761bfdbeb20bd7cd0432aed13d5fef5bac06f6087`。六项 Skill 在归档中的摘要与盲测候选逐项相等。独立引擎版本为 0.2.1，数据包为 0.1.1。两档成本的八份原始归档各从非 editable 安装包完整重放，与各自冻结结果逐字段一致。[安装复验](evidence/native-protection-installed-0.2.1-2026-12-03.json)


同一 1.5.2 归档已通过双宿主的四次管理器运行、双语宽窄屏的实际交互和五项实际模型回归。第三项是有固定业务角色的研究流程；通用 Agent 应用哪项 Skill 另见上面的盲测。1.5.2 的三项主网签名只读接口均返回 200，X1 的实际成交和成交后恢复仍待验。[生命周期](BUILD_REPORT_DSH_LIFECYCLE_1_5_2_2026-12-03.md) · [界面](BUILD_REPORT_DSH_WEB_1_5_2_2026-12-03.md) · [五项模型评测](evidence/research-challenge-qwen-1.5.2-2026-12-03.json) · [签名读取](evidence/dsh-installed-signed-reads-1.5.2-2026-12-03.json)


基线草稿提交 `f2d04c0` 的 GitHub Actions 曾受 Webhooks/Actions 事件延迟，恢复后工程、PostgreSQL 和只读 Testnet 烟雾三项均成功。最终提交的记录按提交号另查。[基线 CI](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/46947562574) · [当前草稿检查](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1/checks)

修正后的本地完整工程回归与同一组选定的 PostgreSQL 回归均退出 0，分别为 1127 passed / 77 skipped 和 88 passed / 2 skipped。旧门的迁移与冷启动失败和修复后证据均保留。[验收记录](ACCEPTANCE_2026-12-03.md) · [测试夹具复核](BUILD_REPORT_NATIVE_FIXTURE_TIMING_2026-12-03.md)

## 1.6.0 终审再次发现的问题

Demo 账本选择、最近成交和历史查询经独立审查确认需要补齐。修正后已用正式包验证旧观察者读取新引擎、新观察者读取旧引擎，并从相同的公开行情重放选择器。实际浏览器继续轮询时又暴露了风险面板重复渲染。第 14 节逐字复核也发现在独立凭证命令、终端 OAuth 和原生操作员配置中新写入的秘密仍以明文保存。这两项保持未通过，分别关联原第 18 与 14 节、AT-028 与 F25-09/30。复验必须重复原失败流程，并核对原有用户数据是否可读。官方 DSH 托管 OAuth 与独立命令的存储路径分别核验。[本轮实测和失败](ACCEPTANCE_1_6_0_2026-12-03.md)

## 1.7.0 的同入口复验

原 38 项按上述编号逐项复核。1.6.0 的安装包复现了风险面板重复和独立凭证明文写入。候选 A 加密了新记录，但把旧 Testnet 记录放进 Live 目录后，终端 OAuth 仍可误删。最终 B 按相同输入重验后，三项存储发现均在受测范围关闭。公开报告保留两个失败归档、原始场景和最终回执。[完整复验](ACCEPTANCE_1_7_0_2026-12-03.md) · [凭证复审](evidence/credential-scope-1.7.0-2026-12-03.json)

| 原条目范围 | 本轮新增证据 | 仍待的实证 |
| --- | --- | --- |
| F25-01 至 F25-08 | 两版官方宿主完整安装、升级、回滚、卸载；六 wheel、SBOM、漏洞与归档扫描；PostgreSQL 逻辑备份恢复及实际公开 WS 断线恢复 | 用户要求保留现用桌面代理，1.7.0 的安装在隔离 Profile 验收。草稿工作流结果按对应提交单独绑定。 |
| F25-09 至 F25-15 | 已安装 Host 的三个主网签名读取成功，Demo 正常界面能够查看成交与历史，取消权限独立核验 | 现有主网授权含划转权限，Testnet 预演返回 10024。独立 Demo 私有实证和交易所真实成交后的恢复仍待。 |
| F25-16 至 F25-23 | 19 个候选、两个品种、四个日期的基础和压力费用选择器重跑，逐字段一致 | 基础与压力样本均落后于现金和固定做多；前向窗口须等最后一根收盘。 |
| F25-24 至 F25-30 | 固定模型正式研究场景最终 5/5，候选 A 为 4/5。真实 DSH 对相同六份 Skill 的明确注册与读取通过 | 普通 Agent 在十二道沿用的业务请求中仅四道首次选中目标；实际自动选路仍有缺口。 |
| F25-31 至 F25-38 | 四个语言/屏宽组合检查同一 Demo 账本、轮询、故障恢复及未发送的停止草稿。恢复后账本和风险事件持续可查 | 无超范围授权或真实成交回执，交易及经济能力仍按上表逐项所列边界判断。 |

[B 包安装回执](evidence/dsh-release-1.7.0-2026-12-03.json) · [浏览器交互](evidence/demo-browser-1.7.0-2026-12-03.json) · [研究与选路结果](evidence/skill-routing-1.7.0-2026-12-03.json) · [前向时窗](evidence/forward-cohort-0.4.1-2026-12-03.json)

原生引擎 0.4.0 的全套检查另发现首次并发迁移凭证偶发失败。独立审查者在旧 wheel 上用真实 CLI 进程复现，实施者修复后发布候选 wheel 0.4.1。原审查者用同一探针完成 3,144 次迁移，另核对错密钥保留原件、临界区互斥与进程终止恢复。浏览器审查者使用同一正式 DSH 归档和新 wheel，复测了两个方向的观察者版本兼容与双语宽窄屏交互。[修正前反例](evidence/native-lock-before-0.4.0-2026-12-03.json) · [修正后独立回执](evidence/native-lock-fixed-0.4.1-2026-12-03.json) · [新引擎的界面和 Linux 实装](evidence/independent-platform-1.7.0-2026-12-03.json)

最终归档对应的工程门已退出 0。完整 Python 运行 1,186 项通过、83 项跳过，隔离 PostgreSQL 同选择器运行 93 项通过、2 项跳过。前一版草稿 CI 的失败与修正后的本地运行分开留存。[完整工程与数据库检查](evidence/workspace-checks-1.7.0-2026-12-03.json) · [1.6.0 失败工作流](evidence/draft-ci-1.6.0-2026-12-03.json)

## 1.7.1 窄屏与研究

独立审查在旧包数值均正确的情况下发现手机断字。另一人实现后，原审查者先在旧归档复现，再在新归档验证中英文、键盘与触控。MOB-00 至 MOB-07 全部通过。两版官方管理器的安装、升级、坏升级恢复、回滚与卸载均复验。正式研究模型保留 4/5 的实际成绩，缺失技术指标时有一位分析师未交回有效报告。系统没有为这次任务生成提案。真实交易所成交、Demo 私有现场和完整前向观测仍按 X1 至 X4 各行裁定。[本轮逐项验收](ACCEPTANCE_1_7_1_2026-12-03.md) · [1.7.0 的四个远端作业](evidence/draft-ci-1.7.0-2026-12-03.json)

1.7.1 的通用模型首选技能为 7/12，三道对照题的只读边界通过。六份已注册 Skill 与 1.7.0 相同，当前结果属于同题复测。[具体请求与选择](evidence/skill-routing-1.7.1-2026-12-03.json)

## 1.7.2 研究回执与策略收益

| 同一要求的两次检查 | 初次观测 | 修正后的独立复验 |
| --- | --- | --- |
| 研究任务可以解释哪些角色交回有效材料 | 第一份归档将没有对应报告的本地计数显示为已接受 | 原审查者安装第二份归档，用中英文、390 和 1440 像素宽度打开三种矛盾记录，12 种组合均显示状态未知。正常任务、失败任务和旧任务同时通过。 |
| 用户能在桌面和手机读取账户表 | 手机键盘测试首次在距滚动末端一个像素时停止 | 驱动继续通过真实按键和触控读到末列。核对 24 个表格状态、124 个值和 12 个滚动区域，保留初次失败和原可见性判据。 |
| 研究结论具有独立挑战和可复核收益 | 固定五情景中首份归档为 5/5，同题自动选技能 6/12 | 第二份归档固定情景 5/5、自动选技能 7/12。相同安装引擎重放四个样本外时段，动态选策平均净收益 −0.895%，同期现金 0%、固定做多 +1.722%。 |

官方 Plugin Manager 在两版宿主上的升级、回滚、坏升级恢复和卸载均通过。用户状态的字节和权限在四个操作中得到核对。X1 至 X4 中仍需交易场所回执或届满行情的条目，继续保留各自原有判据。完整前向窗口在新加坡时间 12 月 5 日 01:00 收盘。[安装包与研究界面验收](ACCEPTANCE_1_7_2_2026-12-03.md) · [独立生命周期](evidence/dsh-lifecycle-1.7.2-2026-12-03.json) · [按期收益](evidence/selector-replay-1.7.2-2026-12-03.json)

第三份归档修正 macOS 使用系统钥匙串保管本地凭证时的首次写入。最初的托管测试没保留底层错误，接下来增加了有限阶段诊断，再由无害 Node 子进程复现编码异常。源码、实装和模型证据使用各自的归档摘要。候选 C 的五情景评测为 5/5，十二题通用路由为 5/12。项目保留 A 的 6/12、B 的 7/12，以及 C 首次评测驱动在创建临时目录前退出这项记录。[归档差异](evidence/keychain-delta-1.7.2c-2026-12-03.json) · [正常凭证入口的回归](BUILD_REPORT_KEYCHAIN_STDIN_ENCODING_2026-12-03.md) · [候选 C 选路](evidence/skill-routing-1.7.2c-2026-12-03.json)

最终归档经过双宿主生命周期和完整中英文桌面、窄屏复验。修正后的完整工程与单独 PostgreSQL 检查均退出 0，原失败和独立复核均保留。最后一个提交的 X5 由 GitHub 的四个作业和相同合并提交的双亲验证。[本地工程与数据库回执](evidence/workspace-checks-1.7.2c-2026-12-03.json) · [最终实装](evidence/dsh-lifecycle-1.7.2c-2026-12-03.json) · [最终界面](evidence/research-and-mobile-ui-1.7.2c-2026-12-03.json)


## 1.7.3 安装指引、运行状态与策略复核

独立审查在旧实装包发现目录说明和原生运行状态不符。修正后再次从用户入口操作，又发现管理器配置按钮和中文手册链接错误。候选 B 中缺失执行模式时的帮助文案仍误称为模拟。最终候选 C 在同一组异常输入上复验通过。双宿主的正式安装、重启、回退、卸载均保护了合成凭证、配置和历史。新 CI 步骤会把未取得公开行情记为网络步骤失败。[逐轮反例、命令与归档](ACCEPTANCE_1_7_3_2026-12-03.md)

固定模型在 A/B/C 的正式研究场景分别通过 5/5、4/5、5/5，十二题首读分别为 4、6、6。在此后预先封存的另一组新题中，最终 C 的六道业务题首次读对，两道对照题均无技能调用。原生引擎与上一轮六个 wheel 逐字一致。四期样本外平均回报仍落后于现金和固定做多。X1 的现场成交后恢复、X2 的 Demo 私有回执与 X3 的成熟前向成绩继续按原判据开放。[逐题技能结果](evidence/skill-routing-1.7.3c-2026-12-03.json) · [原生策略研究](evidence/selector-replay-1.7.2-2026-12-03.json)

## 1.7.4 仓库审查、聊天与发布复验

独立审查在 1.7.3C 的普通对话复现了错仓库、错版本及错文件，并在原公开行情检查复现三个将错误数据计作网络跳过的样本。分别由其他实现者修改，评审者用原条件复测。最终 B 对原 14 组合公开响应、27 项已有来源合同和 36 项 README/旧 ID 用例均满足预期。两版正式 DSH 各完成管理器生命周期和真实会话事件检查。普通聊天的三道正例有两道取到目标源码和独立许可，三道答案均未充分立足于证据。额外的 pybit 新题也未取到目标。固定分工的五个情景通过，通用技能首读为 7/12。当前策略样本外收益、前向进度和账户现场待项分别按 X1 至 X4 的原判据保留。[验收及逐项证据](ACCEPTANCE_1_7_4_2026-12-03.md) · [自然对话逐题裁定](evidence/repository-chat-1.7.4b-2026-12-03/RESULT.json)
