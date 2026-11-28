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
