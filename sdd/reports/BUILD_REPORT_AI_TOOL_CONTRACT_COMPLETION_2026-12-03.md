# AI / 研究团队工具合同补齐 Build 补证

日期：2026-12-03。对应 `sdd/features/DESIGN_AI_TOOL_CONTRACT_COMPLETION.md`；在协调者指定的隔离 checkout 实施。范围为 4 项 AI 工具、6 项团队工具及 sentiment 非对象根返回；没有改共享 Host、SDK、CI、模型提示、版本或 Git，没有使用模型、真实账户或交易。

## 实施结果

| 工具 | 正常输出与拒绝域 |
| --- | --- |
| `quant_brief` | 两步候选发现/细读；完整公开多周期行情/信号/策略研究证据、内部 paper 候选/账户风险；明确 discovery/fixture/risk 不可用 |
| `quant_decide` / `quant_decide_background` | 本地 open/flat/rejected、重复回执；内部 paper filled/rejected/abstained/unknown/protected/accepted 未决与原请求恢复。保留正常 `cycleId` 具体拒绝文案 |
| `quant_review` | 完整账本、评分/校准/曲线、近期/最差结果、可空 passive baseline/comparison |
| `quant_start_research_team` / `quant_get_research_team` | running/existing、unsealed、completed、failed、未持久化失败和有限领域错误；完整模型/请求/事实/报告/提案/封存/challenge/后续观测/角色活动 |
| 四项研究提交表单 | accepted 或原具体 ticket/协议/角色/报告拒绝；复用已有表单结构与领域验证 |
| `quant_analyze_sentiment` | 成功形状不拆除，在原失败枚举增加 Host 非对象根的 `invalid_arguments` |

registrar 使用领域模块提供完整合同；输入先用共享 `validToolArguments` 验证，不转换、不移除、不补默认。额外字段和错类型不能先做 discovery、网络、调度提交或账本写入。普通 AI 的业务语义验证与 paper 的方向/暴露一致性验证也在预留前执行；正常选标、审批和调度仍由原机制决定。

应用在返回前验证完整领域结构及现有 proposal/report/frozen/challenge/follow-up 绑定。AI 使用 Host 原有 JSON 展示投影，保留本来省略的 optional undefined 与本来显示为 null 的短窗不可用数值。研究 facts 在该投影前额外验证有限、无环、无访问器的有界 JSON，防止历史扩展在转换中被损失。

历史合法缺少角色活动/独立 challenge 的封存报告仍可读取，过期提案按它原数据时点校验，不用今天的时钟抹除历史。固定五类 facts 的当前已知字段严格校验；旧扩展保持字段和值及存储 hash，只作为不可信历史数据，不追认当前 producer 来源。已有读出的完整正常封存/challenge/后续观测仍走原 hash 与因果校验。

## 官方 DSH 表达边界

广告 schema 只使用官方结构关键字（外加说明文字）：type、oneOf、properties、required、boolean additionalProperties、items、enum、const。完整 job、报告和有限业务对象关闭额外字段。

官方 DSH 不能表达 typed dictionary、属性名约束、元组顺序和数值/长度等范围。动态 symbol/interval 字典保留真实 JSON 字典，应用逐键逐值校验；特征 `[string, number]` 的顺序由应用完整 schema 检验。facts 仅五个命名空间的历史扩展开放，经过普通 JSON、深度 64、键长 1024 和字节 192000 上限检查。广告文字注明这些限制；没有把整份 job/report 改成开放 JSON。

从真实 `quant_get_research_team` 读取入口验证了正确存储 envelope 内的已知 price 错类型、动态 frame 值错类型和倒序特征元组，均返回 `research_record_unavailable`；正确 envelope 不能代替领域校验。合法旧形状的扩展事实记录返回全部原字段与原存储 SHA256。该旧记录由本地正常完成记录构造为历史合法形状，不复制私有模型原件，不声称来源证明。

## 实际验证

