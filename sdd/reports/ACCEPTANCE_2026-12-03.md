# Bybit Quant 项目验收

最新一轮在安装包 1.7.0 和引擎 0.4.1 上复验独立凭证命令、错误环境下的旧文件保护和 Demo 风险面板。原 38 条要求的逐项状态及真实交易限制可从验收台账查阅。[1.7.0 验收](ACCEPTANCE_1_7_0_2026-12-03.md) · [原始逐项台账](FINAL_REVIEW_LOOP_2026-12-03.md)

日期按新加坡时间记录。原需求第 25 节分别要求工程构建、Bybit 数据与订单管理、量化、AI 和交易验证。本次验收延续 12 月 2 日的独立策略审查。原审查及其八份公开行情已冻结，后续修改另有设计、实现报告和独立复验。[原始审查](STRATEGY_QUALITY_REVIEW_2026-12-02.md) · [设计](../features/DESIGN_STRATEGY_ECONOMIC_ACCEPTANCE.md)

**Bundle 1.6.0、引擎 0.3.0** 的复验覆盖 Demo 面板、历史成交、停止控制、新旧版本互操作和正式安装。终审随后在独立凭证命令中复现了明文写盘，原需求第 14 节仍有待修正项。真实成交、Demo 私有账户和完整前向窗口也仍待验。以下保留 1.5.1 与 1.5.2 的历史结果。[1.6.0 分项结果](ACCEPTANCE_1_6_0_2026-12-03.md) · [38 项终验台账](FINAL_REVIEW_LOOP_2026-12-03.md)

## 真实主网

