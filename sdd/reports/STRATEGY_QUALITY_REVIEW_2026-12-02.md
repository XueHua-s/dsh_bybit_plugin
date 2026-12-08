# Bybit Quant 策略质量与交付审查

**研究、回测和内部模拟已有可用基础。整体需求仍有未验收项，现有证据不足以支持真实资金自动选策。** 本次对照原始需求第 7、8、14、15、18、22、23、25 节、当前工作树和 TradingAgents 1.0.1。审查基线为 `127aabcea97d321bf2f6fa9aa5fbe8e2b2767cd8`，发布候选为本地 1.4.13。采集和核验日期为 2026-12-02 UTC。本轮交付仅包含审查报告和复现材料。[项目验收定义](../features/DEFINE_BYBIT_AI_QUANT.md) · [全部策略结果](evidence/strategy-quality-review-2026-12-02.json) · [离线复现包](evidence/strategy-quality-review-2026-12-02.tar.gz)

## 需求完成到哪里

| 核查项 | 已有证据 | 仍待验收 |
| --- | --- | --- |
| Bundle、界面、用户状态 | 1.4.13 已在两个版本的官方 Plugin Manager 独立 Profile 中完成安装、升级、回滚和卸载。已安装面板的中英文、桌面及窄屏、行情切换、刷新和设置操作有实测。1.4.12 与 1.4.13 的 Client 字节相同，前版还验过观察列表、回测、模拟账本和研究任务。备份可在进程中断后恢复。 | 现用桌面按用户选择保留带代理的 1.4.10。旧 DSH Host 重启后，已打开的页面有时需要手动刷新。 |
| 策略、风控与研究 | 小时策略及特殊数据策略有独立入口。已实现原生回放、净绩效指标、参数敏感性、带隔离期的模型交叉验证、前向名单冻结、注册与回滚。选策有状态过滤、冷却和滞后，目标仓位、相关敞口和下单权限有独立控制。 | 全体候选在同一风险预算下可重复取得、且可在前向模拟保留的相对优势尚无证据。实时盘口策略仍缺代表性的独立成交样本。 |
| AI 研究与演进 | 策略 Skill 已要求提出能证伪的假设，预定标的、截止点、主指标、基准、成本和淘汰条件。七个研究角色提交报告后由组合角色汇总。调度器能保存已核验的后续研究与预测误差对比。 | 单笔普通研究提案没有统一的可计算失效条件，也没有把该条件、独立反方、到期结果及相对基准收益串成同一份记录。 |
| Bybit 与发布 | 1.4.13 已从主网签名读取余额、持仓、挂单。Testnet 真实订单路径记录过拒单，Demo 有公开行情和受控环境的订单流程。完整工作区检查有通过记录。 | 未找到真实 Demo 私有订单验收回执。Testnet 返回 `10024`。主网 OAuth 包含第 14 节排除的划转权限，预检拒绝发单。真实成交、只减仓平仓和成交后恢复对账仍未验完。1.4.13 本地改动尚未提交推送，草稿 PR 的 Nx／安全检查仍为失败。 |