下列命令从 checkout 根运行；均未读取用户账户或凭证。研究/公开数据请求全部由合成 fetch 拦截；内部 paper 使用临时私有 Unix capability broker 和真实 loopback HTTP/SDK，无交易所网络。

| 命令 | 退出码与实际结果 |
| --- | --- |
| `node apps/dsh-plugin/test/research-team.ts` | **0**。原正常九角色、封存/重启、模型切换、缺失本地证据弃权、scheduled 后续结果、缺失回执、过期源/截止/卸载/遥测全部通过；入口直接 import 新回归，已属于现有 mandatory 测试 |
| 上述入口新增 `ai-research-tool-contracts.ts` | 合法旧 facts/hash 无损、缺失 job/坏 ID/unsealed、已知字段/动态字典/元组错误、非对象 sentiment 根、额外/错类型零 I/O；合成公开行情的 discovery/detail、risk rejected、open、flat/close、review 均实际通过 |
| 上述入口新增 `ai-paper-tool-contracts.ts` | 正常 `apply`、实际 scheduler、私有 broker 与 paper SDK；fixture discovery/detail/risk unavailable；filled→open/flat，risk_rejected/abstained→rejected，accepted/unknown/protected→uncertain，身份失配→原请求 query recovery；重复无第二次提交，畸形输入不读 fixture/提交 |
| `node --input-type=module -e "import('./apps/dsh-plugin/test/ai-paper-tool-contracts.ts').then(m => m.checkPaperToolContracts(fetch))"` | **0**。同一 paper 正常入口独立执行 |
| `node apps/dsh-plugin/test/ai.ts` | **0**，17 项既有 AI 账本/风控/评分/状态回归 |
| `node apps/dsh-plugin/test/ai-paper-cycle.ts` | **0**，fixture 选择、证据绑定、digest 与 fail-closed |
| `node apps/dsh-plugin/test/research-thesis-challenge.ts` | **0**，独立 challenge、冻结证据、观测/重启/旧记录/缺失回执 |
| `node apps/dsh-plugin/test/research-role-activity.ts` | **0**，真实调用计数、重启、旧记录/崩溃 unknown 与隐私边界 |
| `node apps/dsh-plugin/test/sentiment-evidence.ts` | **0**，来源/类型/体积/身份/时间边界 |
| `node node_modules/typescript/bin/tsc --noEmit -p apps/dsh-plugin/tsconfig.json` | **0** |
| `node node_modules/typescript/bin/tsc --noEmit -p apps/dsh-plugin/tsconfig.tests.json` | **0** |
| `node node_modules/oxfmt/bin/oxfmt --check <本项18个源码/测试文件>` | **0**；精确文件清单见下 |
| `node node_modules/oxlint/bin/oxlint <同18个文件>` | **0**；保留 4 个既有警告：research-team 的 request shadow/异步 active 循环、sentiment 内 describe 作用域、旧 fixture reverse。新领域模块/测试无新增 lint 警告 |
| Python 逐个统计下列18个手写 TS 文件行数并 `assert count <= 500` | **0**；最大 498（原研究 fixture），AI registrar 421、团队 registrar 339，最大新模块 274 |

协调者执行正常联合 build 并报告退出 0，本实施者基于该 dist 验证；最终归档和官方 DSH 独立输出检查由协调者统一负责，本文不将它们标成已完成。

格式和 lint 的精确可重复命令（zsh，两项最终均退出 0）：

```sh
node node_modules/oxfmt/bin/oxfmt --check apps/dsh-plugin/src/{host-tools-ai.ts,host-tools-research-team.ts,lib/{ai-research-schema,ai-market-output,ai-journal-output,ai-tool-output,ai-tool-input,research-follow-up-output,research-report-output,research-evidence-output,research-tool-output,research-output-check,sentiment-evidence}.ts} apps/dsh-plugin/test/{ai-research-tool-contracts,ai-paper-tool-contracts,ai-paper-tool-fixture,research-team,research-team-fixture}.ts
node node_modules/oxlint/bin/oxlint apps/dsh-plugin/src/{host-tools-ai.ts,host-tools-research-team.ts,lib/{ai-research-schema,ai-market-output,ai-journal-output,ai-tool-output,ai-tool-input,research-follow-up-output,research-report-output,research-evidence-output,research-tool-output,research-output-check,sentiment-evidence}.ts} apps/dsh-plugin/test/{ai-research-tool-contracts,ai-paper-tool-contracts,ai-paper-tool-fixture,research-team,research-team-fixture}.ts
```