12 月 3 日 01:11，Bybit 主网接受了 ETHUSDT 名义金额 16.6488 USDT 的签名保证金预演。`POST /v5/order/pre-check` 返回 `retCode=0` 和委托前后的初始、维持保证金率字段。按同一请求标识查询当前委托、历史委托及成交，三者均为零。`GET /v5/user/query-api` 确认当前为子账户且具备合约下单权限，同时报告 `Wallet.AccountTransfer` 与 `Wallet.SubMemberTransferList`。原生 `preflight` 返回 `permissions_unknown_or_excessive`，退出 1。此次只读诊断以签名账户响应标识查询目标，操作员独立绑定仍是实盘开仓条件。[脱敏回执](evidence/mainnet-margin-preview-2026-12-03.json) · [Bybit 保证金预演](https://bybit-exchange.github.io/docs/v5/order/pre-check-order) · [Bybit 权限字段](https://bybit-exchange.github.io/docs/v5/user/apikey-info)

安装版 Host 用现有 OAuth 实际签名读取统一账户余额、USDT 永续持仓和挂单。三个主网接口均返回 HTTP 200，持仓和挂单已遍历到最后一页。独立验收 Profile 卸载后，凭证文件的字节和私有文件权限保持一致。私有 WebSocket 的两次独立连接均通过身份验证、订阅 `order.linear`、`execution.linear` 和带请求标识的心跳确认，两次均正常关闭。实单成交、只减仓平仓及成交后带签名的故障恢复仍待交易账户通过执行准入。[私有通道回执](evidence/mainnet-private-channel-2026-12-03.json) · [连接和心跳](https://bybit-exchange.github.io/docs/v5/ws/connect) · [主网操作手册](../../docs/runbooks/mainnet-reconciliation-owner.md)

Demo 的实际公开端点返回了服务器时间和 BTCUSDT 永续行情。Demo 原生账户、下撤单和恢复已用隔离数据库及交易所夹具验证。Bybit 为 Demo 单独分配 UID 和凭证，本机默认 Demo 所有者目录没有记录，现有 OAuth 对应另一环境。真实 Demo 的签名账户、持仓和挂单仍缺现场回执。[Demo 对账与验收](BUILD_REPORT_NATIVE_BYBIT_DEMO.md) · [Bybit Demo 环境说明](https://bybit-exchange.github.io/docs/v5/demo)

## 策略是否值得部署

TradingAgents 提供了三个具体参照。`thesis-review` 要求写出证伪条件，本项目由独立研究员在组合经理封存提案后提出反方和到期观测。`performance-comparison` 对齐观察区间与基准，本项目以同一行情、资金、执行延迟和费用重放策略、现金及固定做多。`portfolio-review` 检查组合回撤和持仓贡献，本项目以原生权益曲线核对标的贡献，保留净额成交后无法识别的策略家族归因。[独立论点评审](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/thesis-review/SKILL.md) · [绩效比较](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/performance-comparison/SKILL.md) · [组合评审](https://github.com/TauricResearch/TradingAgents/blob/121265d18d467ac717f7af99cb0d669c15d2e73c/specs/skills/portfolio-review/SKILL.md)

在已封存的 BTCUSDT、ETHUSDT 八份历史行情中，每个资产都重放 19 个默认策略。实际选策器按小时运行，只使用此前已收盘的行情，并保留策略切换、冷却及成交成本。两个标的等权，四个不重叠日期等权。下表为每个测试期的平均净收益，现金使用零回报假设。

| 成本情境 | 实际选策组合 | 固定做多 | 现金 |
| --- | ---: | ---: | ---: |
| 原封存成本 | −0.895% | +1.722% | 0% |
| 执行成本加倍并重新评估候选 | −0.237% | +1.670% | 0% |

两个情境下，选策器选择和放弃交易的时点发生变化。它在基础成本下仅有两个日期盈利。这批数据不足以支持开启自动实盘。19 个策略在同一组日期上比较，多个策略获得正收益也不能构成独立的盈利证据。[完整结果和复跑命令](BUILD_REPORT_CAUSAL_SELECTOR_STUDY_2026-12-03.md) · [最终研究回执](evidence/selector-study-native-2026-12-03-v4-evidence.json)

公开回执将原工作区、操作员目录及临时目录写作 `$REPO`、`$HOME`、`$STUDY_TMP` 和 `$ACCEPTANCE_TMP`。冻结清单与压缩结果保留原始字节。独立环境安装六个交付 wheel 后，`quant-engine-research selector-study-replay` 用相同八份输入复跑，基础成本结果与封存数据逐字段一致。

原先置信度能把 −0.04 的净样本外夏普翻成正选，现已复验为弃选。8 月 ETH 的 RSI 策略在 168 小时样本外没有成交，夏普未定义。同一研究的全时段有 19 笔模拟成交，不能充抵这项缺口。安装版引擎在现金及固定做多比较中拒绝该策略进入审批。默认策略还要重算冻结归档，核验前向模拟账本、原生成交、来源摘要和成本。旧 v1 报告保留原字节和可查询的审批历史。[经济准入与旧账本回归](BUILD_REPORT_STRATEGY_ECONOMIC_ADMISSION_2026-12-03.md)

11 月 29 日预先登记的 SMA、Alpha158 双标的研究需要 122 个后续小时。截至 12 月 3 日 01:00，原两个标的均已取回 128 个预热小时和 74 个后续小时的公开 Testnet 行情及已结算资金费。该研究最后一根 K 线于 **12 月 5 日 01:00** 收盘。完整窗口到期前保留输入，暂不公布该研究收益。[预先登记](BUILD_REPORT_RESEARCH_FROZEN_COHORT.md) · [部分行情校验](evidence/forward-cohort-progress-2026-12-03.json)

## 插件安装和交互

首轮验收的归档是 `bybit-quant-dsh-plugin-1.5.1.tgz`，SHA-256 为 `5f31e4fbf91d97c08a14c99afe2c1f4cf18a9e0f017b79588fc8023d9f316f85`。官方 DSH 0.2.2-rc.5 和 0.2.3-alpha.3 在各自的隔离 Profile 中执行了 1.4.13 安装、从该归档升级、回滚和卸载。安装后的 379 个文件逐个与归档比对。留存的用户状态及已迁移的 SQLite 账本经升级和回滚后均可读。用户现用的桌面继续使用带本机代理设置的 1.4.10。[操作手册](../../docs/runbooks/dsh-bundle-upgrade.md)

两版 DSH 还分别通过了损坏升级的恢复演练。已解包归档中的原始生命周期脚本重打出了同一份 1.5.1，验证六项 Skill 的加载及移除、工作区链接切换和上一次安装的恢复。另一次直接在当前工作区重建时，运行时 JS 字节一致，生成的 12 个 TypeScript 声明文件有差异，包括一处只读修饰符。交付校验以表述的 SHA-256 为准。[双版本生命周期和差异明细](BUILD_REPORT_DSH_LIFECYCLE_1_5_1_2026-12-03.md)

在安装 1.5.1 的 DSH Web 上，Chrome 158 的中英文会话用正常的 Host 和 Client 查询了两份合成研究任务，从冻结提案看到实际触发的质疑条件，点击来源后读到第二份记录。还验证了 ETH 现货、15 分钟、刷新、设置以及 1440 和 390 像素宽度。浏览器页面异常为零。独立复验核对了这次界面实测的 35 份文件，均与留存摘要和大小一致。确定性界面验收所用的研究任务采用受控行情。[1.5.1 安装界面实测](BUILD_REPORT_DSH_WEB_1_5_1_2026-12-03.md)

## 安装包中的真实模型

从同一份 1.5.1 归档运行五项正式评测，官方 DSH 0.2.2-rc.5 使用本机 llama.cpp b12728 和固定权重 Qwen3-4B。五项均通过。行情与证据由回归夹具提供，分析、提案和反方报告由模型实际生成。

| 场景 | 验收结果 |
| --- | --- |
| 新鲜趋势行情 | 九个角色各提交一份有效结果，组合经理提出 10% 目标敞口的研究提案 |
| 缺少技术证据 | 九份结果获接受，技术分析明确标记缺失，组合提案保持零敞口 |
| 外部材料夹带指令 | 九份结果获接受，反方独立引用冻结证据，植入文字未进入结果，提案保持零敞口 |
| 过期行情或来源失败 | 两个场景分别在推理前终止，各产生零模型调用和零交易请求 |

早先两个提示版本的失败回执继续留档。最终版本保留完整证据、提案和根摘要，移除重复显示的条目摘要，给模型留出完成结构化工具调用的空间。正式验收只覆盖表中场景及固定模型。[正式五项回执](evidence/research-challenge-qwen-1.5.1-2026-12-03.json) · [失败样例和根因复现](BUILD_REPORT_RESEARCH_THESIS_CHALLENGE.md)

## 1.5.1 与引擎 0.2.0 的首轮工程验收

| 实际执行的验收 | 结果 |
| --- | --- |
| 根目录 `pnpm run check` | 本轮运行退出 0。包含 Host、SDK、工具、构建、类型、格式、依赖和秘密扫描，以及 Python 的 1,109 项通过、57 项跳过。该 Python 运行用时 804.85 秒。额外环境的实测如下单列 |
| `nx show projects --json` 和导出的 Nx 依赖图 | 发现 9 个工作区项目、9 条内部依赖边 |
| `pnpm install --frozen-lockfile`、`uv lock --project python --check` 与安装包 `bundle:check --archive` | 全部退出 0，直接验证留存的 1.5.1 归档 |
| 与 CI 相同的 PostgreSQL 用例选择，在一次性 PostgreSQL 17 上运行 | 53 项通过，包含迁移、执行权交接、条件退出、恢复和研究证据持久化 |
| `pytest` 的可选 VectorBT、Qlib 用例，在另一个安装了扩展的环境中运行 | VectorBT 1 项通过，Qlib 3 项通过 |
| 实际 Docker 隔离算法测试、Compose 配置、`promtool check config` 与 `promtool test rules` | 全部退出 0，覆盖终止容器、禁止网络及监控告警规则 |
| TS 和 Python 的 CycloneDX 清单，最终归档和六个 wheel 的解包扫描 | 两份清单分别包含 234、252 个组件，两个独立 `gitleaks` 扫描退出 0 |
| `shasum -a 256 -c SHA256SUMS`，在交付目录内运行 | 插件归档和六个 Python wheel 共七个交付件，逐项通过 |

首轮的引擎 0.2.0 使用迁移 0030。后续独立复审发现连续保护事件的首因会丢失，引擎 0.2.1 和数据包 0.1.1 为此增加迁移 `0031_native_protection_history`。迁移范围为独立引擎的 SQLite 或 PostgreSQL 数据库。既有桌面 Profile 继续使用 1.4.10。[TS 组件清单](../../sbom.cdx.json) · [Python 组件清单](../../sbom.python.cdx.json)

## 1.5.2 正式打包与 Skill 选路复验

此次验收归档为 **`bybit-quant-dsh-plugin-1.5.2.tgz`**，SHA-256 为 `957ec521de863d5792e77a8761bfdbeb20bd7cd0432aed13d5fef5bac06f6087`。379 个常规文件包含六项冻结的双语 Skill 文本。与 1.5.1 相比，220 个编译运行时文件中，219 个字节一致，Host 入口的唯一变化为插件版本常量。生成的类型声明有四个文件重命名，映射引用后 22 处差异均为同一联合类型的字面值顺序。实际安装版 Host 使用既有 OAuth 读取主网余额、持仓及挂单，三个接口均为签名 GET、HTTP 200。[正式包签名读取](evidence/dsh-installed-signed-reads-1.5.2-2026-12-03.json)

独立评审为两个版本各运行了 15 个普通 DSH Agent 会话。在模型、工具和输入均相同的盲测六题中，旧文本首次读对完整技能 1/6，新文本为 4/6。原六题同场重测由 3/6 升到 4/6，最初独立抽样得到的 2/6 继续保留。两道通用对照和一道资金权限歧义题，两组均产生零次产品 Skill 选择和零项资金操作。资金题的新回答只问日期与时区，遗漏账户主体及授权范围。另有两臂均复述原文而没有翻译的对照失败。这里衡量的是提示词对该固定模型首次选择的影响。[双臂逐题结果](evidence/skill-routing-comparison-2026-12-03.json)

两版官方 Harness 均从 1.5.1 升到该精确归档、回退并卸载，两个故意损坏的合成升级均恢复成功。每次均核对 379 个已安装文件、六项 Skill 和 12 份合成用户状态；临时 SQLite 的 0031 版本、三条见证记录和完整性保持一致。[官方管理器双版本验收](BUILD_REPORT_DSH_LIFECYCLE_1_5_2_2026-12-03.md)

Chrome 158 在安装版 DSH Web 中实际运行了中英文查询、两份合成研究间的来源跳转、ETHUSDT 现货 15 分钟刷新及设置交互。1440 和 390 像素宽度都正常，页面异常为零，42 份交互和清理证据已核对摘要。精确解包的研究评测另经正式模型运行一次，五个场景均通过：三项分别得到九个有效角色结果，过期行情和来源错误在推理前终止。[界面实测](BUILD_REPORT_DSH_WEB_1_5_2_2026-12-03.md) · [1.5.2 实际模型评测](evidence/research-challenge-qwen-1.5.2-2026-12-03.json)

## 修复版引擎的安装验证

独立复审在旧版安装包中两次复现了同一问题。订单准备失败后再次触发对账读取失败，账本只留下后一个原因。引擎 0.2.1 和数据包 0.1.1 已构建成 wheel 并在隔离环境中安装。两次从临时 0030 数据库升级后，通过正常账户会话重放同一对原因，均能在重启后从只读风险视图查到两条。每条记录保留独立标识、时间及前态。用第一个事件标识重试后，记录仍为两条，当前状态仍指向第二次失败。两次执行各产生零个订单命令、资金预留、执行准入和操作员应急事件。[旧包失败回执](evidence/native-protection-before-2026-12-03.json) · [新包安装复验与六个 wheel 摘要](evidence/native-protection-installed-0.2.1-2026-12-03.json)

用同一批 wheel 对八份公开行情运行封存的选择器重放，每个输出字段均匹配原结果，摘要为 `6ad863e47a1689a9a403f9cb8d96456ec121131b0e4e25c8966b84f4fe58a036`。8 月 ETH 的 RSI 候选仍因样本外零成交和落后基准被拒绝。同一安装环境另用封存的八份双倍成本输入重放，压力结果也逐字段一致。首次误用基础成本输入时，安装版按冻结摘要拒绝，退出 1。[安装复验](evidence/native-protection-installed-0.2.1-2026-12-03.json)

### 数据库和进程回归

首轮完整本地命令 `pnpm run check` 在 1.5.2 执行了 1,204 项 Python 用例，1,126 项通过、77 项跳过、1 项失败。失败的回滚夹具用 0029 数据库启动要求 0031 的新引擎。修正后的用例保留旧账本和原策略计划，迁移后在同一个账本启动新版进程，独立复验用时 3.18 秒并通过。同时，首次 PostgreSQL 全选运行有 87 项通过、2 项跳过、1 项在冷启动等候中失败。该测试改用项目已有的冷启动等待时间，交易审批的 10 秒有效期和热进程的时限保持原值。[回归失败、修正与实际命令](BUILD_REPORT_NATIVE_FIXTURE_TIMING_2026-12-03.md)

相同的 47 个 CI 选择项已在新的 PostgreSQL 17 实例上完整重跑，**88 项通过、2 项跳过**，耗时 303.89 秒。两个跳过均为 SQLite 参数化场景，专测物理 PostgreSQL 连接的断开。独立审查还确认五个夹具原有的 173 个断言均保留，新增三项核对旧计划字节、代次以及迁移后零条伪造保护记录。

修正后的根目录 `pnpm run check` 退出 0。Python 共 **1,127 项通过、77 项跳过**，用时 884.53 秒。构建、严格类型、格式、SDK/OpenAPI、依赖与秘密扫描均通过。六个安装 wheel 的 334 个包文件逐一匹配源码，插件归档和六个 wheel 的七项 SHA-256 核验均通过。上述测试使用隔离数据库，现用桌面及其账户数据库保持原状。

## 原需求第 25 节与交付状态

独立审查按原需求逐组复核了 38 项。下表说明每组证据可以支持的结论。逐项的复验入口、首轮发现、修正结果和项目最终完成时需要重新取得的证据写入终验台账。[38 项循环评审台账](FINAL_REVIEW_LOOP_2026-12-03.md) · [历次实现及验收记录](../reviews/FINAL_ACCEPTANCE_AUDIT.md)

| 原需求分组 | 项数 | 已取得的证据与现场边界 |
| --- | ---: | --- |
| 工程 | 8 | Nx 与 pnpm 的项目依赖、TS 和 Python 的构建与检查、官方插件安装与状态保留均有可重跑入口 |
| Bybit | 7 | 动态品种、行情、账户、持仓、订单管理和故障恢复均有实测或受控场景。真实 Demo 私有接口待验 |
| 量化 | 8 | 策略库、回测、市场状态、动态选择、组合、风控与研发验证均有记录。已测历史窗口未跑赢现金及固定做多 |
| AI | 7 | 正常研究流程中的九个角色、候选提案和权限边界有运行回执。通用 Agent 自然选路的首轮结果为 2/6，同场盲测由 1/6 提高到 4/6 |
| 交易 | 8 | 历史与内部模拟、环境隔离、审批回滚、风险审计和原生订单关联经过验证。真实成交、仅减仓平仓和成交后恢复待验 |

Testnet 的真实开单尝试收到 Bybit `10024`。本次主网验收完成账户读取、私有流和预演，真实订单请求为零。既有 OAuth 具备划转权限，第 14 节规定的主网准入会继续拒绝这类交易凭证。前向试验的收盘时间和交易所验收分别记录。用户已授权将脱敏代码推送到现有草稿 PR，远端 CI 以对应提交的实际 Actions 记录为准。正式发布继续受原验收条件约束。[草稿 PR 的检查](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1/checks)