[安装与备份实测](BUILD_REPORT_DSH_BACKUP_1_4_13_2026-12-02.md) · [界面交互实测](BUILD_REPORT_DSH_DASHBOARD_1_4_12_2026-12-02.md) · [候选参数敏感性](BUILD_REPORT_RESEARCH_PARAMETER_SENSITIVITY.md) · [组合净化交叉验证](BUILD_REPORT_RESEARCH_CPCV.md) · [Demo 退出验收](BUILD_REPORT_BYBIT_DEMO_POSITION_EXITS.md) · [Testnet 拒单记录](evidence/testnet-venue-denial-2026-11-30.json) · [主网授权核验](BUILD_REPORT_MAINNET_OWNER_LIVE_GATE_2026-12-02.md) · [草稿 PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

## 独立回放

在读取这批行情前，先固定 BTCUSDT、ETHUSDT 线性永续、全部 19 个默认小时策略，以及 2026 年 8、9、10、11 月各月 1 日 00:00 UTC 开始的 168 小时。每个留出窗口之前另有 168 小时开发数据。两个币种共享四段日历行情。每个标的、窗口从 10,000 USDT 模拟本金起算，上限为净值的 25%，使用 128 根预热数据和一小时信号延迟。以同一套 NautilusTrader 1.231.0 撮合、手续费、深度和资金费重放现金、固定做多及每一项策略。固定做多会随净值调整，在相同上限内持续持有多头，各策略的实际持仓水平可以不同。[Bybit 小时线接口](https://bybit-exchange.github.io/docs/v5/market/kline) · [已结算资金费接口](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate)

基准情景采用单边 6 bps 吃单费、3 bps 半价差、1 bps 滑点及 1 bps 市场冲击。压力情景将这四项加倍并保留原资金费。成交深度按前一小时成交量的 0.1% 估算，最多 10,000 合约数量单位。期末按价格计值，未强制平仓。八份公开 Testnet 归档各含 610 根连续小时线、已结算资金费及采集时的合约规则。模拟缺少当时的逐档订单簿、历史规则变动和主网成交质量。每套成本的 152 个观察值共享信号与行情，不能当作 152 次独立试验或逐笔胜率。[回放实现](../../python/apps/quant-engine/src/quant_engine/research_history.py) · [完整协议与归档](evidence/strategy-quality-review-2026-12-02.tar.gz)

| 扣成本后的留出结果 | 基准成本 | 双倍执行成本 |
| --- | ---: | ---: |
| 净收益为正的策略与品种时段 | 51 / 152 | 44 / 152 |
| 同时胜过现金与同预算固定做多 | 31 / 152 | 23 / 152 |
| 八个品种时段平均净收益为正的策略 | 6 / 19 | 5 / 19 |

基准情景中 96 个观察值净亏损，5 个持平，中位净收益为 −0.161%。再按预先指定的规则，只用前一周净收益挑一个默认策略，在下一周观察它的表现。八个结果中三个盈利，两个胜过两个基准。下一周的等权平均为 −0.87%，同期固定做多为 +1.72%，现金为零。这项诊断检验追选前期赢家的可靠性。现行动态选择器另含市场状态、注册表和滞后规则，其整套前向表现仍需单独测量。

| 默认策略 | 八个时段平均净收益 | 正收益时段 | 同时胜两基准 | 双倍成本平均净收益 | 最差时段内最大回撤 |
| --- | ---: | ---: | ---: | ---: | ---: |
| RSI 均值回归 | +2.35% | 4 / 8 | 3 / 8 | +2.27% | 8.11% |
| 布林带均值回归 | +1.91% | 6 / 8 | 5 / 8 | +1.76% | 8.00% |
| Z 分数均值回归 | +1.90% | 6 / 8 | 4 / 8 | +1.62% | 8.11% |
| 资金费策略 | +1.23% | 5 / 8 | 5 / 8 | +1.09% | 19.59% |
| 默认组合 `ensemble` | −1.26% | 1 / 8 | 1 / 8 | −1.30% | 8.12% |
| 波动扩张 | −5.06% | 0 / 8 | 0 / 8 | −5.30% | 18.19% |

均值回归值得保留为前向研究候选。**10 月对结论影响很大。** 10 月 5 日测试网 BTC 相邻小时开盘价最低变动为 −49.44%，ETH 当日相邻开盘价分别出现 −56.86% 与 +80.53%。原始主比较完整保留该周。事后依次剔除四个日期、每次同时去掉两个标的，剔除 10 月后，布林、Z 分数和 RSI 的平均净收益依次为 +0.28%、+0.26%、+0.31%。这仍高于零，幅度明显缩小。资金费策略是单腿永续敞口，其 +1.23% 与近 20% 的样本内最大回撤应共同解读。各时段均为净值收益，汇总是等权算术平均。[逐策略与逐时段结果](evidence/strategy-quality-review-2026-12-02.json) · [资金费策略实现](../../python/packages/quant-strategies/src/quant_strategies/families.py)

历史证据也限制了结论。11 月中旬另一组 64 小时留出中，BTC 仅 2 / 19、ETH 仅 3 / 19 获得正净收益。在随后两段滚动窗口中，各标的均无一个策略两段同时为正。网格、做市在当时的公开逐笔样本分别为 0、4 笔模拟成交。BTC/ETH 配对检验拒绝交易。强化学习在独立 60 小时样本外为 −0.523%，落后固定策略的 −0.500% 和现金。定期预测的 47 个观测将平均绝对误差从 54.456 bps 降至 54.315 bps，该指标衡量预测精度。11 月 29 日封存的 SMA 与 Alpha158 双标的前向计划，要到 **12 月 5 日 01:00（新加坡时间）** 才具备完整行情。本次历史回放不能替代这份前向结果。[既有验证矩阵](STRATEGY_VALIDATION_MATRIX_2026-11-29.md) · [强化学习实测](BUILD_REPORT_OFFLINE_REINFORCEMENT_LEARNING.md) · [定期预测回执](evidence/dsh-scheduled-forecast-comparison-2026-11-29.json) · [事前封存计划](BUILD_REPORT_RESEARCH_FROZEN_COHORT.md)

## 策略决策中的两个高优先级缺口

**1. 候选审批缺少可执行的经济淘汰条件。** 研究 Skill 明确要求基准与拒绝条件，候选原生验证也确实同时计算候选和默认策略。但小时回放窗口以信号就绪和净值未耗尽标记通过。历史审核检查隔离、时间顺序、至少 30 个样本外观测和原生成交，候选审核还核对版本、哈希、模拟成交等条件。两条路径均不强制满足预先声明的净超额收益、稳定性或回撤条件。在一次有记录的隔离演练中，样本外分数 −6.488 的候选取得审批修订号 1，选择器随后弃选，执行命令数为零。本次另取 8 月 ETH 的 RSI 归档复核。策略在留出周 168 个小时均已就绪，模拟成交为零，夏普无法计算，窗口回执仍为通过。全段回放确有 19 个成交订单。[研究 Skill](../../apps/dsh-plugin/skills/quantitative-strategy-research/SKILL.md) · [历史回执](../../python/apps/quant-engine/src/quant_engine/research_history.py) · [历史审核](../../python/apps/quant-engine/src/quant_engine/research_evaluation.py) · [候选审核](../../python/apps/quant-engine/src/quant_engine/strategy_review.py) · [实际演练回执](evidence/frozen-candidate-approval-2026-11-26.json)

**2. 选策评分会把微负的样本外夏普翻为正分。** 小时策略的原始分数来自已扣交易成本与资金费的年化夏普。选择器再加上 `0.1 × 置信度`，减去 `单边预估成本 bps / 10000`，最后判断总分是否大于零。年化风险调整绩效、人工或研究输入的置信度和一次成交的费率缺少共同的预测期限与校准依据。用仓库现有已审批、已通过模拟、数据新鲜且状态匹配的夹具运行原选策函数，原始夏普 −0.04、置信度 0.8、成本 11 bps 得到 +0.0389，返回 `selected`，策略信号目标为 +1。目前代码还将无法计算的样本外夏普写为零。相同夹具输入零后得到 +0.0789，同样入选。本次 152 个默认策略窗口中有 5 个零成交且夏普缺失。具体到这批有定义的夏普，没有落入上述微负翻正区间的值。两个选策夹具均止于选策，后续组合约束、独立风控及授权仍单独生效。[选策评分](../../python/apps/quant-engine/src/quant_engine/strategy_selector.py) · [绩效计算](../../python/apps/quant-engine/src/quant_engine/research_metrics.py) · [复现脚本及原始输出](evidence/strategy-quality-review-2026-12-02.tar.gz)

## 对照 TradingAgents 的 Skills 设计

核对的是 TradingAgents **1.0.1** 的固定提交 `121265d`。该版本在 TypeScript 运行时登记 16 个内置 Skills 和股票、宏观、量化、风险四类专家。当前插件有 6 个 DSH Skills 和 8 个研究角色，并已把研究提交工具与下单能力隔离。插件现有 TradingAgents 参考固定在更早提交的 Python 图编排文件，保留了原设计出处。以下三处能具体改善本项目。[上游固定版本 Skills](https://github.com/TauricResearch/TradingAgents/tree/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills) · [上游四类专家](https://github.com/TauricResearch/TradingAgents/tree/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/agents) · [本地上游证据锚点](../../apps/dsh-plugin/src/lib/repository-evidence.ts)

| 上游做法 | 本地已有基础 | 对 Bybit 设计的判断 |
| --- | --- | --- |
| `performance-comparison` 先对齐日期、指标、标的及基准，再解释差异和缺失值。 | Nautilus 已能同档同成本比较，名单可事前冻结。 | 将现金、同预算固定持仓及风险匹配基线带入候选审批，统一报告时间、实际敞口、净超额、回撤及费用压力，并先写下所测策略应该在哪些市场状态胜出。[上游方法](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/performance-comparison/SKILL.md) |
| `thesis-review` 把同一份论点和证据 ID 交给独立反方，说明哪些可观测变化足以推翻结论。 | 本地多空角色已被要求提出可证伪条件，组合角色能看到七份报告。当前分析员分批各自读取快照，没有拿到待挑战的组合初稿。普通报告引用主要到证据类别。 | 先冻结提案与证据，再让独立评审写出最强反例、具体指标、阈值、时限。到期核对结果并关联原提案。已有的定期复核和结果引用可复用。[上游方法](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/thesis-review/SKILL.md) · [本地协作流程](../../apps/dsh-plugin/src/lib/research-team.ts) · [提案字段](../../apps/dsh-plugin/src/lib/research-team-contract.ts) |
| `portfolio-review` 在相同日期计算组合相关性、共同回撤、尾部损失与各持仓的风险贡献。 | 本地风控已限制相关品种的聚集敞口。默认组合给趋势强度和多周期动量各 40%，Z 分数回归 20%，按 60% 方向共识决定目标。 | 研究面板可按策略家族列出组合对照、实际持仓和回撤贡献，并逐个移除组件比较。两项趋势类信号共占 80% 名义投票权，权重本身无法证明分散效果。[上游方法](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/portfolio-review/SKILL.md) · [本地组合算法](../../python/packages/quant-strategies/src/quant_strategies/advanced.py) · [独立相关敞口限制](../../python/packages/quant-risk/src/quant_risk/evaluator.py) |

## 独立修改阶段的验收建议

1. **先定义什么证据能否决策略。** 在见到下一批结果前冻结基准、适用状态、期限、成本压力、风险上限、候选数量和统计口径。将经济结论独立写入审批记录。证据不足的候选仍可进入研究与模拟。回归案例应覆盖证据链完整但持续输给适用基准、留出窗口没有成交，以及一次极端行情贡献了几乎全部收益。
2. **再校准选策，并验证整个选策器。** 对同一持有期限估计净超额收益或统一的风险调整量，成本按预期换手与已有净绩效的口径计入。预先定义置信度的含义，区分数据可信度与预期收益。在冻结样本上将实际走完状态判断、筛选、切换、空仓和费用的组合与固定基准并排。按日期整块评估，保留多候选试验数与选择偏差。
3. **让研究建议能事后判错。** 将独立反驳、观测指标、失效期限、实际成本及到期表现绑定同一份冻结记录。先拿布林或 Z 分数均值回归做前向研究，同时保留亏损的默认组合当对照。盘口、做市和配对按各自数据及可成交容量单独验收。

## 核验命令与复现

| 已运行的命令或检查 | 退出码 | 结果 |
| --- | ---: | --- |
| `capture.py` 采集公开行情 | 1 → 0 | 默认 HTTP 超时后，用同一公开接口和 TLS，将单次超时延至 12 秒并有限重试。八个输入齐全。 |
| `python/.venv/bin/python -IB replay.py` 与 `summarize.py` | 0 | 456 个策略窗口回放，加 32 个基准窗口回放。初次与再次全量计算的所有指标与轨迹摘要一致。另从归档解包，在禁止网络访问的进程中再次重算，各窗口 JSON 和摘要逐字节一致。 |
| `python/.venv/bin/python -IB selector_probe.py --repo .` | 0 | 负夏普与零分的合成夹具分别得到 +0.0389、+0.0789，均入选。另用真实 ETH Testnet 归档复核零成交窗口回执，全程仅在本地重放。 |
| `python/.venv/bin/python -m pytest -q -p no:cacheprovider python/packages/quant-strategies/tests python/apps/quant-engine/tests/{test_candidate_strategy_approval,test_research_history,test_strategy_selector}.py` | 0 | 82 项通过，2 项环境选择性跳过，61 条警告。单独开启已构建 Host 探针后，该跳过项通过。本轮未单独重跑 PostgreSQL 项。 |
| `node apps/dsh-plugin/test/client.ts`、`render.ts`、`client-snapshot.ts` | 0、0、0 | 客户端注册与中英文词条、React 面板就绪/空/异常/加载状态、切换品种、取消旧请求、重试及卸载通过。此前安装版浏览器操作见界面验收。 |
| `gh pr view 1 --json headRefOid,isDraft,statusCheckRollup` | 0 | PR 仍为草稿。远端提交为 `127aabc`，PostgreSQL 与非阻塞 Testnet 作业通过，Nx／安全作业失败。 |
| 对展开的复现包运行 `gitleaks dir --redact --no-banner --ignore-gitleaks-allow` 并校验清单 | 0 | 最终归档扫描约 933 KB，仓库的 `pnpm run security:secrets` 也通过。25 个载荷文件逐一匹配 SHA-256，独立 JSON 与包内结果字节一致。 |

复现包包含原始公开输入、冻结协议、引擎和参数摘要、逐窗口指标及轨迹哈希、离线脚本和使用说明。归档 SHA-256 为 `cebdca48ea6cb68b9a0411954da38f20662c8fe60430d9b20243b5cdcbcd39cf`。本轮未修改策略、参数、Skills、交易权限或桌面配置，未发送真实订单。[可读结果](evidence/strategy-quality-review-2026-12-02.json) · [完整离线复现包](evidence/strategy-quality-review-2026-12-02.tar.gz)