## 保留的初始失败及修正

- 最早 source tsc 的两个 unknown→schema 对象类型错误：增加对象检查后 source tsc 退出 0；首次域 lint 的一个未用 import：删除后退出 0。
- 新测试最初引用非独立 dist registrar 路径失败；改为通过正常 `apply` / scheduler / SDK 入口，不增加测试专用产品出口。
- paper 合成服务初版未配置自身 fixture ID，触发真实身份校验；修测试配置。测试 fetch 拦截曾用 `new Request(existingRequest)` 消耗 POST body；改为只读取 URL，再交给真实 fetch，纸面入口独立及整轮均通过。
- 并行负载期间一次旧 market broker EPIPE；保留初始退出 1，最终正常整轮退出 0。普通 AI 使用公开行情 endpoint，测试最初仅拦截 research 的 Testnet origin；明确对两个公开 origin 返回相同合成资料，未发真实请求。
- 新本地 AI 检查最初在原跨环境只读恢复检查前写入 Testnet 账本，触发既有 `StateEnvironmentConflict`；移动新增检查至原 Demo 历史读取断言之后，保留所有隔离和原断言，最终退出 0。
- 曾运行旧 `test/integration.ts`，其 `quant_brief({})` 仍预期立即返回两标详细 brief 而得到 null，退出 1。该独立测试的现行两步发现及版本/离线漂移由协调者另行修正；本项没有修改它，不能以此宣称整个工作区已通过。

## 文件清单与剩余交接

产品：`apps/dsh-plugin/src/host-tools-ai.ts`、`host-tools-research-team.ts`；`src/lib/ai-tool-input.ts`、`ai-research-schema.ts`、`ai-market-output.ts`、`ai-journal-output.ts`、`ai-tool-output.ts`、`research-evidence-output.ts`、`research-report-output.ts`、`research-follow-up-output.ts`、`research-output-check.ts`、`research-tool-output.ts`、`sentiment-evidence.ts`。

测试：`apps/dsh-plugin/test/research-team.ts`、`research-team-fixture.ts`、`ai-research-tool-contracts.ts`、`ai-paper-tool-contracts.ts`、`ai-paper-tool-fixture.ts`。SDD：本报告与 `sdd/features/DESIGN_AI_TOOL_CONTRACT_COMPLETION.md`。

剩余：协调者最终源码构建/封包、独立官方 DSH 检验及全仓 Verify Gate。上述字典/元组/数值约束限制须随最终说明保留；广告 schema 通过不能替代应用返回检查。本项没有运行发布、安装、提交或推送。

## B 独立 P2 与 C 修复准备：研究标的绑定

独立报告 `PUBLIC_FINDING_RESEARCH_INSTRUMENT_BINDING.json` 的 REQ17-RESEARCH-BINDING-01 在 B 的两个官方 validator 实证：正确存储校验和内，request.symbol 或 category 与 snapshot/proposal 矛盾的合成旧记录仍作为 completed 返回。证据限定为本地历史格式语义矛盾，不证明当前 producer 生成过坏记录、不证明存储 hash 认证来源，也不涉及执行授权。

查 producer 后确认：正常工具不做 trim/大小写别名转换，而是严格大写 USDT/linear/spot；scheduled 请求固定 linear 并取 review.symbol。`execute` 已通过 `assertResearchSnapshot` 绑定 job.request，但新增工具读取检查漏掉该关系；非活动面板直接读取 `team.status`，只修工具包络不能阻止 UI 展示错误完成状态。

