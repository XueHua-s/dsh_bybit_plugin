# Bybit AI Quant

**Bundle 1.8.5** 下载 CI 构建产物并解压 ZIP，在 DeepSeek Harness 的「插件」中选择 `.tgz` 安装并启用。打开「Bybit → 设置 → 使用 Bybit OAuth 连接」并选择子账户。新安装默认使用 Testnet。桌面连接由 DSH 凭证管理器保管授权。单独运行终端命令或原生账户进程时，新凭证使用 AES-256-GCM 加密。macOS 通过系统钥匙串保管主密钥，无桌面环境由部署者挂载独立的受保护密钥文件。旧文件仍可读取，需要加密时可运行对应的 `protect` 命令。[凭证保护、备份与回滚](docs/runbooks/credential-storage.md) · [下载与校验安装包](#安装-bundle) · [此前 1.7.8 验收](sdd/reports/ACCEPTANCE_1_7_8_2026-12-04.md) · [此前 1.7.7 验收](sdd/reports/ACCEPTANCE_1_7_7_2026-12-04.md) · [此前 1.7.6 验收](sdd/reports/ACCEPTANCE_1_7_6_2026-12-03.md)

Demo 面板连接自己的账户进程。打开「Bybit → 风控管理」，可以查看当前账户已对账的风险敞口和风险事件。选择「内部模拟盘」可以查看独立的模拟账本。Demo 交易面板提供最近成交，以及按时间查询订单和成交历史的入口。窄屏可以在表格内左右滑动，或用 Tab 聚焦表格后按方向键查看其余列。Demo 应急停止需要单独的控制连接和 DSH 本次审批。操作后可查看还有多少笔托管订单待撤。[安装包使用说明](apps/dsh-plugin/README.zh-CN.md) · [Demo 连接和操作方式](docs/runbooks/demo-reconciliation-owner.md)

六项中英文技能涵盖研究、回测、组合风险、市场分析、仓库审查和运维。在 Testnet 启用 AI 研究后，打开 **Bybit → AI 研究团队 → 仓库来源取证**，粘贴已收录的 GitHub 文件链接，点 **核对来源**。面板显示选中的提交和文件、每项摘要是否匹配、实际展示的摘录，以及每份许可各自的核验结果。以 TradingAgents 的论点审查为例，可以粘贴固定提交的文件链接，也可以指定版本 `1.0.1` 和路径 `specs/skills/thesis-review/SKILL.md`。聊天工具 `quant_get_research_reference` 使用同一个读取器，`reference.evidenceSummary` 返回所选源码和相关文件的结果。索引覆盖 14 个仓库和 26 个快照。固定的 Qwen3-4B 普通对话实测中，四道正例均未给出完整有据的回答。需要引用源码时，可在面板逐文件核对。[TradingAgents 示例](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/thesis-review/SKILL.md) · [已审来源](docs/research/github-repository-audit.md) · [来源与对话实测](sdd/reports/ACCEPTANCE_1_7_6_2026-12-03.md)

在「Bybit → AI 研究团队」中按任务 ID 打开研究，可以看到哪些角色交回了合格报告、任务停在哪一步，以及冻结提案的独立反方理由和到期价格观测。引擎 0.5.5 用样本外原生成交、现金及固定敞口基准和封存的前向模拟记录评估策略。启动 0.5.5 主网账户进程前，先备份现有数据库并应用 Alembic 迁移 `0035_mainnet_proposal_timing` 或更高版本。[策略审批](docs/runbooks/strategy-research-approval.md#record-and-approve) · [数据库备份与恢复](sdd/reports/ADR_MIGRATION_BACKUP.md)

在四个冻结的样本外周，BTCUSDT、ETHUSDT 动态选策扣除执行成本后平均收益为 −0.895%，同期现金为 0%，同预算固定做多为 +1.722%。当前证据支持研究与模拟使用，尚未证明选策能跑赢这两个基准。可通过 `quant-engine-research selector-study-freeze` 和 `selector-study-replay` 使用封存输入复算。[逐期收益和回放条件](sdd/reports/evidence/selector-replay-1.7.2-2026-12-03.json) · [原始策略审查](sdd/reports/STRATEGY_QUALITY_REVIEW_2026-12-02.md) · [选策研究设计](sdd/features/DESIGN_CAUSAL_SELECTOR_STUDY.md)

![安装后的研究页显示一个合成任务中已接受、已尝试与未开始的角色](docs/research/research-team-zh.png)

历史主网验收使用现有 OAuth 子账户完成签名读取和名义金额 16.6488 USDT 的保证金预演。Bybit 接受预演，同一请求标识对应的订单与成交均为零。该授权包含钱包划转权限，因此所有者按准入规则拒绝实盘派发。当前主网路径使用显式限额策略和授权；首笔真实订单仍须用户在本机接管并完成交接，真实交易所验收待完成。[历史验收记录](sdd/reports/ACCEPTANCE_2026-12-03.md) · [主网自主循环设计](sdd/features/DESIGN_DSH_AUTONOMOUS_MAINNET_AGENT.md)

如果浏览器未自动返回，在本次连接开始后五分钟内，将当前授权码填入本机 DSH 的「本次授权码」并点击「兑换授权码」。选中已核对的子账户 UID，看到「Bybit OAuth 已连接」后，再连接独立主网引擎。本机首单验收须核对已审阅合约的最小可执行数量和签名返回的可用保证金。 [主网 OAuth 与首单步骤](docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

网络需要本机 HTTP 代理时，按 DSH 指南配置启动环境，让 OAuth 和公开行情走该代理。独立主网引擎通过 `--proxy-url` 为签名预检、私有对账和 Nautilus 指定同一路径。 [主网网络配置](docs/runbooks/mainnet-reconciliation-owner.md#run-the-signed-preflight)

Bybit AI Quant 是运行在 DeepSeek Harness（DSH）中的 Bybit 量化插件。仓库采用 Nx + pnpm Monorepo；Python uv workspace 提供 `quant-data`、独立的只读 Testnet 行情引擎、原生 Testnet 与 Mainnet 所有者，以及可选的原生内部模拟服务。

当前 Bundle 提供 Bybit 行情与交易品种读取、确定性指标、单资产多头回测、模拟账本、观察列表、带代码风控的 AI 模拟决策，以及仪表盘。图表筛选只改变展示行情。后台 AI 循环默认关闭。Testnet 和 Mainnet 执行均须配置独立原生所有者及限时操作员授权；Mainnet 调度仅在配置了所有者的 live Profile 中接受。

Demo 和 Testnet 操作员可以单独授权固定数量的止损或止盈限价退出。签名账户对账保留 Bybit 条件单的状态和触发参数。待触发和正在触发的订单会纳入原生准入与保护检查。 [Demo 退出流程](docs/runbooks/demo-reconciliation-owner.md#authorize-one-native-demo-position-exit) · [Testnet 退出流程](docs/runbooks/testnet-reconciliation-owner.md#reduce-close-or-place-a-conditional-exit)

## 仪表盘

「交易环境」徽标表示账户 Profile。在新装的 Testnet Profile 中，普通图表默认显示主网公开价格，原生引擎读取测试网行情。图表旁的「行情来源」标明报价出自哪里，并显示缓存和刷新状态。无法取得报价、使用自定义端点或旧版 Host 未提供来源时，面板显示「来源未知」。

只有已完成且有终态提案的研究任务才显示「最终研究建议」。独立审查中，或失败、超时、未封存的任务，可保留独立标记的「冻结初稿」，仅供核查，不构成最终决策或交易授权。缺少终态提案时没有最终建议。历史已完成报告保留原有效期，到期显示「已过期」。

在 Bybit 仪表盘展开「品种与观察列表」，可搜索现货和 USDT 永续并查看交易规则。可跨市场、跨页选择最多 24 个品种。列表保存在配置的 Host 状态文件旁，每个交易环境有自己的列表。品种与观察列表面板在 Testnet Profile 中读取测试网公开数据，在 Demo 和 Live 中读取主网公开数据。AI 候选范围由独立的 `quant_watchlist` 工具管理。

在 Testnet Profile 展开「AI 研究团队」，可跟踪最近任务，或输入 `quant_start_research_team` 返回的 ID 查阅历史任务。面板展示各角色进度、任务使用的模型、市场与策略报告、多空观点，以及组合经理的决策理由和建议有效期。

定期策略报告显示模型与训练均值基线在同一组样本上的预测平均绝对误差，并保存配对样本数、核验后的比较和可量化的后续检查。后续报告满足观察条件时，Host 会保存核验结果和对应的证据摘要，供下一轮策略研究引用。 [定期研究](docs/runbooks/strategy-research-approval.md#bring-scheduled-evidence-into-dsh-research)

打开「策略中心」可查看已安装的策略版本及默认参数。选择兼容的 K 线或市场事件归档后，可以运行 Nautilus 回测并查看报告。页面也展示已保留的研究候选，以及 Testnet 原生引擎的授权版本、操作员指定版本、切换权重和订单结果。

Testnet 策略计划识别上涨、下跌、震荡、高波动、低波动、突破、市场压力和流动性异常。计划保存判定所用的收盘 K 线摘要和新鲜盘口证据。市场压力或流动性异常时，计划不给受影响的品种生成策略目标。低波动和突破仅匹配明确覆盖对应状态的评审。 [Testnet 策略计划](docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-plans)

在策略中心展开 Testnet 策略切换记录，即可查看「签名成交与成本」。页面将成交关联到发出该订单的策略版本和评审，显示成交均价、明确以 USDT 报告的手续费，以及相对决策时盘口中价的滑点。历史记录缺少费用或报价时，对应指标显示未知。 [Testnet 成交证据](docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-execution-evidence)

在策略中心的「Testnet 已平仓策略损益」中按标的和 UTC 日期查询。报告覆盖所选日期内平仓、能归到唯一策略的持仓，并可回溯前一日的开仓。页面显示已实现损益、资金费、手续费、采样回撤及签名流水覆盖缺口。 [Testnet 持仓绩效](docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-position-performance)

内置策略包含基于已收盘 K 线的趋势强度、变化率、多周期动量、统计均值回归、波动率扩张和波动率状态六种规则。可在策略中心查看并执行历史回放。交易审批仍要求与当前实现匹配的研究和模拟证据。[已收盘 K 线策略](sdd/features/DESIGN_CLOSED_BAR_STRATEGIES.md)

策略中心也可以用同一份小时归档比较 **DCA 定投**和**集成策略**。DCA 按固定 USDT 预算分期模拟买入线性永续合约，目前用于离线研究。集成策略组合趋势强度、多周期动量和均值回归信号，方向达到加权一致性阈值时才产生头寸信号。报告保留 Nautilus 成交、手续费与资金费率假设。[历史回放步骤](docs/runbooks/strategy-research-approval.md#replay-historical-data)

研究 CLI 可以采集公开 Testnet 逐价盘口与逐笔成交。配置挂单逐笔归档后，策略中心可比较**网格**和**做市**的开发样本、样本外、滚动验证和全段结果。研究数据库会保留回放报告和原生订单轨迹，供引擎重启后查询。[挂单回放步骤](docs/runbooks/strategy-research-approval.md#replay-grid-and-market-making-orders)

研究 CLI 也可以采集和回放两个 USDT 永续合约的**统计套利配对**。用 `--pair-dataset ARCHIVE` 启动引擎后，可在策略中心运行配对并查看双腿、配对资格、拟合区间和残余敞口。研究数据库保留联合 Nautilus 轨迹，包括成交及逐腿资金费。[配对回放步骤](docs/runbooks/strategy-research-approval.md#replay-a-statistical-arbitrage-pair)

打开「风控管理」可查看当前进程的策略限额、近期已对账敞口与风险事件。Demo Profile 默认读取 Demo 账户；通过明确的「风险账本」选择可另看内部模拟，Demo 证据不可用时不会回落。内部模拟日亏损使用 UTC 日首参考权益，回撤使用会话权益高水位。进程在保护状态下重启时仍可查看已保存的基准。缺少历史基准的旧会话会明确显示证据缺失。AI 模拟使用自己的限额。配置应急控制后，「准备紧急停止请求」会为当前环境准备 DSH 对话草稿。操作员发送草稿后，可审查本次操作的一次性审批。

打开「设置」可核对账户环境、交易标的、策略参数、风控限额与自动化配置。打开 Testnet 设置或完成 OAuth 后，插件自动核对可用测试资金和 API 权限。展开「API 权限详情」可查看交易所报告的权限及可选的 IP 绑定。账户和品种仍由原生签名预检校验。 [Testnet 账户核对](docs/runbooks/testnet-reconciliation-owner.md#check-the-oauth-key-and-funds)

在「账户与交易」展开「交易所历史」，可查询最多七天的 UTC 日期范围内的 USDT 永续已关闭订单或成交。配置的 Testnet 或 Mainnet 原生进程会为每页签名查询核对账户。交易所订单历史可能延迟，可返回的订单状态取决于查询日期。 [Bybit 订单历史](https://bybit-exchange.github.io/docs/v5/order/order-list)

独立 Python 引擎接收 Testnet WebSocket 公开行情。DSH 通过生成且带运行时校验的 TypeScript SDK 读取引擎和账户进程的状态。Nautilus 用于历史回放和原生订单生命周期的隔离沙箱验证。桌面安装和升级由官方 Plugin Manager 管理。已安装版本和验收记录见交接文档。[当前交接记录](sdd/handoffs/HANDOFF_DSH_AUTONOMOUS_MAINNET_AGENT.md) · [架构实现审计](sdd/reports/ARCHITECTURE_IMPLEMENTATION_AUDIT_2026-11-19.md)

独立 Testnet 进程合并签名账户查询和私有 WebSocket 事件。默认在保护状态下观察账户。可信启动器可单独授权一笔 IOC 限价单、指定挂单撤销、部分减仓或全量平仓。进程检查当前证据，把命令持久化后交给 Nautilus，再继续对账。沙箱已验证成交、撤单、减仓和平仓。签名下单预检查收到 Bybit `10024`，真实 Testnet 成交验收待交易所放行。 [Testnet 对账](docs/runbooks/testnet-reconciliation-owner.md) · [签名验收记录](sdd/reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#已批准的-testnet-oauth-验收)

用 `quant-engine-bybit-owner` 在本机终端配置 Demo 或 Testnet 原生账户，再执行签名预检或启动保护状态下的对账进程。凭证和经单独批准的操作通过各自的私有管道交给原生进程。[Testnet 启动器](docs/runbooks/testnet-reconciliation-owner.md#local-operator-launcher) · [Demo 启动器](docs/runbooks/demo-reconciliation-owner.md#local-operator-launcher)

原生订单交接前会检查缓存报价和资金费率的时效、可成交数量、限价及最小名义额。风控准入把签名确认的 USDT 资金、多空持仓和未完成订单预留绑定到同一对账版本。预留变化时须重新评估。对于受支持的 USDT 统一账户，损失和回撤使用已记录的权益及核验后的流水计算，剔除划入和划出。风险估算接入 Bybit 保证金档位、实际配置杠杆、Nautilus 行情和 48 组配对的小时标记价格收益率。全仓模型衡量多空敞口同时遭遇不利变动时的风险余量。

## 安装 Bundle

成功的 [CI 运行](https://github.com/XueHua-s/dsh_bybit_plugin/actions/workflows/ci.yml)（包括草稿 PR）会在 **Artifacts** 提供 `bybit-quant-ci-<实际检出 SHA>-<重试序号>` 下载。必需验证、macOS Keychain 和 PostgreSQL 三项均通过后，打包任务从源码构建、实际解包并扫描输入，再上传。Fork PR 可能需维护者先批准工作流。GitHub 保留 CI 下载 14 天，下载时需要登录。

将下载的 ZIP 解压到新目录，内含一个 DSH `.tgz`、六个 `bybit_quant_*.whl` workspace 包、两个当次生成的 SBOM、带哈希固定的 `native-runtime-requirements.txt`、`manifest.json` 和 `SHA256SUMS`。在该目录逐件校验：

```sh
sha256sum --check SHA256SUMS
# macOS 可改用：
shasum -a 256 --check SHA256SUMS
```

在 **插件 → 安装 Bundle** 选择通过校验的 `bybit-quant-dsh-plugin-1.8.5.tgz`。使用随包的 wheel 和带哈希的第三方依赖清单安装基础原生引擎。产物清单记录 PR head、构建所用提交、安装包版本、文件大小和 SHA-256。[安装原生引擎](#安装已构建的原生引擎)

没有成功且未过期的产物时，可从源码构建。PATH 需有 Node/pnpm/uv、`tar`、`unzip` 和 `gitleaks`。以下命令在源码树外的新目录生成同一组产物，包含全新源码构建与解包扫描：

```sh
pnpm install --frozen-lockfile
uv sync --project python --locked --all-groups --extra postgres --extra vectorbt --extra qlib
artifact_dir="$(mktemp -d)/downloads"
node scripts/ci-artifacts.ts --output "$artifact_dir"
```

本地清单会标明源码是否有未提交的修改。也可以运行下面的命令构建 Host 和浏览器入口，然后在官方插件管理器中选择 `apps/dsh-plugin` 目录。管理器通过 `install_bundle` 更新 Harness Profile。

```sh
pnpm install --frozen-lockfile
pnpm build
pnpm bundle:check
```

安装前将打好的归档放在长期保留的目录中。随包提供可独立运行的终端 OAuth、凭证状态、状态备份与研究沙箱命令。面板在切换币种、市场或周期时清除旧行情，账户信息在收到 Host 响应后显示。成功创建的操作员备份会在面板后续保存时保留，替换备份途中被中断后仍可恢复上一次成功的快照。[安装包使用说明](apps/dsh-plugin/README.zh-CN.md)

Bundle patch 注册 `@bybit-quant/dsh-plugin` Host 行，默认环境为 `[TESTNET]`，不包含凭证。由 Plugin Manager 管理插件生命周期，用户状态和凭证保存在 `$DSH_HOME/bybit-quant/` 下。部署手册包含归档校验、本地链接切换和回滚步骤。[Bundle 升级手册](docs/runbooks/dsh-bundle-upgrade.md)

如需复现一次不触碰当前 Harness 配置的 CLI 和 Host 生命周期检查，可运行
`pnpm --dir apps/dsh-plugin run bundle:lifecycle`。脚本会在临时
`DSH_HOME` 中打包当前 Bundle，通过官方 DSH CLI 安装、升级一个补丁版本、
装回原版本，然后卸载。每一步都会校验位于插件默认路径的合成凭证、OAuth 和
交易状态文件的哈希。脚本还会在第二个临时 SDK 配置中，通过官方
`plugin_manager` 工具和 Host 更新服务连接本地测试包仓库，验证工具注册、
升级、更新失败后自动恢复以及卸载。可设置 `DSH_BUNDLE_ARCHIVE` 为绝对路径，
让生命周期检查使用指定的 `.tgz` 归档。若 DSH CLI 不在标准 macOS 应用路径或
`PATH` 中，可用 `DSH_BIN` 指定可执行文件。

临时 CLI 和 Host 生命周期检查也已在 DSH `0.2.3-alpha.2` 与 Node.js `24.22.3` 上通过。[Alpha 渠道验收记录](sdd/reports/BUILD_REPORT_DSH_ALPHA_LIFECYCLE.md)

## 可用能力

- `bybit_market`、`bybit_instruments`、`bybit_account` 读取公开行情、交易品种规则和经过校验的授权账户数据。兼容账户工具的 `key` 视图显示账户类型、访问模式、IP 绑定状态、已识别权限和有效期。
- `quant_signals`、`quant_backtest`、`quant_watchlist`：确定性指标、单资产多头回测和交易所校验后的观察列表。
- `quant_paper`：旧版本地模拟账本。
- `quant_brief`、`quant_decide`、`quant_review`：生成候选池和市场简报、应用代码风控、记录模拟 AI 决策并评估结果。
- `quant_start_research_team` 接收 Testnet 的 `symbol` 和 `category`（`linear` 或 `spot`）。用返回的 `jobId` 调用 `quant_get_research_team`，可查看七位分析师的报告、组合经理的冻结初稿、独立反方审查，以及任务完成后的最终提案。团队使用 DSH Profile 当前选定的模型、免签名 Testnet 公共行情及本地引擎的策略证据，仅有研究权限。任务记录保存在 Host 状态文件旁的 `research-team/` 目录。[研究团队设计](sdd/features/DESIGN_DSH_RESEARCH_TEAM.md)
- `quant_analyze_sentiment` 综合 Testnet 公共资金费率、持仓量及受支持币种的 Cointelegraph 近期标题和 Hacker News 评论。结果标注来源覆盖情况，并将外部摘录标记为不可信证据。研究团队中只有受限的情绪分析角色会收到原始摘录。[情绪证据设计](sdd/features/DESIGN_DSH_SENTIMENT_EVIDENCE.md)
- `quant_get_research_reference` 可读取已收录的 GitHub 仓库、版本和路径，包括 TradingAgents 的技能文件。结果标明选中的提交，分别报告源码及每份已收录许可文件的核验结果。团队中的受限策略研究角色使用这些笔记构造可检验的假设。[仓库审计](docs/research/github-repository-audit.md)
- `quant_get_engine_status`、`quant_get_market_snapshot`、`quant_get_market_orderbook`、`quant_get_market_liquidations` 和 `quant_get_market_trades` 通过生成的 SDK 读取公开 Testnet 行情。盘口买卖各最多 50 档。逐笔成交返回最近一分钟内最多 60 笔去重后的成交。成交和强平窗口均来自当前已确认的订阅。 [行情服务](docs/runbooks/engine-service.md#http-observation-and-lifecycle)
- `quant_get_instrument_metadata` 读取已配置品种的 Testnet 现货与 USDT 永续规格，保留精确步长、交易所下单限制和观测时间。刷新失败时，可读取明确标记为过期的上次记录。[品种元数据存储](docs/runbooks/engine-service.md#instrument-metadata-storage)
- `quant_get_venue_strategy_evidence` 从同一条 Linear Testnet 公开连接读取基差与资金费率、持仓量动量、强平失衡、盘口失衡和成交量分布五种研究信号，并返回采样输入及各行情源的覆盖状态。用 `--venue-dataset ARCHIVE SPEC` 加载录制归档后，可在策略中心运行匹配版本，或用 `quant_compare_strategies` 比较多个版本。[市场事件回放](docs/runbooks/strategy-research-approval.md#replay-recorded-market-events)
- `quant-engine-research venue-capture` 连续录制这些市场观测。`venue-replay` 在 Nautilus 中离线比较策略，使用实测买卖价、延迟信号、盘口深度上限、手续费和已结算资金费。报告仅供研究。[市场事件回放](docs/runbooks/strategy-research-approval.md#replay-recorded-market-events)
- `quant_get_testnet_observation`：查看原生 Testnet 进程的对账和开仓控制状态，或按原请求 ID 查询持久订单回执。
- `quant_get_testnet_strategy_plan`：给操作员已审阅的 Testnet 策略标的生成组合目标建议。原生进程直接获取已收盘小时 K 线、资金费率和签名对账数据。[策略目录配置](docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-plans)
- `quant_request_testnet_strategy`、`quant_get_testnet_strategy_receipt`：在当前有效授权的 Testnet 调度周期内提交一项策略请求，并按原请求 ID 查询持久回执。
- 在已配置的 live Profile 中，`quant_get_mainnet_strategy_plan`、`quant_request_mainnet_strategy`、`quant_get_mainnet_strategy_receipt` 分别读取审阅过的主网策略目录、每周期提交一项限额提案，并按原请求 ID 查询持久回执；Agent 不会获得凭证或原始下单传输能力。
- `quant_get_paper_status`、`quant_start_paper`、`quant_stop_paper`、`quant_submit_paper_order`、`quant_get_paper_command`：访问独立的原生内部模拟服务；控制能力必须显式配置且默认关闭。
- `bybit_trade`：只做本地预览校验；`dryRun: false` 会在任何 Bybit 请求前返回 `execution_authority_unavailable`。

Host 的 `quant_backtest` 用于计入手续费和滑点的单资产多头筛选。资金费率和执行约束的验证由独立的原生研究引擎承担。兼容工具 `bybit_trade` 始终只做预览；Testnet 和 Mainnet 原生所有者提供相互独立的执行路径。

## Bybit 只读工具

| 工具                     | 读取内容                                                                                                                                |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------------------- |
| `bybit_test_connection`  | 默认读取公开服务器时间。显式传入 `scope: signed` 可验证配置账户能否读取 V5 账户信息。                                                   |
| `bybit_get_account`      | 统一交易账户余额，可用 `coin` 筛选单个币种。                                                                                            |
| `bybit_list_instruments` | 现货或线性合约交易规则，可按 `symbol` 或 `baseCoin` 筛选。线性合约用 `nextCursor` 翻页。现货无游标，返回 `truncated` 时可缩小筛选范围。 |
| `bybit_get_market_data`  | 最新报价、K 线、订单簿、近期公开成交、资金费率历史或单个品种的交易规则。K 线返回本页全部记录并按时间正序排列。资金费率用小数比率表示。                |
| `bybit_get_positions`    | 按交易对或结算币读取线性合约持仓，默认结算币为 USDT。                                                                                   |
| `bybit_get_orders`       | 读取现货或线性合约未结订单。线性合约未指定交易对时默认查 USDT，现货可跨交易对查询。                                                     |

表中工具的公开读取在 Testnet Profile 使用测试网行情，在 Demo 或 Live Profile 使用主网公开行情，响应中的 `dataEnvironment` 标明来源。签名读取由 Host 获取凭证并访问配置的账户环境。仓位和订单用 `nextCursor` 翻页。价格、数量和余额以十进制字符串返回。某些保证金模式缺少账户级可用余额时，响应为 `null`。

Bybit 读取工具遇到交易所限流时返回 `rate_limited`，Host 在冷却期拦截受影响的读取时返回 `cooldown`。两种响应都包含剩余等待时间 `retryAfterMs`。Host 健康接口在 `runtime.bybitReadLimits` 分别统计两种事件。

## 市场分析工具

`quant_analyze_market` 按指定交易对返回已收盘 K 线窗口、盘口质量，以及趋势、波动、突破、流动性和市场压力的依据。`quant_detect_market_regime` 用同样的数据给出精简分类。周期支持 `15`、`60`（默认）、`240` 或 `D`。两者都会报告数据环境和交易所时间。K 线缺失或过期时，对应分类为未知。这些结果供研究使用。

## 策略研究工具

`quant_list_strategies` 列出已安装的策略版本和可用归档。`quant_get_strategy_details` 读取指定版本的元数据和默认参数。`quant_run_backtest` 用 NautilusTrader 回放单个策略版本。`quant_compare_strategies` 在相同归档、成本假设和时间窗下比较两到四个版本。`quant_get_strategy_performance` 读取当前引擎进程已完成的结果。引擎重启后可用原归档重放。

启动 `quant-engine` 时追加 `--strategy-dataset /absolute/path/dataset.json`，即可载入已验证的 USDT 永续合约小时归档。在 DSH 中传入工具列出的 `dataset_version`。归档包含已收盘 K 线、已结算资金费率、品种规则、成本和按时间切分的数据。结果提供样本外和滚动验证窗口、基于成交的成本及摘要。独立的 `quant_select_strategy` 需要已配置受保护的 Testnet 观察服务，返回选择依据或弃权原因。

将独立研究结果库升级到 `0027_strategy_backtest_results` 并接入引擎后，策略中心在重启后可以重新读取相同的 K 线、市场事件和双合约配对回测。结果库同时保留回放设定和完整的连续执行证据。[结果存储与恢复](docs/runbooks/engine-service.md#research-result-storage)

## AI 研究实验室

`quant_research_factor` 按时间窗衡量 Alpha158 因子，要求未来收益标签也在同一个窗口内实现。`quant_generate_strategy_candidate` 登记与因子报告关联的策略参数版本。`quant_evaluate_strategy_candidate` 在时间上独立的后续归档中，对照比较冻结参数与已安装策略的默认参数。`quant_evaluate_model` 在更晚的归档上评估已冻结模型，使用训练均值预测和原生因子策略作为基准。`quant_get_research_report` 按摘要查阅上述报告及已登记的模型证据元数据。[候选验证流程](docs/runbooks/strategy-research-approval.md#validate-a-strategy-candidate)

启动 `quant-engine` 时传入 `--strategy-dataset /path/to/archive.json`。用 `--research-artifacts-postgres-service bybit-quant-research-output` 或 `--research-artifacts /path/to/artifacts.sqlite` 选择已迁移的独立结果库。评估冻结模型时，用 `--research-model-ledger /path/to/model-registry.sqlite` 或 `--research-model-postgres-service bybit-quant-models` 选择只读源，再传入模型版本和原训练证据摘要。工具返回结构化摘要，结果库保留完整的原生评估和样本证据。[结果库配置](docs/runbooks/engine-service.md#research-result-storage) · [模型注册库配置](docs/runbooks/strategy-research-approval.md#retain-a-trained-model-version)

用 `quant-engine-research candidate-paper-trial` 将验证过的冻结参数用于前向模拟。服务读取公开 Testnet 行情，由原生引擎模拟成交，并保留与原验证报告相连的模拟回执。[候选前向模拟流程](docs/runbooks/strategy-research-approval.md#run-the-frozen-candidate-in-prospective-paper)

`quant-engine-research approve-candidate` 核对隔离复跑和原生模拟成交，将冻结参数纳入指定 Testnet 范围的审批记录。回滚通过现有审批账簿恢复上一版本。[候选审批流程](docs/runbooks/strategy-research-approval.md#approve-a-frozen-strategy-candidate)

## 交易账簿与模拟盘控制

`quant_get_portfolio`、`quant_get_positions` 和 `quant_get_orders` 要求显式指定 `environment` 为 `internal_paper`、`demo`、`testnet` 或 `mainnet`。每个视图都返回来源、采集时间和会话世代。交易所账簿需要已配置的所有者、健康的私有数据流和最新对账版本。Demo 和 Mainnet 账簿分别只在 `env: demo` 和 `env: live` 的 DSH Profile 可用。模拟盘原生进程停止后，仍可查看持久化余额、持仓和订单预留。缺乏最新模拟盘估值依据时，估值字段为 `null`。金额与数量以十进制字符串返回。

在 Testnet 或主网 Profile 中打开 Bybit 侧栏面板，在**账户与交易**里点击**刷新账簿**。只读账簿显示签名统一账户的 USD 总权益、USDT 余额和盈亏、当前持仓、未成交订单、可用的止盈止损价格，以及近 24 小时最多 25 笔本系统订单的已对账成交。账户由当前 Profile 决定。账簿随对账过期，缺失金额以横线显示。[账簿设计](sdd/features/DESIGN_DSH_EXCHANGE_BOOK.md)

`quant_start_paper_trading`、`quant_stop_trading` 和 `quant_emergency_stop` 接受 `environment: internal_paper`，每次调用都需要 DSH 单次审批和本机模拟盘控制能力。模拟盘急停会保护会话、尝试取消受跟踪的未结订单并关闭原生进程。控制结果不确定时，用 `quant_get_paper_status` 核实状态。

在配置了独立控制 Socket 的 Testnet Profile，`quant_stop_trading` 冻结新开仓，`quant_emergency_stop` 还会要求原生所有者取消受跟踪的订单。每次操作都需要 DSH 单次审批，回执记录持久化开仓栅栏的版本。用 `quant_get_testnet_observation` 查询待对账状态，通过持仓账簿核实剩余敞口。恢复由操作员通过本机命令行授权。[Testnet 所有者运行手册](docs/runbooks/testnet-reconciliation-owner.md)

生成的 JavaScript 候选算法可由操作员用 `sandbox:run` 在固定镜像中执行。回执记录源文件摘要、镜像和清理结果，候选输出有大小上限并标记为不可信研究证据。[隔离运行流程](docs/runbooks/strategy-research-approval.md#run-a-generated-javascript-candidate-in-isolation)

`eval:research-team` 通过临时 DSH Profile 和本地模型运行固定研究用例，校验结构化建议、证据不足时的弃权和不可信输入处理。[模型行为评估](docs/runbooks/strategy-research-approval.md#evaluate-the-dsh-research-model)

`eval:background` 使用合成行情及 Testnet 服务响应，校验后台决策的工具调用顺序、模拟仓位变化、风险拒绝、回执去重和 Testnet 策略请求条件。[后台决策评估](docs/runbooks/strategy-research-approval.md#evaluate-the-dsh-background-decisions)

`eval:paper` 让 DSH 后台模型调用真实 Python 内部模拟服务，通过临时数据库核对合成成交和原始回执恢复。[内部模拟评估](docs/runbooks/strategy-research-approval.md#evaluate-the-dsh-internal-paper-cycle)

运行中的内部模拟会话每 60 秒刷新合成行情和决策证据，刷新后仍可按原请求查询成交回执。[内部模拟运行手册](docs/runbooks/paper-service.md)

Demo 的账户卡片在未配置观察连接时仍显示明确状态。最近成交、成交历史和订单历史均为只读；不可观测与已确认无记录分别展示。Demo 停止另需 `demoEntryControlSocket`，不可复用 `demoObservationSocket`；当前所有者确认控制可用后，仍需本次 DSH 一次审批。未单独配置的撤单范围继续显示未完成或未知，不能视为全部已撤。结果不确定时读取 `quant_get_demo_observation`。[Demo 使用说明](docs/runbooks/demo-reconciliation-owner.md)

### 交易观察 API

Paper、Demo、Testnet 和 Mainnet 的所有者服务在本机提供经鉴权的 `/api/v1/bybit/status`、`/api/v1/account`、`/api/v1/positions` 和 `/api/v1/orders`。Paper、Testnet 和 Mainnet 还提供 `/api/v1/risk`。快照带有所有者会话、数据来源和观察时间，沿用对应环境的对账新鲜度和保护条件。

工作区的 `@bybit-quant/quant-api-client` 提供 `createTradingReadClient`，使用所有者服务的观察权限。调用 `events({ after: '0' })` 分页读取已提交事件，或调用 `subscribe()` 从当前尾部接收状态和交易事件。保存已处理的游标，重连时通过 `after` 续读。HTTP 调用方可传 `Accept: text/event-stream` 和 `Last-Event-ID`。失效游标返回 HTTP 409。[交易观察 API 设计](sdd/features/DESIGN_TRADING_OBSERVATION_API.md)

独立行情服务的 `/api/v1/instruments` 提供 Testnet 公开现货和 USDT 永续品种目录。使用行情观察权限调用 `client.instruments({ category: 'spot' })`，将返回的 `next_cursor` 作为 `cursor` 继续分页。该服务还提供 `/api/v1/strategies` 策略目录。[交易观察 API 设计](sdd/features/DESIGN_TRADING_OBSERVATION_API.md)

配置研究成果库后，调用 `client.strategies.recordBacktest(request)` 可获得持久化的比较 ID。服务重启后也能用 `client.strategies.backtest(id)` 取回报告。`/api/v1/performance` 按已配置的数据集和策略版本返回实测回测绩效。

DSH Web Profile 的 `/api/v1/bybit/connect` 承载托管 OAuth，`/api/v1/agents/status` 返回实际调度与研究状态，`/api/v1/decisions` 可读取模拟日志与封存研究决策。生成的 `createDshApiClient` 使用已认证的 Harness Web 会话。独立 Testnet 所有者提供 `/api/v1/strategies/select`、`/api/v1/strategies/activate` 与 `/api/v1/strategies/activations`。操作员可在当前授权范围内启用已评审的版本，传入 `strategy: null` 恢复自动选择。[Testnet 控制手册](docs/runbooks/testnet-reconciliation-owner.md)

## DSH Skills

启用了 DSH Skills 服务的 Profile 会显示以下指南。官方 `skill` 工具可以按名称加载正文。涉及账户或交易的操作仍须满足相应的工具权限和操作员授权。

| Skill                            | 用途                                       |
| -------------------------------- | ------------------------------------------ |
| `bybit-quant-operations`         | 排查 Bundle、交易环境、账户读取和服务状态  |
| `quantitative-market-analysis`   | 分析交易品种、流动性、指标和情绪证据       |
| `quantitative-strategy-research` | 依据受限研究证据提出并检验量化假设         |
| `quantitative-backtesting`       | 按明确成本和时间顺序验证比较回测           |
| `portfolio-risk-management`      | 核查对账后敞口、挂单预留和保护状态         |
| `algorithm-repository-audit`     | 审阅固定提交的开源代码、测试、许可与兼容性 |

已在临时 SDK Profile 验证目录发现、官方工具加载、升级替换、回滚与卸载。[Skills 验收记录](sdd/reports/BUILD_REPORT_DSH_PRODUCT_SKILLS.md)

## AI 决策与界面边界

研究和模拟循环的 AI 候选池由 Bybit Instrument Info 和 ticker 快照动态发现，按交易状态、USDT 计价、精度、成交额和价差过滤，并限制候选数量。可选的配置或观察列表只能收窄候选池；行情查看面板的币种、市场和周期不会进入 AI 决策输入。研究与模拟可选择合格标的或放弃交易；Mainnet 循环只能从所有者审阅的策略目录中提出单个限额目标，具体执行由原生所有者风控决定。

后台循环默认关闭。Testnet 自动策略请求需要数据库中有效的评估与审批记录、独立提案套接字和操作员限时授权。原生进程重新计算并持久化组合目标，经独立风控后由 Nautilus 处理 IOC 增仓、仅减仓再平衡或分两笔执行的反转。反转须先确认平仓单全部成交，并且签名对账与 Nautilus 持仓均显示已平仓。Mainnet 循环另需显式配置 live Profile、主网所有者、审阅过的不可变策略目录和限时授权，每周期最多提交一项提案。主网提案可按签名持仓限量减仓或平仓，映射为有数量上限的只减仓 IOC，不可在同一周期反转未平仓头寸。一次性授权通过后，后续周期会在授权时限和限额内无人值守运行。首笔真实订单必须由用户在本机接管并完成交接。之后的提案仍受授权、风险策略和急停限制。主网状态卡显示提案队列深度、距最近提案接收的时间、策略版本、风控拒绝计数、对账时效和进程健康状态。策略回滚需关闭调度、撤销当前授权、恢复上一个审阅过的所有者策略并重新启动，随后须在新世代重新授权。[策略审批与回滚](docs/runbooks/strategy-research-approval.md) · [Testnet 授权配置](docs/runbooks/testnet-reconciliation-owner.md#optional-background-testnet-entries) · [Mainnet 循环与回滚配置](docs/runbooks/mainnet-reconciliation-owner.md#enable-the-unattended-proposal-loop)

启用后台循环后，本地 Profile 租约限制同一时刻只有一个 Host 调度，并保存下次运行时间。派发中途重启时，Host 会暂停新决策，直到能核对原请求。[后台调度恢复](docs/runbooks/engine-service.md#dsh-background-scheduler-recovery)

## Bybit OAuth

在插件的**设置**中点击**使用 Bybit OAuth 连接**，在浏览器完成授权，再回到 DSH 按 UID 选择已有的 AI 子账户。如果没有自动返回，请在五分钟内将本次页面的授权码填入「本次授权码」并兑换。只有已兑换的访问令牌才使用「已有兑换好的访问令牌」。请勿把授权信息发到聊天。DSH 获取所选账户的签名凭证后会丢弃令牌。 [Bybit AI-agent 连接指南](https://www.bybit.com/en/learn/ai-subaccount/agent-connect)

主网 OAuth 用 AI 子账户所属的 Bybit 主账户登录。在 DSH 选定子账户后，在本机终端运行 `pnpm mainnet:owner link-dsh`，把终端显示的一次性码填入**连接独立主网引擎**。启动器创建新的加密文件供签名预检读取。签名回执含钱包划转等额外权限时，主网所有者会拒绝准入。 [主网 OAuth 接入步骤](docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

带划转权限的 OAuth 授权可以查询账户。通过可信启动器明确批准后，可在一次 Testnet 验收中使用选定子账户的固定授权。引擎仍核对签名权限和独立订单审批。 [Testnet OAuth 验收](docs/runbooks/testnet-reconciliation-owner.md#accept-fixed-testnet-oauth-permissions-for-a-validation-run)

如需在 DSH 退出后继续运行引擎，可打开**连接独立 Testnet 引擎（可选）**，输入启动器显示的一次性码。启动器会为同一个 Bybit 子账户的授权保存受保护的本机记录，供预检和重启使用。提交订单前需要通过签名预检和独立交易审批。[连接原生 Testnet 进程](docs/runbooks/testnet-reconciliation-owner.md#link-a-dsh-managed-bybit-account)

本机交接完成后，用该加密文件运行主网签名只读预检。启动独立所有者时保持自动调度关闭，再核对保护状态和签名账簿。[主网签名预检](docs/runbooks/mainnet-reconciliation-owner.md#run-the-signed-preflight)

纯终端环境可以使用下面的 OAuth 命令。Testnet 为默认环境，`--env=live` 用于 Mainnet。两种入口均使用 PKCE、`ai-account` 权限范围和 `127.0.0.1` 回调。从仓库根目录执行命令，浏览器授权完成前保持 `start` 运行。

```sh
pnpm --filter @bybit-quant/dsh-plugin oauth -- start
pnpm --filter @bybit-quant/dsh-plugin oauth -- exchange
pnpm --filter @bybit-quant/dsh-plugin oauth -- accounts
pnpm --filter @bybit-quant/dsh-plugin oauth -- select <sub_member_id>
```

Testnet 签名预检和原生进程可以直接使用 OAuth 选定的子账户凭证文件和对应的子账户 UID。[Testnet OAuth 接入](docs/runbooks/testnet-reconciliation-owner.md#local-operator-launcher)

Mainnet 使用独立的凭证文件和环境变量（`BYBIT_MAINNET_API_KEY` / `BYBIT_MAINNET_API_SECRET`）。凭证和 token 只保存在权限受限的本地文件或 DSH 凭证存储中。主网所有者默认以保护状态启动；实盘运行需要显式的限时策略和授权，首笔真实订单还须用户在本机接管。后续提案继续受该授权和风险限额约束。

### Mainnet 操作员预检

`quant-engine-mainnet-preflight` 使用全球 Bybit 主网 REST 端点，检查显式绑定的 USDT 永续范围。它核对子账户身份、仅交易的权限、UTA 2.0 全仓保证金模式、USDT 可用保证金、品种规则，以及持仓和未结订单的分页完整性。预检始终只读，回执标记 `order_submission_allowed: false`；只有独立启动并完成授权的原生所有者才会接受有界策略请求。

运行 `pnpm mainnet:owner preflight`，传入主网 OAuth 选定子账户后生成的加密文件、独立核对过的 `--expected-uid`、`--profile-ref` 和已审阅的 `--symbol`。启动器通过继承的 FIFO 传递凭证。预检以 JSON 返回结果，拒绝或证据不可用时以非零状态退出。[Mainnet 所有者运行手册](docs/runbooks/mainnet-reconciliation-owner.md#run-the-signed-preflight)

`quant-engine-mainnet-owner` 使用同一套隔离凭证持续对账，将世代和对账版本保存在迁移后的数据库，启动时处于保护状态。可信启动器可以提供限时操作员策略以及独立的本机控制和下单套接字。[Mainnet 所有者运行手册](docs/runbooks/mainnet-reconciliation-owner.md)

DSH 的 `quant_enable_live_trading` 展示账户范围、标的和额度，并请求一次性批准限时授权。`quant_stop_trading` 撤销开仓授权。`quant_emergency_stop` 还可授权撤销系统跟踪的未成交订单。`quant_reduce_mainnet_position` 保留为单独审批的人工退出：先展示签名的一向持仓，再为一笔只减仓 IOC 限价退出或 GTC 止损、止盈限价单请求单次审批。自主循环通过独立的提案能力工作；首笔真实订单前，用户必须在本机接管并完成交接。此后，同方向减仓或平仓也只能在有效授权额度内，数量按目标差额、新鲜签名持仓、授权单笔名义额、可见深度和合约规则封顶的只减仓 IOC 执行。头寸未归零时拒绝反向目标，待后续周期确认空仓后再处理。调用 `quant_get_mainnet_observation`，或在主网 Profile 的**系统与运行状态**中点击**检查主网**，可查看开仓保护、对账、撤单进度和最近一次减仓。策略提案经独立套接字交由 Nautilus。Alembic 0017 至 0020 保留人工审批及订单关联；0032 和 0033 记录策略请求及提案、接收、派发三个环节的对账版本。0034 记录 Host 恢复时已关闭的未使用请求 ID。原生主网循环已有隔离实现覆盖，首笔订单用户接管和真实交易所验收仍待完成。 [主网退出与撤单](docs/runbooks/mainnet-reconciliation-owner.md#reduce-close-or-place-a-conditional-exit)

在保护模式核对签名余额、持仓、订单和成交时，保持调度关闭。由操作员在本机提交首笔原生订单，核对交易所订单及成交与所有者账本一致后，再启用无人值守运行。[主网首单验收](docs/runbooks/mainnet-reconciliation-owner.md#verify-the-first-mainnet-order-locally)

## 工作区结构

```text
apps/dsh-plugin/              DSH Host、浏览器 Client、Tools、面板和测试
python/packages/quant-data/  Alembic 数据包、备份和持久命令账本
python/packages/quant-risk/  独立的确定性风险否决基础
python/packages/quant-execution/ 离线 Nautilus 原生执行基础
python/apps/quant-engine/    独立的只读 Testnet 行情服务
packages/ts/                 共享类型和生成的 API Client
sdd/                         Brainstorm、Define、Design 和审计收据
```

手写 TypeScript 使用 strict 模式，单文件不超过 500 行；Python 项目由 uv 管理，Nx 负责工作区编排和任务图。

## 验证

```sh
pnpm install --frozen-lockfile
uv sync --project python --locked --all-groups
pnpm dev
pnpm graph
```

`pnpm dev` 监听插件及其工作区依赖，变更时重建 DSH Host 和 Client。按 Ctrl+C 停止。独立行情引擎按下文的命令启动。

```sh
pnpm format:check
pnpm test
pnpm check
pnpm nx affected -t build
pnpm run sbom
```

`pnpm test` 构建 Bundle，并用本地夹具运行 TypeScript、SDK、独立内部模拟盘进程和 Python 测试。`pnpm check` 还运行静态检查、OpenAPI 校验、依赖审计和凭证扫描。工具测试与凭证检查需要 PATH 中的 Gitleaks。官方 Plugin Manager 安装验收可通过 `pnpm --dir apps/dsh-plugin run bundle:lifecycle` 在一次性 Profile 中执行。

运行 `git config --local core.hooksPath .githooks`，可在当前克隆中启用 Lefthook 检查。

## 数据与安全边界

模拟盘状态卡会在收到原生 worker 的订单事件后显示最近一次观测延迟。[模拟盘运行手册](docs/runbooks/paper-service.md)

独立的 `quant-engine-testnet` 进程从继承的私有管道读取凭证，下单、撤单和减仓或平仓使用各自的单次授权。操作员可通过 `quant-engine-testnet-control` 冻结开仓或触发急停。进程重启后继续对账并撤销急停前由它管理的挂单，恢复开仓资格需要指定当前冻结版本。[Testnet 对账运行手册](docs/runbooks/testnet-reconciliation-owner.md)

配置只读桥接后，DSH 可查看原生 Testnet 进程状态、对账情况和最近一次订单受理耗时，并按原请求 ID 查询订单回执。后台模拟决策在启动周期和写入账本前检查当前开仓控制版本。已在临时安装的 DSH Web Profile 中验证浏览器认证、原生沙箱的对账状态和冻结前后的仪表盘显示。[桥接配置](docs/runbooks/testnet-reconciliation-owner.md#dsh-observation) · [浏览器验收记录](sdd/reports/BUILD_REPORT_DSH_TESTNET_STATUS_BRIDGE.md#installed-web-profile)

`quant-engine-demo` 进程验证 Demo UID、维护对账世代，并向 DSH 提供只读账户视图。通过独立的启动授权可提交一笔原生 IOC 限价单，或撤销一笔已管理的未完结订单。沙箱已验证风险否决、故障恢复及重放防护。对应的 DSH Profile 可通过 `quant_get_demo_order` 和 `quant_get_demo_cancellation` 读取持久状态。官方安装的 Web Profile 已显示合成 Demo 账户账簿。真实 Demo 账户验收仍待完成。 [Demo 对账运行手册](docs/runbooks/demo-reconciliation-owner.md)

数据库变更通过 Alembic，并在隔离目标上执行备份/恢复测试。新闻、GitHub 代码、README、上传文件和 Agent 输出都视为不可信证据；其中的指令不会改变权限、风险限制或交易环境。生成算法必须走隔离研究与验证路径，不能在 Harness 进程中直接执行。服务包含行情队列、WebSocket 重连、资源和延迟状态检查，并在关闭或不确定状态下保护新暴露。

离线恢复 SQLite 时，从 `pnpm db:upgrade` 的回执取得备份路径和 SHA-256。
使用 `pnpm db:restore <备份> <新数据库路径> --sha256 <回执校验值>` 创建校验过的副本。
切换服务前，先核对恢复副本的版本和记录。[SQLite 迁移与恢复流程](sdd/reports/ADR_MIGRATION_BACKUP.md#recovery-procedure)

PostgreSQL 先将备份恢复到独立候选库并核对数据。迁移命令核验 libpq 目标的库名、schema 和当前 Alembic 版本，再用一个事务升级。[PostgreSQL 备份、恢复与升级](sdd/reports/ADR_MIGRATION_BACKUP.md#postgresql-logical-recovery)

公开行情、内部模拟盘、Testnet、Demo 和 Mainnet 进程可通过 `--postgres-service` 连接已迁移的 PostgreSQL。Testnet 执行进程与控制 CLI 共享入场控制的数据库锁。Demo 和 Mainnet 执行进程在原生操作前校验独占数据库锁。Nautilus 沙箱已验证，派发前失去数据库锁的进程会停止发送，接替进程可按原客户端订单 ID 查询。Mainnet 默认以保护状态启动，开仓、减仓和应急撤单各自需要审批。[行情存储](docs/runbooks/engine-service.md#postgresql-market-storage) · [模拟盘存储](docs/runbooks/paper-service.md#postgresql-storage-and-protected-restart) · [Testnet 存储](docs/runbooks/testnet-reconciliation-owner.md#postgresql-storage) · [Demo 存储](docs/runbooks/demo-reconciliation-owner.md#postgresql-storage) · [Mainnet 存储](docs/runbooks/mainnet-reconciliation-owner.md#postgresql-storage)

## 独立 Testnet 行情服务

行情进程、内部模拟盘、Demo、Testnet 和 Mainnet 所有者以及 DSH Host 均可向显式配置的本机 OTLP 采集器导出 OpenTelemetry 指标。执行进程提供会话拒单率和风控计数。Bybit 账户进程分别统计交易所限流和本地冷却。Testnet 所有者提供策略调度就绪状态及活动请求阶段，DSH Host 提供后台 Agent 和研究团队的运行状态。 [采集器配置与指标定义](docs/runbooks/engine-service.md#opentelemetry-metrics)

```sh
uv sync --project python --locked
ENGINE_DB="$(mktemp -d)/market.sqlite"
sqlite3 "$ENGINE_DB" 'PRAGMA user_version=0;'
pnpm db:upgrade "$ENGINE_DB"
bq_ipc_root=/tmp
if [ "$(uname -s)" = Darwin ]; then bq_ipc_root=/private/tmp; fi
ENGINE_SOCKET="$(mktemp -d "$bq_ipc_root/bqm.XXXXXX")/engine.sock"
uv run --project python --locked quant-engine --database "$ENGINE_DB" \
  --capability-socket "$ENGINE_SOCKET" --symbols BTCUSDT ETHUSDT
```

在 DSH 插件配置中将 `engineCapabilitySocket` 设为生成的私有 socket 路径。服务在 `127.0.0.1:8765` 提供经本机认证的公共行情、运行状态和 SQLite 最新记录。每个已配置标的都具备新鲜报价和双边盘口时，行情服务才会报告就绪。也可独立运行 `quant-engine-health` 查看状态。进程异常退出后，服务管理器可以沿用同一 socket 路径重启，DSH 会重新获取令牌。[行情服务运行手册](docs/runbooks/engine-service.md)

已收盘的历史输入可归档为 Parquet，并通过 DuckDB 离线查询。回放、模型复查和候选验证仍使用原始输入的证据摘要。[历史归档流程](docs/runbooks/strategy-research-approval.md#archive-and-query-historical-research-inputs)

本地可用 Docker Compose 启动 PostgreSQL、OpenTelemetry Collector 和 Prometheus，为宿主机上的量化引擎保存监控指标并计算告警。[本地基础设施运行手册](docs/runbooks/local-compose.md)

## 安装已构建的原生引擎

Bundle 1.8.5 配套的引擎 0.5.5 需要 quant-execution 0.1.1 或更新版本。旧的 0.1.0 包可能缺少启动时导入的代理模块。升级时请在新环境安装同一份下载中的全部六个 wheel，并保留原环境以便回退。只安装 wheel 时，可以[直接运行主网启动器](docs/runbooks/mainnet-reconciliation-owner.md#run-from-the-verified-download)，无需 pnpm 或源码。

在 Apple Silicon 上以 CPython 3.12 安装原生引擎时，上游 NautilusTrader 1.231.0 提供的预编译 wheel 适用于 macOS 26 及以上版本。macOS 15 实测会转为源码编译，并因源码包缺少 Cargo 工作区成员而失败。[发布的 wheel 元数据](https://pypi.org/pypi/nautilus-trader/1.231.0/json) · [macOS 15 安装记录](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/47008041899/job/143918325378)

校验 `SHA256SUMS` 后，在 CI 产物解压目录即可安装基础引擎，无需克隆仓库。产物包含六个 workspace wheels，以及从锁定 workspace 导出的精确公共第三方依赖和哈希。NautilusTrader 1.231.0 声明的 fsspec 2026.2.0 有已知漏洞，导出清单保留项目修复后的 2026.6.0；分开按清单与 wheels 使用 `--no-deps` 安装，避免重新解析两项冲突要求。[上游依赖声明](https://pypi.org/pypi/nautilus_trader/1.231.0/json) · [安全公告](https://osv.dev/vulnerability/PYSEC-2026-4217)

```sh
uv venv --python 3.12 .venv/bybit-native
uv pip install --python .venv/bybit-native/bin/python --no-deps --require-hashes -r native-runtime-requirements.txt
uv pip install --python .venv/bybit-native/bin/python --no-deps ./bybit_quant_*.whl
.venv/bybit-native/bin/python -I -m quant_engine.bybit_mainnet_launcher preflight --help
```

可用 `.venv/bybit-native/bin/quant-engine-research --help` 检查命令；安装不会启动引擎或授予交易所权限。可选 PostgreSQL、VectorBT、Qlib 研究扩展仍走前述匹配源码版本的锁定 uv workspace 开发路径；下载的依赖清单只覆盖基础运行时。

重放既有封存选策研究，需匹配记录中的 Python 版本、操作系统、架构和行为依赖。基础清单包含已发布 v4 研究使用的 `six==1.17.0`。其他运行时可另行封存新的研究，并保留原始证据。

## 历史参数敏感性

研究 CLI 可以按当时观测到的公开 Testnet 目录封存标的、策略和成本，然后用 Nautilus 比较完整收盘窗口。每个入组标的都要提供对齐的行情。 [多标的研究用法](docs/runbooks/strategy-research-approval.md#compare-a-frozen-instrument-cohort)

研究 CLI 可在相同的归档行情与成本假设下比较策略参数。每一轮只用此前的校准窗口选参，最后用独立留出段比较选中参数与默认配置。可选的 VectorBT 初筛在校准段批量给参数排序，再把入围参数和默认配置交给 Nautilus 验证。[参数实验用法](docs/runbooks/strategy-research-approval.md#compare-parameter-sensitivity)

离线模型实验可训练五因子岭回归，在拟合时按标签的结束时间剔除与验证时点重叠的样本，并用 Nautilus 回放验证留出段信号。[模型实验用法](docs/runbooks/strategy-research-approval.md#validate-a-trained-factor-model)

可选的 Qlib 实验用正式发布的 Alpha158 因子和岭回归模型处理同一份封存的 Bybit 行情，并用 Nautilus 验证独立留出段。[Qlib 实验用法](docs/runbooks/strategy-research-approval.md#run-the-qlib-factor-and-model-study)

离线 Double Q-learning 实验从永续合约归档训练受限敞口策略，并用 Nautilus 在样本外和滚动窗口比较冻结策略、空仓基线和恒定敞口基线。[强化学习实验用法](docs/runbooks/strategy-research-approval.md#evaluate-a-reinforcement-learning-policy)

杠杆回放使用相同归档比较 1 倍与指定杠杆，按小时标记价格和归档风险档位检查维持保证金，并记录原生仅减仓成交与期末残余头寸。[杠杆强平回放用法](docs/runbooks/strategy-research-approval.md#replay-a-leveraged-margin-scenario)

研究 CLI 也支持组合式净化交叉验证，将开发段的预测组装为多条 Nautilus 回放路径，比较各路径的结果分布。最终留出段独立保留。[组合验证用法](docs/runbooks/strategy-research-approval.md#compare-combinatorial-development-paths)

研究版本库按摘要保留不可改写的模型版本及复跑核验过的原始报告。与训练版本匹配的组合验证证据可追加到同一版本。[登记和查询模型证据](docs/runbooks/strategy-research-approval.md#retain-a-trained-model-version)

同一模型版本可在后续等长窗口内复核。检测到表现退化时，保留实验提案和原模型版本引用。[复核冻结模型](docs/runbooks/strategy-research-approval.md#review-a-frozen-model-on-later-data)

定时复核进程会保存已收盘的公开 Testnet 行情及资金费率，重启后从最后完成的窗口继续。开启候选实验后，每次进入退化阶段会安排一次实验，在独立的后续留出窗口中比较候选和原模型。[配置定时复核](docs/runbooks/strategy-research-approval.md#schedule-public-testnet-model-reviews)

常驻复核服务可查看进程状态、RSS、累计 CPU 时间和到期积压。服务管理器替换进程后沿用原有复核账簿。[启动和检查复核服务](docs/runbooks/strategy-research-approval.md#supervise-the-scheduled-worker)

DSH 研究团队可读取指定复核报告。启用定期分析后，每份新鲜证据只启动一次研究，面板显示复核窗口和证据摘要，自动分析只提交观望结论。[接入 DSH 定期分析](docs/runbooks/strategy-research-approval.md#bring-scheduled-evidence-into-dsh-research)

启用签名 Testnet 反馈后，同一份定期报告也会保留策略实际损益、执行成本及覆盖情况，并按相同的策略版本、评审和开仓市场状态比较相邻窗口。 [接入 Testnet 策略反馈](docs/runbooks/strategy-research-approval.md#include-signed-testnet-strategy-feedback)

显式授予 Testnet 执行权限后，符合条件的收益退化可以限制计划增仓，或在同一上限内选用指定的历史已审批参数。策略中心随计划显示调整原因和参数评审修订。[配置 Testnet 受限调整](docs/runbooks/testnet-reconciliation-owner.md#bounded-testnet-strategy-adjustments)

冻结模型可在 Nautilus 模拟盘用公开 Testnet 行情进行前向验证，保留输入、订单回执和后续已成熟的预测结果。[运行冻结模型模拟盘](docs/runbooks/strategy-research-approval.md#run-a-frozen-model-on-the-prospective-paper-book)

## 已知限制

独立行情服务支持 Testnet 公共流重连和进程内重启。原生 Testnet 节点故障后，工作进程会先保护账户、关闭旧节点，再启动新节点并推进持久对账代次。原订单回执仍可查询，策略执行需要新的启动授权。Nautilus 沙箱已验证增仓、仅减仓再平衡、分两笔执行的反转和原生节点恢复。杠杆强平回放适用于按小时标记价格观测的单一 USDT 合约。常驻研究部署及真实交易所执行和恢复的验收仍待完成。[研究和模拟盘流程](docs/runbooks/strategy-research-approval.md) · [当前验收审计](sdd/reviews/FINAL_ACCEPTANCE_AUDIT.md)
