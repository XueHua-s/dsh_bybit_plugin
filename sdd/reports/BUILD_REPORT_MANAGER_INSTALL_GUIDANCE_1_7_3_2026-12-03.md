# 1.7.3 Manager 安装说明：drift、设计与 Build

日期 2026-12-03。隔离工作树基线 `b562a192ccd658378cb46d0db3318fdd7a4bf360`。实施与独立审查分开；完整工程门与远端验收由协调者另行执行。没有提交、推送、安装到桌面或访问真实账户。

## Brainstorm / 已确认 drift

Manager 两份 locale 宣称整个产品不能交单，check-bundle 还把该说法列为必须。源码的 bybit_trade 确实仅预演，但独立配置并获得有效授权的 native Testnet/Mainnet owner 已有受限执行路径。OAuth 本身不授权这些执行。英文 DETAIL 还指导手改受管理 Profile，称 Demo 共用 root 状态、后台永远只是模拟、整个面板只读，并混淆普通行情与 Testnet 品种/研究行情。这些用户可见描述与实现不一致。

## Define / 本次边界与验收

候选 Bundle 1.7.3，Python engine 仍 0.4.1。修正 Manager 文案、详情及直接相关的默认路径/行情/调度说明；中文详情复用随包 README.zh-CN.md，保留英文详情有用信息。不改运行时、交易、权限、模型、账户、数据库或历史科研结论。README 的当前版本更新，历史 1.7.2 5/12、17 项保全及经济结果保持原版本归属。

验收：当前源目录与真实新归档均通过 bundle:check；语义错误/详情缺失的合成包被拒；实际旧归档可作为回退被接受且不被追施 1.7.3 文案；目标类型、格式、静态检查及打包命令真实执行；生成 TS SBOM。Python 环境、Python SBOM 与全门由协调者统一负责。最终归档须置于长期私有 state 目录，记录精确 SHA 与改动列表。

## Design / 文件与职责

- `apps/dsh-plugin/locale/{en,zh}.json`、`docs/DETAIL.md`、随包/根双语 README：说明默认 Testnet、默认关闭的后台与 Mainnet、bybit_trade 预演、独立 native 授权、OAuth 与成交证据边界；官方 Manager 管理 Profile。中文 README 作为实际中文详情，不复制长文。
- `scripts/bundle-presentation.ts`：集中校验两语言详情目标与版本化的文案合同；>=1.7.3 才要求本次说明，历史版仅检查自身元数据/安全相对路径及实际详情文件。原生执行信息只在这一个发布校验模块维护，避免 source/archive 双份知识。
- `scripts/{check-bundle,bundle-archive}.ts`：源目录及归档共用该校验；保留原 manifest、正规成员、Host/Client、独立导入和 Host 禁止直写扫描。
- `test/bundle-presentation.ts`、插件 package.json：合成真实 tar 包的正反例及正常 unit 注册；插件版本 1.7.3。无运行依赖改动。
- `sbom.cdx.json` 与本记录/有限证据：真实依赖图与执行收据。

源码依据：`host-tools-trade.ts` 的 dryRun=false 提前拒绝；`host-runtime.ts` 的 nativeTestnet 条件；`host-config.ts`、`environment-storage.ts` 与 `state.ts` 的默认根和逐环境兼容；`host-instrument-panel.ts` 的 Testnet/Live 数据来源；原生 owner runbook 的独立授权与结果查询。初始说明修正无需运行时变更，后续明确授权的显示窄修见下。

### 后续独审 drift / 明确授权的 UI 窄修

协调者随后提供已确认的同簇 UI 问题并明确授权：`client-readiness.ts` 对 running 无条件显示「仅模拟」，尽管实际 mode 可为 native_testnet_requests。新增范围仅该组件与中英文词条、原正常 `test/render.ts` 的双语组件回归。先以实际 Host 产生的完整 mode/automation/authority/environment 组合运行旧组件，保留失败；再依一致字段区分 Testnet 策略请求、普通模拟和信息不完整的未知状态，不宣称请求已派发或成交。默认关闭、Mainnet 授权文案、数据/轮询/策略/授权逻辑不变。此项影响 browser client 构建字节，须重新封包。

## Build / 当前状态

已读 AGENTS、Build/软件设计哲学与 Release 本地检查流程；按明确授权直接实现，不执行发布/提交步骤。隔离工作树创建 exit 0，`pnpm install --frozen-lockfile` exit 0。版本化校验仅匹配默认关闭、通用预演与原生需授权的关键边界，允许普通措辞变化，不再钉死完整句子或详情词表；真实 tar 正反例覆盖该合同。中文详情复用随包中文 README，英语信息保留在 DETAIL。根 README 的同一四周收益合并为一处，保留 −0.895% / 0% / +1.722%、复算命令、原两组链接和历史版本归属。