C 源码最小修复：`research-output-check.ts` 的 snapshot 检查先复用合法 request schema，再将 request.symbol/category 与顶层 snapshot、冻结 evidence.snapshot 作精确等值比较。同一纯 `checkedResearchJobRead` 复用于 `research-team.ts` 的 terminal、started/provisional 与 active panel provisional 返回。保留现有 proposal、report、frozen、challenge、follow-up 域校验；原 catch 返回 `research_record_unavailable`，HTTP 面板原有映射返回 503/unavailable。只有查询读取，没有 append、迁移、摘要修复、字段归一化或旧账重写；模块依赖不回指 research-team。

受影响的是有实际 snapshot/冻结证据却与自身 request 矛盾的记录，或原本无效的 proposal/report 仍被面板展示的记录。同标的合法历史（linear/spot、旧扩展、无角色活动/挑战、未封存与正常 failed/null snapshot）继续适用原形状；running/未持久化失败没有 snapshot 时不新增 request 要求。不同 sentiment 主题、repository、策略 supported_markets 与合法 cohort 引用不被递归强制等于 job 标的。

新增 `test/research-instrument-binding.ts` 由现 mandatory `research-team.ts` → `ai-research-tool-contracts.ts` 调用：两项 request-only 符号/类别反例；同标的旧 linear、spot/flat；合法失败空 snapshot；proposal 标的错配与缺 analyst；合法/错配 unsealed 冻结证据。每项检查真实工具读取及 HTTP 面板；读取前后逐字节比较 terminal/started/provisional 文件，合法记录保留原 hash、扩展和字段。

本增量当前实际命令：

| 命令 | 结果 |
| --- | --- |
| `node apps/dsh-plugin/test/research-team.ts`，保留的 **B dist** | **1（预期 red）**。正常九角色完成后，新反例 ETH request/BTC snapshot 仍返回 completed，精确抓住原 P2；未把它记成 C 验证结果 |
| `node node_modules/typescript/bin/tsc --noEmit -p apps/dsh-plugin/tsconfig.json` | **0**，C 源码 |
| `node node_modules/typescript/bin/tsc --noEmit -p apps/dsh-plugin/tsconfig.tests.json` | **0**，C 测试 |
| `node node_modules/oxfmt/bin/oxfmt --check apps/dsh-plugin/src/lib/{research-output-check,research-team}.ts apps/dsh-plugin/test/{research-instrument-binding,ai-research-tool-contracts}.ts` | **0** |
| `node node_modules/oxlint/bin/oxlint apps/dsh-plugin/src/lib/{research-output-check,research-team}.ts apps/dsh-plugin/test/{research-instrument-binding,ai-research-tool-contracts}.ts` | **0**，这4项无警告 |
| `wc -l` 同4文件 | 97 / 495 / 115 / 214，均 ≤500 |

协调者的 B Nx/PostgreSQL 正读取共享 dist，本作者按指令没有重建它。**尚待**：获准后正常构建 C 并运行新旧领域回归；C 最终包/官方 DSH 集成由协调者负责。此前报告内 B 的通过不能替代本增量 C 的运行结果。无 Git 写入、签名、模型、账户或交易。

## C 预冻结构建后的作者独立领域重放

协调者已完成 B 全门（Python 1187 passed / 83 skipped）及独立 PostgreSQL（93 passed / 2 skipped），并实跑 C 预冻结正常 Nx build 与 `node apps/dsh-plugin/test/research-team.ts`，均退出 0；本作者读取 `candidate-c/preliminary-p2-build.log` 与 `preliminary-p2-runtime.log` 核对到绑定、正常九角色、持久化/重启、scheduled、失败与遥测全部通过。这里的 B 总门数为协调者交接，本作者没有重复执行；此前 B red 仍保留为修复前反例证据。

本作者没有重建 dist，只对同一现有 C 预冻结构建执行以下实际命令，原始日志在隔离工作目录 `candidate-c/author-domain-replay/`：

