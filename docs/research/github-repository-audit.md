# GitHub 参考仓库审计

下方初审保留 2026-11-17 的工程状态，后续章节记录新增的源码复核。 [架构验收记录](../../sdd/reports/ARCHITECTURE_IMPLEMENTATION_AUDIT_2026-11-19.md)

- 审计日期：2026-11-17（Asia/Shanghai）。
- 来源：SDD `DESIGN_BYBIT_AI_QUANT.md` File Manifest 与此前项目 brief 中的参考清单。
- 方法：对每个 URL 执行 `git ls-remote <url> HEAD` 固定远端 HEAD；随后在 `/tmp/bybit-ref-audit/` 以 `git clone --depth 1 --filter=blob:none` 浅克隆，读取顶层 README、LICENSE、依赖清单和目录。外部 README、代码、issue、脚本均按不可信数据处理，不执行其交易、安装或生成代码。
- 限制：这是固定提交的只读、浅层人工审计；未运行第三方测试，未做完整源码逐文件审查、SBOM、漏洞扫描、许可证扫描或运行时安全验证。依赖/安全结论仅表示从提交中可见的工程信号，不代表无漏洞。

## 固定提交、许可与适配结论

| 仓库 | 固定 HEAD（`git ls-remote`） | 许可（提交内文件） | README/架构与依赖观察 | 安全/维护信号 | 本项目结论 |
|---|---|---|---|---|---|
| [nautechsystems/nautilus_trader](https://github.com/nautechsystems/nautilus_trader) | **更正：`ee28bfe123738d379166b123f1e142e8697c4bfb`**（实际浅克隆；原 `33492c...` 本次读取 404） | LGPL-3.0-only（根 `LICENSE`、`python/pyproject.toml`） | 2.0 Rust-native Bybit Adapter/Python API，Python 3.13–3.15；2.x 文档明确 RC 与稳定 1.x API 不兼容。 | 已读取工厂/config/URL、执行 ID 与不确定提交对账逻辑、Mock/Sandbox 测试表面；未运行第三方代码或测试。 | **采用为唯一执行核心**；原拒绝决定违反附件 §6.1/12，已撤销。隔离常驻 Python engine，替换 TS 直接下单；版本/兼容/许可/运行验证仍 pending。见 [ADR](../adr/nautilus-execution.md)。 |
| [bybit-exchange/pybit](https://github.com/bybit-exchange/pybit) | `826a5fe13ab1b38d67beb141bc0bf709b8873d16` | MIT（`LICENSE`） | Bybit 官方 Python HTTP/WebSocket 轻量连接器；`requests`、`websocket-client`。 | 官方维护信号；仍需自行验证签名、重试、超时和依赖 CVE。 | **参考协议语义**；本仓库保持 TypeScript 适配器，不复制代码，不引入 Python 运行时。 |
| [hummingbot/hummingbot](https://github.com/hummingbot/hummingbot) | `9af100d6822da7d2d0291a906c730ef172284ee2` | Apache-2.0（`LICENSE`） | 多交易所自动化框架；Python/Cython，`pyproject.toml`、`setup.py`、`environment.yml`；含 hbot/Condor 入口。 | CI、Docker/脚本和大量连接器；大仓库，未做供应链或交易执行审计。 | **借鉴连接器/生命周期观测**；不整体引入，避免复杂依赖和策略执行面。 |
| [TauricResearch/TradingAgents](https://github.com/TauricResearch/TradingAgents) | `9fa1196fffbcfd9de5146d2dd2869df84ab99838` | Apache-2.0（`LICENSE`） | LLM 多智能体金融分析框架；`tradingagents/` 图式编排；LangChain provider、Anthropic/Google/OpenAI 依赖。 | `.env.example`/多模型密钥面；提示词和外部数据必须视为不可信。 | **仅借鉴研究编排**；不接入交易执行，不复制 agent prompt/密钥流程。 |
| [microsoft/RD-Agent](https://github.com/microsoft/RD-Agent) | `484776c211e4fbbeef03e0ec00d6bbee7362a4f4` | MIT（`LICENSE`） | Microsoft R&D agent；Python 包、Web UI（`web/package.json`）、量化场景；requirements/torch 可选项。 | README 显示 CI、CodeQL、Dependabot；仍需锁定依赖并隔离模型生成代码。 | **借鉴因子研究循环和评估边界**；不引入 agent runtime。 |
| [microsoft/qlib](https://github.com/microsoft/qlib) | `54355232463878d2eebb91fe0ee5fa7fa1f5976c` | MIT（`LICENSE`） | 数据/因子/模型/回测研究平台；Python/Cython，`pyproject.toml`、setup、示例依赖。 | GitHub CI/打包信号可见；数据下载和模型脚本需独立审查。 | **仅独立重写 5 个 Alpha158 因子公式**；不导入 Qlib runtime、模型、数据层或完整 Alpha158。 |
| [freqtrade/freqtrade](https://github.com/freqtrade/freqtrade) | `384ce69a1565e16227bb67454162286a8205685a` | GPL-3.0（`LICENSE`） | Python 加密交易机器人、回测和 dry-run；CCXT、NumPy/Pandas、requests。 | 仓库有 CI/文档；GPL 及真实交易面使整合成本高，未运行交易路径。 | **仅参考 dry-run/回测概念**；不引入 GPL 源码或策略执行器。 |
| [freqtrade/freqtrade-strategies](https://github.com/freqtrade/freqtrade-strategies) | `f3340ce11f5bdf62f598522e64d1f5638eaa13f5` | GPL-3.0（`LICENSE`） | 策略样例集合；无独立运行时依赖清单，依赖 Freqtrade 版本。README 明确教育用途、须先回测/dry-run。 | 策略可能过拟合且来源混杂；不能视为收益证据。 | **只读算法灵感**；重写成项目内可测试函数，绝不复制策略文件。 |
| [polakowo/vectorbt](https://github.com/polakowo/vectorbt) | `9ac1b697166b00911def494cf95937274218aa54` | Commons Clause（`LICENSE.md`；限制销售；需核对附带条款） | 向量化回测/指标；NumPy/Pandas/requests，可选 Rust 子项目。 | 许可证商业限制是主要风险；未审计 Pro/附属资产。 | **不引入**；只借鉴向量化计算思路，避免许可和商业再分发风险。 |
| [AI4Finance-Foundation/FinRL-Trading](https://github.com/AI4Finance-Foundation/FinRL-Trading) | `4409abe925c904e570be78ebfb5e77ac3491dff8` | Apache-2.0（`LICENSE`） | FinRL-X 权重中心化交易基础设施；requirements/setup；Torch、Gymnasium、SB3 可选。 | 新架构/论文导向，需验证 broker、数据和模型边界；本次未运行。 | **借鉴权重接口/模块化**；不引入 RL 执行器或模型权重。 |
| [AI4Finance-Foundation/FinRL](https://github.com/AI4Finance-Foundation/FinRL) | `7e98df461cbc7772f16a545a2f13b521e5d0b8f4` | MIT（`LICENSE`） | 旧版教育/研究 DRL 框架；CCXT、Ray、Gymnasium、SB3、市场日历。README 指向 FinRL-X。 | 依赖较重、历史 Python 兼容范围宽；未做训练/数据供应链审计。 | **仅研究参考**；不引入，保持策略/风控与 DSH 隔离。 |
| [AI4Finance-Foundation/FinRL-Meta](https://github.com/AI4Finance-Foundation/FinRL-Meta) | `286fef6c828a02a2ccf807c05b292d8cb28f8e95` | MIT（`LICENSE`） | 市场环境/基准层；requirements 含 CCXT、Gym、NumPy/Pandas、市场日历。 | 数据源和环境脚本需逐个验证，不能把 benchmark 当生产行情。 | **借鉴环境测试矩阵**；不引入环境代码。 |
| [AI4Finance-Foundation/FinRL_Crypto](https://github.com/AI4Finance-Foundation/FinRL_Crypto) | `495a4286e293e55d334680d821b93ac658abff80` | MIT（`LICENSE`） | 面向 Binance 的加密 DRL 示例；`requirements*.txt`，固定 Torch 2.0.1、NumPy/Pandas 旧版本。 | README 要求 Binance API keys；存在密钥误配和过拟合风险，未运行任何脚本。 | **不引入**；仅参考防过拟合实验设计，Bybit 凭证永不交给模型/第三方脚本。 |
| [AI4Finance-Foundation/ElegantRL](https://github.com/AI4Finance-Foundation/ElegantRL) | `24228304867bdc80165de435a598ef90b1893598` | Apache-2.0（`LICENSE`；`rlsolver/LICENSE`） | 轻量深度 RL；Torch、NumPy、Gymnasium；`rlsolver` 子树。 | 轻量不等于安全；训练代码、模型文件和环境仍需沙箱。 | **不引入**；只参考算法单元测试，保持生成算法隔离。 |

## 适配边界与安全决策

1. 除下述 Nautilus 强制采用项，其他参考仓库仅吸收可独立验证的概念。原始附件 §6.1/12 要求 NautilusTrader 为唯一交易执行核心；不允许以复杂度或现有 TS 实现取代该要求。当前直接 TS 下单路径仍是未修复 drift，不能声称完成执行集成。
2. 不复制不可信策略、提示词、模型权重或密钥脚本。Nautilus 采用官方原生 Adapter/OMS/Execution Engine 依赖，不重写为第二套 REST 执行器；其他参考项目保持只读研究。所有引入保留来源、精确版本/hash、许可证和供应链记录。
3. Mainnet 默认关闭；第三方代码不得在 Harness 进程内执行，也不得读取凭证。所有真实订单仍受独立账户、余额、精度、名义额和风控门禁约束。
4. GPL-3.0 仓库（Freqtrade 两项）和 Commons Clause（vectorbt）不进入本项目发行物；Apache/MIT/LGPL 不免除版权/NOTICE 和依赖审查。Nautilus 的 LGPL 组合发行、可替换性、对应源代码/重链接和安装信息等义务需按实际产物复核，独立进程不等于自动豁免；本报告不作法律结论。

## 可复核命令与结果

```text
$ git ls-remote https://github.com/AI4Finance-Foundation/FinRL_Crypto.git HEAD
495a4286e293e55d334680d821b93ac658abff80	HEAD

$ find /tmp/bybit-ref-audit -maxdepth 2 -type d | wc -l
15  # 审计目录 + 14 个浅克隆（目录数随 Git 元数据实现略有差异）
```

未完成项：未运行第三方测试或依赖漏洞扫描；未逐文件审查完整提交历史；未验证各项目当前默认分支的发布包与许可证元数据是否与该 SHA 一致。刷新审计时必须重新执行 `git ls-remote` 并生成新 SHA 记录。

## Nautilus 决策更正的本轮证据

2026-11-17 已实际读取用户原始附件 §6.1、§12、§16，以及仓库 `host-tools-trade.ts`、Python workspace/engine pyproject、uv/pnpm lock。成功的只读浅克隆位于 `/tmp/bybit-nautilus-research`，`git rev-parse HEAD` 为 `ee28bfe123738d379166b123f1e142e8697c4bfb`。先前 SHA 本次 GitHub API/web 404，原因未确定，不继续宣称其已复核。上文其他 13 仓库的历史记录未在本轮重新验证。

[执行 ADR](../adr/nautilus-execution.md) 记录本轮实际读取的 upstream 文件、官方 Bybit 文档 URL、工厂/环境/产品 API、部分成交与撤单确认限制、幂等恢复、Mock/Sandbox 表面、下一切片 file manifest 及未完成项。当前无 Nautilus lock/安装证据；当前 Python 3.12 与研究的 2.x >=3.13 需要明确迁移；未下载/核验具体 wheel、未运行测试、未连接账户、未发订单。采用方向已修正不等于运行时 gate 通过。

## 2026-11-19 策略实现更新

仓库随后增加了依赖为空的 `python/packages/quant-strategies`，内含本地重写的 SMA/EMA 交叉、Donchian、ADX、时序动量、Bollinger/Z-score/RSI 均值回归、ATR 突破、funding carry 信号，以及 Alpha158 的 ROC、MA、STD、RSV、SUMP 五个因子表达式。固定源文件是 [Qlib `Alpha158` loader](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/qlib/contrib/data/loader.py)；本地 `THIRD_PARTY_NOTICES.md` 记录 MIT 来源与独立重写边界。

这不等于集成了 Qlib、Freqtrade/FreqAI、VectorBT、Hummingbot、TradingAgents、RD-Agent、FinRL、FinRL-Meta、FinRL-Crypto 或 ElegantRL，也没有把这些仓库的完整策略库、模型/训练框架、回测器或交易接口纳入运行时。内置算法目前只对规范化 OHLCV/资金费率快照输出有限目标敞口，元数据状态仍是 `research` / `not_started`；动态选择、持久版本、回测/OOS/走步验证、组合层和 Nautilus runtime 尚未连接。

## 2026-11-23 源码复核 · §6.2

通过免凭证 `git ls-remote --symref <GitHub URL> HEAD` 确认当前默认分支，用 `git clone --depth=1 --no-checkout --filter=blob:none` 读取匹配提交。使用 `git ls-tree` 检查目录，通过 `git show HEAD:<path>` 读取 README、许可证、清单、核心源码和相关测试。三个核心文件另从 GitHub raw 端点下载并逐字节核对 SHA-256。上游测试只作源码审阅。审阅范围包括以下实际读取的路径与其上下游接口。

| 项目 | 默认分支与提交 | 默认分支最近提交日期 | 提交内许可证 |
| --- | --- | --- | --- |
| TradingAgents | `main` · `9fa1196fffbcfd9de5146d2dd2869df84ab99838` | 2026-11-04 | Apache-2.0 |
| RD-Agent | `main` · `484776c211e4fbbeef03e0ec00d6bbee7362a4f4` | 2026-09-23 | MIT |
| Qlib | `main` · `54355232463878d2eebb91fe0ee5fa7fa1f5976c` | 2026-10-08 | MIT |

**TradingAgents。** `graph/setup.py` 按角色创建私有消息历史和工具循环，给每位分析员设置轮数上限，把市场、社交、新闻和基本面报告汇合后再进入多空辩论。`conditional_logic.py` 决定何时退出研究辩论和风险辩论。`research_manager.py` 和 `trader.py` 输出中间提案，`portfolio_manager.py` 优先使用结构化决策，存在自由文本回退。`checkpointer.py` 使用按标的组织的 SQLite 检查点，`memory/reflection.py` 在结果可观测后生成反思。读过的 `tests/test_structured_agents.py` 和 `tests/test_checkpoint_resume.py` 分别覆盖结构化回退和恢复上下文。`pyproject.toml` 要求 Python 3.11 或更高，声明 LangGraph、LangChain 提供商和 SQLite 检查点依赖。借鉴角色私有上下文、报告汇合和可复核决策。在 Bybit 上可对同一后续窗口测试有无辩论的效果，现有 DSH 流程保留严格 JSON、独立风控和原生执行边界。上游角色、模型提供商和数据适配器未引入。[图编排源码](https://github.com/TauricResearch/TradingAgents/blob/9fa1196fffbcfd9de5146d2dd2869df84ab99838/tradingagents/graph/setup.py) · [组合经理源码](https://github.com/TauricResearch/TradingAgents/blob/9fa1196fffbcfd9de5146d2dd2869df84ab99838/tradingagents/agents/managers/portfolio_manager.py)

**RD-Agent。** `app/qlib_rd_loop/quant.py` 分离假设、因子/模型实验、代码生成、运行和反馈，使用历史实验轨迹与并行上限。`quant_proposal.py` 在因子和模型方向间使用 bandit、模型或随机选择。因子和模型各有独立的 proposal 与 evaluator，`test/qlib/test_model_factor_proposal.py` 检查历史过滤和代码检查边界。`pyproject.toml` 要求 Python 3.10 或更高，`requirements.txt` 声明 Docker、OpenAI、NumPy、Pandas 和 MLflow 等依赖。`utils/env.py` 提供本地和 Docker 环境，其中有默认 bridge 网络和 Conda 安装流程。当前项目借鉴阶段分离和定额对照实验，使用自己的凭证隔离、时间切分与不可变实验记录。隔离验证和审批需要独立完成，上游运行时及生成脚本未引入。[研究循环](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/app/qlib_rd_loop/quant.py) · [假设选择](https://github.com/microsoft/RD-Agent/blob/484776c211e4fbbeef03e0ec00d6bbee7362a4f4/rdagent/scenarios/qlib/proposal/quant_proposal.py)

**Qlib。** `contrib/data/loader.py` 的 Alpha158/360 表达式构造器提供价格、成交量及滚动窗口特征，`contrib/data/handler.py` 和 `data/dataset/handler.py` 提供样本处理与标签边界。已读 LightGBM、XGBoost、PyTorch LSTM 接口、增强指数优化器、协方差收缩、在线管理器以及 DDGDA 滚动任务。`test_hist_workflow.py` 使用本地数据与模型权重检查工件信任边界，`test_handler.py` 覆盖数据处理。清单声明 Python 3.8 或更高、Cython、NumPy、Pandas 和 MLflow，模型及优化器引入 LightGBM、CVXPY、可选 PyTorch。原项目股票标签、市场日历和模型工件不能直接用于加密合约。当前仅独立实现五个公式，按 Bybit 闭合 K 线、可用时间、资金费率和费用验证。上游模型、pickle 工件、数据层和优化器未引入。[Alpha158 源码](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/qlib/contrib/data/loader.py) · [工件信任测试](https://github.com/microsoft/qlib/blob/54355232463878d2eebb91fe0ee5fa7fa1f5976c/tests/model/test_hist_workflow.py)

| Host 引用 | 固定文件 | SHA-256 |
| --- | --- | --- |
| `tradingagents` | `tradingagents/graph/setup.py` | `a2790ebd549ff082e114b43201997ac29b7e58d00e643536d4ced8e949c855be` |
| `rd_agent` | `rdagent/app/qlib_rd_loop/quant.py` | `f3e4d2f2bb74b12578860386ec96fc0d0c6f628105109a4d0db7091f254dbb2a` |
| `qlib` | `qlib/contrib/data/loader.py` | `814b7f7ab3d418ae3c87ce352220080b239eba2670eac9e38376b794be4075cb` |

`quant_get_research_reference` 返回来源、提交、许可、核对状态与本项目编写的审计笔记。团队中只有策略研究角色收到完整笔记。上游文件仅用于字节核对。其他仓库的源码层审计、第三方运行验证及候选算法的自动发现仍需完成。

## §6.5 pybit 请求及连接边界复核 · 2026-11-24

本次复核固定在 `2750a27279045c91e56f84b689c9f0f930a40efd`。许可证为 MIT。安装元数据要求 Python 3.10 或以上，声明 `requests`、`websocket-client` 和 `pycryptodome`。独立 Python 所有者及 TypeScript 只读适配器继续直接使用官方协议，本仓库未加入 pybit 包。 [许可证](https://github.com/bybit-exchange/pybit/blob/2750a27279045c91e56f84b689c9f0f930a40efd/LICENSE) · [安装元数据](https://github.com/bybit-exchange/pybit/blob/2750a27279045c91e56f84b689c9f0f930a40efd/setup.py)

`_http_manager.py` 将 GET 参数排序后拼成查询串，同一字符串进入认证计算和请求 URL。返回的订单或成交游标已经转义时，本项目先解码一次，再让现有 reader 统一编码及签名。签名 Mock 检查实际查询串。上游诊断模式可输出请求头，速率限制分支会等待并重试。本项目继续使用有总时限的读取、固定环境和路径以及脱敏结果。 [请求签名及诊断](https://github.com/bybit-exchange/pybit/blob/2750a27279045c91e56f84b689c9f0f930a40efd/pybit/_http_manager.py) · [本地验收](../../sdd/reports/BUILD_REPORT_DSH_VENUE_HISTORY.md)

`_websocket_stream.py` 按环境选择连接地址，用线程运行客户端，并在重连时重新认证、发送已记录的订阅及心跳。上游订阅恢复支持读取端采集。本项目的原生所有者另有代次隔离、签名 REST 对账和订单事件验收。此次只读复核了上游源码，运行验证使用本仓库的签名和私有流夹具。 [连接、认证和重新订阅源码](https://github.com/bybit-exchange/pybit/blob/2750a27279045c91e56f84b689c9f0f930a40efd/pybit/_websocket_stream.py#L107)

## 强化学习源码复核 · 2026-11-29

在临时目录中对五个公开仓库运行 `git clone --depth=1 --filter=blob:none --no-checkout`，确认提交并用 `git show` 读取许可证、核心源码、依赖或测试文件。五次克隆均退出 0。上游代码仅用于静态研究。执行证据来自本项目独立实现的离线 BTCUSDT 基线。 [实验结果](../../sdd/reports/BUILD_REPORT_OFFLINE_REINFORCEMENT_LEARNING.md)

| 项目 | 固定提交与许可证 | 源码行为与 Bybit 适配边界 |
| --- | --- | --- |
| FinRL-X | `4409abe925c904e570be78ebfb5e77ac3491dff8`，Apache-2.0 | `ExecutionManager` 将信号转为日期与标的索引的权重矩阵，限制权重、持仓数与总敞口。`BacktestEngine` 对齐交易日历，把权重与手续费函数交给 bt。可沿用目标权重接口，Bybit 资金结算与盘口成交由现有原生回放处理。 [权重矩阵](https://github.com/AI4Finance-Foundation/FinRL-Trading/blob/4409abe925c904e570be78ebfb5e77ac3491dff8/src/strategies/execution_engine.py) · [回测引擎](https://github.com/AI4Finance-Foundation/FinRL-Trading/blob/4409abe925c904e570be78ebfb5e77ac3491dff8/src/backtest/backtest_engine.py) |
| FinRL | `d08e638dc7cafd374a631d48573ad354b37687ad`，MIT | 加密环境从价格及特征数组模拟现金和标的数量，并按买卖比例扣费。ElegantRL 预测测试用 PyTorch 将模型对象持久化后读取。当前实验仅从受控数据计算动作价值表，并将永续合约结算与估计工件分别验证。 [加密环境](https://github.com/AI4Finance-Foundation/FinRL/blob/d08e638dc7cafd374a631d48573ad354b37687ad/finrl/meta/env_cryptocurrency_trading/env_multiple_crypto.py) · [预测测试](https://github.com/AI4Finance-Foundation/FinRL/blob/d08e638dc7cafd374a631d48573ad354b37687ad/unit_tests/agents/test_elegantrl_prediction.py) |
| FinRL-Meta | `fabd0077c1b6cb07d52d6de04315859705884696`，MIT | 多币种环境将手续费和现金余额写入状态变化，并用净值增量计算奖励。依赖包含 CCXT、Pandas 和 Stable-Baselines3。评估可复用同一轨迹比较不同策略的思路，并由本项目计算 Bybit 结算费用和离散手数。 [环境源码](https://github.com/AI4Finance-Foundation/FinRL-Meta/blob/fabd0077c1b6cb07d52d6de04315859705884696/meta/env_crypto_trading/env_multiple_crypto.py) |
| FinRL-Crypto | `495a4286e293e55d334680d821b93ac658abff80`，MIT | Agent 注册表提供 A2C、PPO、DDPG、TD3、SAC。SAC 以双 critic、目标网络与学习的熵温度更新。清单固定 Python Binance 客户端、Torch 2.0.1 和 NumPy 1.24.4。当前离线实验保留模型与市场适配器分离，使用 Bybit 已验证归档。 [Agent 注册表](https://github.com/AI4Finance-Foundation/FinRL_Crypto/blob/495a4286e293e55d334680d821b93ac658abff80/drl_agents/elegantrl_models.py) · [SAC](https://github.com/AI4Finance-Foundation/FinRL_Crypto/blob/495a4286e293e55d334680d821b93ac658abff80/drl_agents/agents/AgentSAC.py) |
| ElegantRL | `24228304867bdc80165de435a598ef90b1893598`，Apache-2.0 | DQN 使用回放缓冲区和软更新目标网络。该版本的 `AgentDoubleDQN` 对两个目标网络输出取逐动作较小值，再选择最大值。简化测试以 CartPole 检查批次形状和类型。本地实验按原论文用一套表选动作、另一套表估值。 [DQN 源码](https://github.com/AI4Finance-Foundation/ElegantRL/blob/24228304867bdc80165de435a598ef90b1893598/elegantrl/agents/AgentDQN.py) · [离散动作测试](https://github.com/AI4Finance-Foundation/ElegantRL/blob/24228304867bdc80165de435a598ef90b1893598/helloworld/unit_tests/check_agent.py) |

## 执行器、滚动训练与向量化回测源码复核 · 2026-11-29

四次 `git clone --depth=1 --filter=blob:none --no-checkout`、`git ls-tree -r` 与定点 `git show HEAD:<path>` 均退出 0。检查 README、许可证、依赖或打包清单、核心实现和相关测试源码。第三方项目的测试和交易环境保持未运行。

| 项目 | 默认分支、固定提交与提交日期 | 行为、依赖和 Bybit 适配 |
| --- | --- | --- |
| Hummingbot | `master` · `3351adad0a09f6a57a202219d3e52fe794672421` · 2026-11-18 | Apache-2.0，打包声明 NumPy 和 Cython。GridExecutor 按逐价层状态维护进场与退出委托，两端都确认成交后重置价层，停止时区分保留仓位和清理敞口。测试覆盖停止时保留持仓。Bybit 永续适配器依照开平仓目的确定 `reduceOnly` 和 `positionIdx`，其测试覆盖持仓模式与资金费信息。项目借鉴价层状态、风险触发退出和终态确认，策略回放和原生交易由 Nautilus 负责。 [网格源码](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/strategy_v2/executors/grid_executor/grid_executor.py) · [网格测试](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/test/hummingbot/strategy_v2/executors/grid_executor/test_grid_executor.py) · [Bybit 适配器](https://github.com/hummingbot/hummingbot/blob/3351adad0a09f6a57a202219d3e52fe794672421/hummingbot/connector/derivative/bybit_perpetual/bybit_perpetual_derivative.py) |
| Freqtrade 与 FreqAI | `develop` · `e7408a6d17cd8ef4d96165540d14f7fe90d07bca` · 2026-11-28 | GPL-3.0，主包要求 Python 3.12 或以上并使用 CCXT。FreqAI 可选依赖含 LightGBM、scikit-learn 和 joblib。DataKitchen 的切分默认保留时间顺序，也支持配置覆盖。模型训练可以沿用该交易对的初始模型并附带验证集与样本权重。源码测试包含跨时间粒度的合约回测范围一致性。项目借鉴顺序窗口和周期重估，执行独立的标签时间隔离与工件验证。 GPL 源码与模型序列化载荷留在上游。 [数据切分](https://github.com/freqtrade/freqtrade/blob/e7408a6d17cd8ef4d96165540d14f7fe90d07bca/freqtrade/freqai/data_kitchen.py) · [模型](https://github.com/freqtrade/freqtrade/blob/e7408a6d17cd8ef4d96165540d14f7fe90d07bca/freqtrade/freqai/prediction_models/LightGBMRegressor.py) · [回测测试](https://github.com/freqtrade/freqtrade/blob/e7408a6d17cd8ef4d96165540d14f7fe90d07bca/tests/freqai/test_freqai_backtesting.py) |
| Freqtrade 策略样例 | `main` · `f3340ce11f5bdf62f598522e64d1f5638eaa13f5` · 2026-09-08 | GPL-3.0，策略目录依赖 Freqtrade 的 `IStrategy` 与其指标环境。多周期样例合并一个固定参考标的的 15 分钟数据，另一样例从入场时的历史价位计算止损调整。目录检查未发现独立的依赖清单或测试套件。本项目的参考数据按动态标的权限与闭合 K 线时间绑定，信号继续通过独立风控，样例代码留在上游。 [多周期样例](https://github.com/freqtrade/freqtrade-strategies/blob/f3340ce11f5bdf62f598522e64d1f5638eaa13f5/user_data/strategies/InformativeSample.py) · [止损样例](https://github.com/freqtrade/freqtrade-strategies/blob/f3340ce11f5bdf62f598522e64d1f5638eaa13f5/user_data/strategies/FixedRiskRewardLoss.py) |
| VectorBT | `master` · `16eae937db92ce990db544af5ac9434b1b1f4226` · 2026-11-28 | 许可证是附 Commons Clause 条款的 Apache-2.0。运行清单使用 NumPy、Pandas 和 Numba。Portfolio 从订单数组、信号数组或状态回调消费输入。内核把成交和拒绝结果连接到现金、持仓与日志状态，测试覆盖费用、滑点、拒绝及共享现金。项目借鉴交易轨迹对照的验证方式，原生回放继续负责 Bybit 的合约规则与资金结算。 [许可](https://github.com/polakowo/vectorbt/blob/16eae937db92ce990db544af5ac9434b1b1f4226/LICENSE.md) · [回测内核](https://github.com/polakowo/vectorbt/blob/16eae937db92ce990db544af5ac9434b1b1f4226/vectorbt/portfolio/nb.py) · [组合测试](https://github.com/polakowo/vectorbt/blob/16eae937db92ce990db544af5ac9434b1b1f4226/tests/test_portfolio.py) |

研究工作区的可选 `vectorbt` 扩展固定到上述提交发布的 1.2.2。适配器把已封存的校准窗传给 `Portfolio.from_orders`，保留批量初筛证据，随后由 Nautilus 验证独立窗口。操作员从上游单独安装该依赖，许可证继续由上游条款约束。正式 DSH Bundle、默认量化引擎和引擎 wheel 的依赖清单均独立于这个扩展。 [发布元数据](https://pypi.org/project/vectorbt/1.2.2/) · [筛选设计](../../sdd/features/DESIGN_RESEARCH_PARAMETER_SENSITIVITY.md#vectorbt-calibration-screen)

## Qlib 正式发布版接入离线研究 · 2026-11-29

Qlib 的可选研究环境锁定 PyPI 的 0.9.7，对应上游提交 `da920b7f954f48ab1bb64117c976710de198373e`，按 MIT 许可使用。加载器通过公开接口从本地 Bybit 小时 K 线生成源版 Alpha158 因子。Qlib 的岭回归使用已到期标签拟合，预测数据集只含因子，Nautilus 负责留出段的合约回放。依赖及其传递闭包进入锁文件和 Python SBOM。 [上游源码及许可](https://github.com/microsoft/qlib/tree/da920b7f954f48ab1bb64117c976710de198373e) · [研究设计](../../sdd/features/DESIGN_RESEARCH_PURGED_MODEL.md#qlib-research-on-bybit-archives)


## TradingAgents 1.0.1 的独立评审

2026-12-03 再次从上游 `main` 核对提交 `121265d18d467ac717f7af99cb0d669c15d2e73c`。发布树包含 16 个 `SKILL.md`。其读取器要求内置技能使用与目录一致的名称、有意义的描述和非空正文。技能的描述让系统知道何时采用该流程，正文说明材料、取证顺序和应交付的结论。例如 `full-analysis` 把具体问题和日期传给有相关材料的专家，再把他们的报告按证据 ID 交给风险评审。该方法能移用于本项目的冻结提案、独立反方和到期观测。涉及公司估值和财报的专用流程不适合直接用于永续合约。[上游技能读取器](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/src/agents/skill-file.ts) · [上游综合研究流程](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/full-analysis/SKILL.md)

原有 `tradingagents` 引用固定早期 Python 图编排实现。新增的 `tradingagents_skills` 固定上游 1.0.1 的 `thesis-review` 和逐文件摘要，保留旧记录的来源。新版本将同一份投资论点及证据标识交给独立反方，要求列出能推翻论点的可观察变化。Bybit 研究团队据此把初始提案、证据、反例和后来的观测关联起来。策略是否具备交易资格仍由本地原生证据、风控与操作员审批决定。[上游固定提交](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/thesis-review/SKILL.md) · [同口径绩效比较](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/performance-comparison/SKILL.md) · [组合风险评估](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/portfolio-review/SKILL.md)