| 命令 / 条件（仓库根执行，另注者除外） | Exit | 结果 |
|---|---:|---|
| `pnpm exec nx run @bybit-quant/dsh-plugin:build --skip-nx-cache` | 0 | 原 UI 与最终 UI 各真实构建一次，无 Nx 缓存 |
| `node apps/dsh-plugin/test/render.ts`，原 UI / 新 native 输入断言 | 1 | 确认原组件把 native 运行标成仅模拟 |
| 同一 `render.ts`，最终 Client | 0 | 正常主 slot 与真实双语字典；sim/native、缺失/矛盾字段、默认及 Mainnet 授权均覆盖 |
| `node apps/dsh-plugin/test/bundle-presentation.ts` | 0 | 当前文案可改写、历史语义、绝对/穿越/缺失路径及过时说明的真实 tar 正反例 |
| `pnpm --dir apps/dsh-plugin run test:unit` | 0 | 完整插件单元测试 |
| `pnpm --dir apps/dsh-plugin run typecheck`、`typecheck:tests` | 各 0 | 产品与测试严格类型 |
| `pnpm --dir apps/dsh-plugin run bundle:check` | 0 | 正常 pack、隔离导入、随包命令和 161 个 JS 的 Host 直写标记扫描 |
| `node apps/dsh-plugin/scripts/check-bundle.ts --archive <历史归档>` | 各 0 | 实际精确 1.4.13 与 1.7.2C，旧详情/旧描述未被强加新语义 |
| `pnpm exec oxlint apps/dsh-plugin`、`pnpm run format:check` | 各 0 | 静态与全 TS 格式 |
| `pnpm run sbom` | 0 | TS SBOM 包含插件 1.7.3；Python 包未修改，Python SBOM 由协调者统一生成 |
| `pnpm audit --audit-level high`、`pnpm run security:secrets` | 各 0 | 依赖与历史/工作树凭据扫描 |
| `pnpm pack --pack-destination <长期交付目录>`，插件 cwd | 0 | 归档完成 |
| `node apps/dsh-plugin/scripts/check-bundle.ts --archive <新归档>` | 0 | 最终实物元数据、详情、布局检查 |
| `git diff --check` | 0 | 补丁格式有效 |

保留实施中两项测试夹具错误：缺 automation 时原父组件本来显示未观测；Mainnet 卡共用 CSS 类使首次选择器选错。分别改为验证无错误声明、按 readiness 的实际 aria-label 选卡，未改变产品行为来迁就测试。测试类型门也曾因闭包 unknown 收窄和已知 fixture 的 nullable 声明 exit 2；修正显式类型后通过。原 red 与这些失败均在私有交付日志保留，未以绿色覆盖失败事实。

最终新词条为「AI 周期运行中（Testnet 策略请求）」/ `AI cycle running (Testnet strategy requests)`；信息不完整或矛盾为「AI 决策中（执行模式未知）」/ `AI decision cycle (execution mode unknown)`。这是运行模型显示，不声明已交单、成交或获当前授权。只修改两个 Client 文件，不改 Host、轮询、执行、账户、策略、权限或 Python。

## 归档 / Handoff

候选 `bybit-quant-dsh-plugin-1.7.3.tgz`：SHA-256 `242ac769d881daa575e32b4e24c4565f86dc8bb348343410fa8153e6c239bf4c`；1,046,736 bytes，420 个正规文件。419 项与隔离源码/构建文件逐字一致（LICENSE 来自仓库根）；package.json 仅有 pnpm 正常展开 workspace devDependency 版本，已按实际工作区版本逐字段核对。目录详情 en→`docs/DETAIL.md`、zh→`README.zh-CN.md`。

有限机读收据：[manager-install-guidance-1.7.3-2026-12-03.json](evidence/manager-install-guidance-1.7.3-2026-12-03.json)。实际日志、完整 payload 摘要及隔离路径仅在长期私有交付目录 evidence 留存。源码/归档已冻结；六份相同 wheel 的复制、Python SBOM、全仓 `pnpm run check`、同 head CI 与独立实装 GUI/生命周期复核由协调者另行执行。未把这些待项记为通过；未重跑或重写旧版模型、17 项保全与经济验收。

## 同轮 CI drift / 公网 smoke 证据

独审另确认：non-blocking 公共 Testnet job 的 smoke 捕获全部异常并 exit 0，离线/断言失败与真正公网通过无法区分。范围仅不进 tgz 的 `test/smoke.ts` 与 `.github/workflows/ci.yml`，不重打已封包。设计：本地默认仍允许请求不可达时显式 skip；官方步骤设置 `BYBIT_QUANT_REQUIRE_PUBLIC_TESTNET=1`，请求失败非零，关闭该任务 Nx 缓存以实际观察网络，job 的 continue-on-error 保留。数据断言移到请求捕获之外，任何模式都不能把错误数据当成网络成功。实际离线/严格/数据失败与公网可达结果待下文记录。

同一 Node 22.20.0 / 原编译 BybitClient 正常 smoke 入口实测（`$FIXTURES` 只指隔离的无凭证 preload，未替代真实公网通过）：

| 命令 / 模式 | Exit | 实际结果 |
|---|---:|---|
| 原 smoke，`BYBIT_QUANT_REQUIRE_PUBLIC_TESTNET=1 node --import $FIXTURES/offline.mjs apps/dsh-plugin/test/smoke.ts` | 0 | 先验反例：8 个纯模块检查后把不可达吞成 skip |
| 修后同入口，不设严格变量、offline preload | 0 | `public_testnet status=skipped category=request_unavailable` |
| 修后同入口，严格变量为 1、offline preload | 1 | `public_testnet status=failed category=request_unavailable` |
| 修后同入口，invalid-data preload，本地 / 严格 | 各 1 | 真实数据断言抛 AssertionError，均没有 passed 状态 |
| `BYBIT_QUANT_REQUIRE_PUBLIC_TESTNET=1 node apps/dsh-plugin/test/smoke.ts`，无 preload | 0 | 实际公共 Testnet ticker、50 根 K 线、规则、盘口、资金费通过，`public_testnet status=passed category=validated_public_responses` |
| `pnpm --dir apps/dsh-plugin run typecheck:tests`、定点 oxlint/oxfmt、diff | 各 0 | 无产品改动或时限放宽 |

机械对比确认 CI 只替换公网 job 的最后一步，仍 non-blocking；不把缓存结果当本轮网络观测。原始公共结果与有限失败分类保留在私有 evidence；公开收据只保留状态/退出码，无账户、签名、订单或凭据。最终 tgz SHA 仍为 `242ac769d881daa575e32b4e24c4565f86dc8bb348343410fa8153e6c239bf4c`。