| 命令 | 本作者实测 |
| --- | --- |
| `node apps/dsh-plugin/test/ai.ts` | **0**，17 项 |
| `node apps/dsh-plugin/test/ai-paper-cycle.ts` | **0** |
| `node apps/dsh-plugin/test/research-role-activity.ts` | **0**，合法旧角色状态/unknown 保留 |
| `node apps/dsh-plugin/test/sentiment-evidence.ts` | **0** |
| `node apps/dsh-plugin/test/research-team.ts` | **0**，包含正常工具与 HTTP 面板、两项 request-only 反例及 proposal/report/provisional 错配、合法旧 linear/spot、failed/unsealed、原文件字节/hash 保持；并包含完整 scheduled/后续观测和 paper 实际协议回归 |
| `node --input-type=module -e "import('./apps/dsh-plugin/test/ai-paper-tool-contracts.ts').then(m => m.checkPaperToolContracts(fetch))"` | **0**，内部 paper 正常 Host/调度器/私有 broker/SDK 独立重放 |
| `node apps/dsh-plugin/test/research-thesis-challenge.ts` | **1（保留首次失败）**，第316行的手工 unpaired 记录未带 job.request，新共享读取正确拒绝后原 completed 断言失败。夹具原意是历史 priceObservedAt 缺失使观测 unavailable；当前及原正常 producer 的持久 terminal 都保存 request，原工具 get 合同亦要求它。已向协调者报告 test-only 补齐正常历史基底/自身 request 的最小修复建议；截至此处尚未修改夹具或降低产品绑定 |

对 dist 的所有 490 个常规文件，逐文件 SHA256 后按相对文件名排序 JSON 再 SHA256：重放前后均为 `ede03a80a7a7034ff1bf373c1010defb5d0e0b19efb16187fd9c3746541b1f05`，完整清单见本次私有证据的 `dist-before.json` / `dist-after.json`，前后完全相同。此摘要仅标识作者本次使用的 build tree，不是最终 C 归档 hash。

本段证明 C 预冻结的正常研究/面板绑定修复及上述已通过重放；不宣称最后 C 归档、官方安装或全部 C Gate 已通过。缺 request 的旧测试夹具处置与最后 C 集成仍由协调者统筹；没有产品源码修改、Git、模型、凭证/账户或交易操作。

### 上述旧夹具漂移修正与最终作者重放结果

协调者追查到最早可查交付 commit `5253775` 的真实 terminal 已包含 request；因此没有放宽产品读取去接受“带冻结快照但没有请求标的”的合成记录。经授权，仅调整 `test/research-thesis-challenge.ts`：从本测试原先正常运行写出的完整 terminal 构造旧记录，保留 request、模型、时点、报告及角色等元数据；只删除历史缺少的 `priceObservedAt`，重新计算受影响的 frozen/challenge/存储 digest。原 completed 与观测 unavailable 业务断言保留，并增加合法原字节、request 与返回 hash 不变的断言。

同时，从该完整旧形状另造真正删除 request、但仍含 snapshot/frozen 的记录，明确断言 `team.status` 与 `team.panelStatus` 都返回 `research_record_unavailable`，查询不改原文件。这个反例与“历史报价未配对所以不能推出后续观测”分开，未用扩大接受范围来消除失败。原更简化且没有快照的历史 unknown 用例继续保留。

修正后照原命令 `node apps/dsh-plugin/test/research-thesis-challenge.ts` 实跑 **退出 0**；日志为同一私有目录的 `research-thesis-challenge.fixture-corrected.log`。首次失败的 `research-thesis-challenge.log` 未覆盖。该测试共 359 行；最终 `node node_modules/typescript/bin/tsc --noEmit -p apps/dsh-plugin/tsconfig.tests.json`、该文件 `oxfmt --check` 与 `oxlint` 均 **退出 0**。首次补充类型检查提示合成对象推导缺少 request 键，添加显式 `Record<string, unknown>` 边界类型后最终检查通过；未使用 any。

本轮七项额外领域命令最终均通过（thesis 项保留初始 1 → fixture 修正后 0）。正常完整 research-team 的工具/HTTP 面板细节在同一 C 预冻结构建实跑确认：正常完成与重启、legacy linear/spot、failed/unsealed 可读；矛盾请求、提案、报告与冻结证据拒绝，HTTP 503，原记录字节/hash 不变。其余已通过命令没有因仅测试数据修正而重复扩大执行。

夹具修正后再核对 dist 的 490 文件清单，仍与重放前完全一致（同上 `ede03a80a7a7034ff1bf373c1010defb5d0e0b19efb16187fd9c3746541b1f05`，清单 `dist-after-fixture-correction.json`）。本次只改这个测试与本报告/设计补证；没有产品源码或构建改动。C 预冻结通过不代表最后 C 归档/官方安装验收已完成，仍由协调者执行。

## 推送前跨平台测试临时目录修正

协调者在推送前指出：本项新增 mandatory `test/ai-paper-tool-contracts.ts` 将创建根固定为 `/private/tmp`，macOS 可运行，但 Linux 通常没有该目录，会在真实业务回归前失败。这是测试跨平台 drift，正式 D 归档不含此测试，不改变产品行为或包。

在同一 R 源码中仅将该测试改为既有 `paper-host-fixture.ts` 的短 Unix socket 目录约定：macOS 使用 `/private/tmp`，其他受支持的 Unix CI 使用 `/tmp`；保留 `bq-ai-contract-` 随机前缀与 socket 文件名 `s`，显式目录 chmod 0700，原 socket chmod 0600 与正常清理不变。没有碰产品、包、凭证或其它配置，也没有重建 dist。

实际命令与结果：

| 命令/检查 | 结果 |
| --- | --- |
| `node --input-type=module -e "import('./apps/dsh-plugin/test/ai-paper-tool-contracts.ts').then(m => m.checkPaperToolContracts(fetch))"` | **0**，macOS 原正常 Host/调度器/private broker/SDK fixture 全流程 |
| 以同一 `checkPaperToolContracts` 包装真实 fetch、在每次真实 loopback SDK 请求时用 `statSync` 读取当次新建目录与 socket | **0**，darwin，共 23 次请求观测：目录0700、socket0600、owner均为当前执行者；socket 36字节 ≤ macOS 103字节上限；结束后目录不存在，正常清理 |
| `node node_modules/typescript/bin/tsc --noEmit -p apps/dsh-plugin/tsconfig.tests.json` | **0** |
| `node node_modules/oxfmt/bin/oxfmt --check apps/dsh-plugin/test/ai-paper-tool-contracts.ts` | **0** |
| `node node_modules/oxlint/bin/oxlint apps/dsh-plugin/test/ai-paper-tool-contracts.ts` | **0** |
| `wc -l apps/dsh-plugin/test/ai-paper-tool-contracts.ts` | 285，≤500 |
| 扫描本项新增 mandatory 模块 `ai-research-tool-contracts.ts`、`ai-paper-tool-contracts.ts`、`ai-paper-tool-fixture.ts`、`research-instrument-binding.ts`，及关联原 fixture 中 `/private/tmp`、`/var/folders`、`/Users/` 和临时目录创建 | 没有其它同类固定 macOS 创建路径；关联原文件使用 tmpdir 或平台短路径约定 |
| `rg -n "mkdtempSync\(['\"]/private/tmp|mkdirSync\(['\"]/private/tmp|mkdtemp\(['\"]/private/tmp" apps/dsh-plugin/test` | 全 test 树唯一剩余 literal 创建是原 `fixtures/hosted-keychain.ts:77`；它在创建前明确要求 darwin、GitHub Actions 与 github-hosted。该专用 macOS 夹具不属于本次错误，不执行/不修改它 |

本作者只在 macOS 实跑，不伪装 process.platform 来声称 Linux 已通过；协调者将使用真实 Linux Node 执行正常 case 后再签入源码。本补证不改变或冒称重做正式 D 归档验收。
