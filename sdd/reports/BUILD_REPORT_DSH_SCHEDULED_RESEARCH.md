# DSH 定期研究团队验收

2026-11-29。第 23 节的冻结模型复核现可作为 DSH 研究团队的证据。操作员按标的钉住计划摘要，市场观察服务从只读模型库取最新的密封报告。API 返回预测误差、对照结果、到期时间、签名绩效覆盖及限定数量的策略比较组。其他组的数量仍在摘要中。 [验收条件](../features/DEFINE_DSH_SCHEDULED_RESEARCH.md) · [设计与提示词边界](../features/DESIGN_DSH_SCHEDULED_RESEARCH.md) · [配置说明](../../docs/runbooks/strategy-research-approval.md#bring-scheduled-evidence-into-dsh-research)

Testnet 配置开启 `aiScheduledReviewEnabled` 后，新鲜报告可触发一轮已有的八角色研究团队。计划和证据摘要决定认领身份，Host 重启后读取原认领状态。中断未封存的轮次可检查，新的报告摘要可继续启动。策略角色须引用复核，Host 将对应的完整摘要写入策略报告。组合报告只接受观望。面板展示复核窗口与证据摘要。自动研究与交易调度分别配置。

安装版市场服务挂载上轮恢复的独立研究库，读取真实公开 BTCUSDT Testnet 数据所得报告 `7a7b155cb1d42211482a5c595507380f547d614e671bcf096460463a0ab21245`。未认证请求收到 401。最初的编译 Host 探针经私有能力套接字和生成 SDK 读到该报告，运行八个带约束的模拟 Agent 角色。结果保留同一摘要，组合结论为观望。签名绩效字段另外在两种数据库的模拟签名账簿中验证。

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `pnpm exec nx run quant-engine:openapi`、`pnpm sdk:generate` | 0 / 0 | 生成市场观察 API 的只读复核契约和 TypeScript 类型。 |
| `uv run --project python --locked pytest -q` 选择 `test_research_scheduled_review_api.py` 的 SQLite 和默认用例 | 0 | 2 项通过。覆盖鉴权、方法限制、等待提交、绑定摘要、拒绝跨标的、比较组限额，以及签名聚合与原始账户载荷的边界。 |
| `node apps/dsh-plugin/test/research-team.ts` 使用编译 Host | 0 | 过期报告不启动。当前报告到达八个角色，缺少策略引用或模型自行提交摘要均被拒。Host 写入已验证的策略引用摘要，组合只可提交观望。重启保留认领，新报告可另起一轮。首次夹具的版本号缺少完整 SemVer，SDK 拒绝该输入，修正后通过。 |
| 隔离 PostgreSQL 17 执行 CI 的 44 个选择器并启用编译 Host 探针 | 0 | 53 项通过，包含只读复核投影和既有模拟签名链路。 |
| `uv sync --project python --locked --offline --all-packages --no-editable --no-dev`、`quant-engine` 与 `node --input-type=module` 的真实套接字探针 | 0 | 对已恢复的真实公开报告完成认证与调度验证。从安装版导入边界模块，关闭后核对 Uvicorn 正常清理及私有套接字移除。先前探针在无开发依赖的环境导入 `httpx`，随后修正为空 SQLite 初始化和 SIGTERM 退出码判定。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`、`pnpm --dir apps/dsh-plugin pack`、`check-bundle.ts --archive` | 0 / 0 / 0 | 最终候选在隔离 Profile 中通过官方安装、升级、失败恢复、降级、卸载及用户状态保留。SHA-256 为 `6aff2957802f6060d49c6cbf009249f494b8f3e95686286f781b94a437b2ac22`。包内 70 个 JavaScript 文件与编译产物逐字节一致。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline`、`git diff --check` 及源码限制 | 0 | CycloneDX 清单包含 234 个 npm 组件和 107 个 Python 组件。本轮检查 703 个手写 TS、TSX 和 Python 源码、测试及脚本，最长 500 行。 |
| `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow` 分别扫描工作区与解包目录 | 0 / 0 | 约 89.39 MB 的工作树和约 4.48 MB 的候选包扫描均无凭据命中。 |
| 安装版 `quant-engine-bybit-owner preflight` 沿用现有 Testnet OAuth 选择做签名只读复验 | 1 | 返回 `ip_binding_missing` 和 `permissions_unknown_or_excessive`，未看到正可用保证金。现有授权记录前后字节一致，预检结果拒绝实际委托。 |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_service.py::test_offline_schema_and_config_guard` | 0 | 全仓回归先发现精确路径清单漏列了新接口。补入路径并断言单独提供 GET 后，原有鉴权和路径守卫通过。 |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_owner_process.py::test_native_startup_timeout_exits_protected` | 0 | 后续全仓运行的该项子进程超过夹具的 8 秒等候时限。单项重跑通过，耗时 6.61 秒。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q` 选择沙箱参数回滚和启动超时保护两项 | 0 | 沙箱回滚用例在全仓门禁已收到预期拒绝，但退出超过夹具的 6 秒等候时限。两项单独重跑均通过。外层测试等待调整为 15 秒，原生启动限时、保护和拒绝断言继续执行。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 / 1 / 1 / 0 | 前三次分别遇到旧路由清单和两个进程夹具退出超时。最终通过全仓门禁，默认 Python 回归 1,036 项通过、53 项跳过，另有隔离 PostgreSQL 验收。本地依赖审计报告无已知漏洞。 |

## 本地模型与真实公开复核

在隔离 SDK Profile 中使用官方 `dsh plugin --profile sdk add <archive>` 安装候选归档。启动锁定版本的安装版 `quant-engine`，由私有套接字提供只读观察能力。DSH 的 `--patch` 指向本机环回的 Qwen3-4B Q4_K_M，llama.cpp `b12728` 使用 Metal 单槽。采用此前模型验收已核对的两个上游 SHA-256，证据沿用同一份真实 BTCUSDT 报告。 [模型与运行时来源](BUILD_REPORT_DSH_RESEARCH_MODEL_EVAL.md#model-provenance)

首轮记录两个角色，情绪角色受 DSH 浏览器时区提示影响，返回自由文本求澄清。第二轮收窄输入，明确 UTC 毫秒及非交互任务，情绪角色提交成功。策略角色引用了 `strategy`，但重复漏写哈希片段，因此共五个角色通过，组合经理未启动。第三版改由 Host 将已绑定的报告摘要写入结构化策略记录。两次失败均保留独立终态，研究源账簿的内容校验一致。

使用 `dsh --profile sdk --patch <overlay>` 启动三个隔离 Profile，探针退出码依次为 1、1、0。最终轮次在 134.7 秒内完成，核对八份模型请求各自只开放一个报告提交工具。七名分析角色成功提交，策略角色引用 `strategy`，归档记录含完整复核摘要。组合经理通过观望工具提交零敞口。源账簿前后校验一致，Host、观察服务和推理进程退出，套接字清理完成。 [机器验收记录](evidence/dsh-scheduled-research-model-2026-11-29.json)

重启同一隔离 Profile 后，临时观察进程记录两次鉴权轮询，Host 无新增模型请求。`dsh plugin --profile sdk remove @bybit-quant/dsh-plugin` 退出 0，源账簿和此前的终态校验保持一致。首个重启探针依赖默认关闭的访问日志，等候超时。重试仅为临时观察进程打开访问日志并通过。

策略报告指出缺少签名反馈和足量的策略比较组。它引用了复核状态，未在摘要中明确比较预测基线。原始报告中，模型和基线均覆盖 47 条样本，平均绝对误差分别是 59.27 和 59.67 基点。这个轮次验证了已安装候选包的证据传递、限定角色与观望决策，模型结论的验收范围为本次环回推理。

真实 Testnet 下单和签名对账需要现有 OAuth 子账户通过签名预检。候选归档保留在隔离 Profile 验收范围内。

## 2026-11-29 定期策略报告的模型与基线比较

此前 v3 的策略摘要遗漏了同窗口预测误差的对照。本次 v4 要求策略研究员通过单独的报告工具提交 MAE 关系。Host 在启动团队前核对配对样本数，以精确的十进制数值比较两者，并在提交时校验关系与证据引用。策略回执和面板显示同一份比较。旧版历史报告仍可打开。 [设计和提示契约](../features/DESIGN_DSH_SCHEDULED_RESEARCH.md#v4-预测误差比较)

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run build` | 0 | 编译 Host 和 Client 入口。初次定向回归直接导入未单独出包的 Host 内部模块，改为通过已编译插件的面板入口读取旧版形状的封存报告。 |
| `node apps/dsh-plugin/test/research-team.ts`、`node apps/dsh-plugin/test/client-research.ts`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 / 0 / 0 | 专属工具、无比较或错误关系的提交拒绝、精确小数和等值、样本不匹配、错误数值、历史报告、封存与面板、八个限定角色及观望回归。 |
| 安装版 `quant-engine-research model-schedule --database <isolated-ledger> --spec <saved-schedule> --template <training-archive>` 连续运行三次，每次用 `--status` 检查 | 0 | 在原研究库的只读备份上追加三个到期窗口，采集真实公开 Testnet 已闭合数据。最近证据 `5987b1e66cbfe89e5c7baa10833f10448ae12565e6a6a2c8aa762c785d84fd35` 覆盖 47 条配对预测。 |
| `pnpm --dir apps/dsh-plugin pack`、`node apps/dsh-plugin/scripts/check-bundle.ts --archive <candidate>`、解包 `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow` | 0 / 0 / 0 | 候选归档 SHA-256 为 `a098ed69202b55823765b536058aca760b6819fe8b6f613d69935aedb1df34a5`。元数据、Host 与 Client、Cordis patch 和解包扫描通过。 |
| `dsh plugin --profile sdk add <candidate>` 与两轮 `dsh --profile sdk --patch <overlay>` 的本地模型探针 | 0 / 1 / 1 | 两轮分别使用一个和两个本地推理槽。策略角色均通过新工具提交 `lower`，Host 封存的比较与源证据一致，摘要包含基线。高负载时两轮均达到团队时限，各保留六份分析回执及未完成状态。两轮 SDK 均正常退出。 [模型实测记录](evidence/dsh-scheduled-forecast-comparison-2026-11-29.json) |
| 第三轮安装版 `dsh --profile sdk --patch <overlay>` 的本地模型探针与三份临时 Profile 的 `dsh plugin --profile sdk remove @bybit-quant/dsh-plugin` | 0 / 0 | 等待负载回落后，单槽用时 140.3 秒，完成八次限定工具调用。策略研究员提交了正确的误差关系，组合经理返回零敞口观望。研究源账簿校验一致，三份封存记录在官方卸载后保留。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`、工作区 `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow .` | 0 / 0 | 官方管理器通过隔离安装、升级、失败恢复、降级和卸载。原有 OAuth 与用户状态保留。工作区扫描没有凭据命中。候选归档的 70 个 JavaScript 文件均与编译产物一致。 |
| `pnpm run sbom`、`UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 重新生成 CycloneDX 清单，含 234 个 npm 组件与 107 个 Python 组件。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 全仓门禁通过，默认 Python 回归 1,036 项通过、53 项跳过。npm 和 Python 依赖审计未报告已知漏洞。 |
| `git diff --check`、`git ls-remote --exit-code --heads origin refs/heads/codex/bybit-ai-quant-sdd` | 0 / 0 | 差异检查通过。手写源码及测试共 703 个，最长 500 行。远端仍为 `52537755cbe50eedcc8c226d69497767134d6292`。 |

该窗口的 MAE 为模型 54.3145542672 基点、训练均值基线 54.4555469773 基点，覆盖相同的 47 条预测。真实模型摘要解释了本窗口的误差关系，指出样本偏小、波动高及签名绩效缺失。策略摘要的后续可量化研究检查仍待验收。 [三轮实测记录](evidence/dsh-scheduled-forecast-comparison-2026-11-29.json)

## 2026-11-29 可量化的后续研究检查

v5 将可复验条件作为回执字段。Host 从当前复核构建有效选项，策略角色提交编号和理由，Host 封存条件。新窗口的预测样本避开原样本的标签范围。签名覆盖检查和同策略组净收益检查使用同一份现有观察契约。研究面板显示最早窗口截止时间、样本和通过条件，兼容 v3、v4 历史回执。 [设计与提示契约](../features/DESIGN_DSH_SCHEDULED_RESEARCH.md#v5-可量化的后续研究检查)

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run build`、`node apps/dsh-plugin/test/research-team.ts`、`node apps/dsh-plugin/test/client-research.ts`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 / 0 / 0 / 0 | 拒绝缺编号、超范围编号、伪造条件和空理由。验证窗口与样本门槛、完整与部分签名覆盖、退化及稳定策略组、历史回执和面板。拆分长测试文件时，首轮遗漏原有遥测辅助函数，已移回。首轮静态检查要求补足部分覆盖 fixture 的类型标注，后续通过。 |
| `pnpm --dir apps/dsh-plugin pack`、`node apps/dsh-plugin/scripts/check-bundle.ts --archive <candidate>`、工作区与解包 `gitleaks dir --no-banner --redact=100 --ignore-gitleaks-allow` | 0 / 0 / 0 / 0 | 候选归档 SHA-256 为 `324db3b26363ac9a49f48b5ae115a20a342d14e3573249ce0a9a225e1e18b1a0`，71 个 JavaScript 文件与编译产物一致。凭据扫描无命中。 |
| `dsh plugin --profile sdk add <candidate>`、`dsh --profile sdk --patch <overlay>`、`dsh plugin --profile sdk remove @bybit-quant/dsh-plugin` | 0 / 0 / 0 | 复用仍有效的公开 BTCUSDT Testnet 复核及同一环回 Qwen3-4B。八个会话用时 143.2 秒，所有工具均按角色限定。策略提交的编号、理由、条件及模型与基线的误差关系已核对。组合经理返回零敞口观望，源研究库和封存记录保持相同校验。 [安装版实测](evidence/dsh-research-follow-up-2026-11-29.json) |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 隔离 Profile 通过官方安装、升级、失败恢复、降级与卸载，合成 OAuth 授权及用户状态保留。 |
| `pnpm run sbom`、`UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 重新生成 CycloneDX，包含 234 个 npm 组件和 107 个 Python 组件。706 个手写源码及测试文件均在 500 行内。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 全仓门禁通过。默认 Python 回归 1,036 项通过、53 项跳过。两套依赖审计均未报已知漏洞。 |
| `git diff --check`、`git ls-remote --exit-code --heads origin refs/heads/codex/bybit-ai-quant-sdd` | 0 / 0 | 差异检查通过。远端基线仍为 `52537755cbe50eedcc8c226d69497767134d6292`，最终发布待整体验收。 |

实际模型选择继续用同一冻结版本复核 47 条新配对预测。最早合格窗口在新加坡时间 2026-12-01 18:00 结束，通过条件是模型 MAE 低于训练均值基线。待后续可用窗口验证结果。签名检查与策略组门槛通过模拟账簿投影验收，真实签名反馈仍待账户通过预检。

## 2026-11-29 后续研究结果核验

后续回执现在由已启用的定期研究轮询核验。Host 匹配计划与标的，读取同版本、同样本规模的合格预测或匹配的完整签名观察，并按原条件判断。每项结果绑定原回执摘要和后窗证据摘要。结果追加在单独的不可改写事件中，面板与查询工具可读取。 [设计](../features/DESIGN_DSH_SCHEDULED_RESEARCH.md#后续研究结果核验)

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run build`、`node apps/dsh-plugin/test/research-team.ts`、`node apps/dsh-plugin/test/client-research.ts`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 / 0 / 0 / 0 | 验证跨计划拒绝、未到时间、过期、错模型、错样本数、签名覆盖不足、错评审及开仓状态。用精确小数、重复轮询、并发、重启和损坏结果测试核验边界。面板渲染观察摘要与已核验状态。 |
| 安装版 `quant-engine-research model-schedule --database <isolated-ledger> --spec <52h-cadence-schedule> --template <training-archive>` 各运行一次前窗和后窗 | 0 / 0 | 同一冻结模型的两个 47 样本公开 BTCUSDT Testnet 窗口。窗口截止时间分别为新加坡时间 2026-11-27 11:00 与 2026-11-29 15:00。真实观察来自只读研究投影。 |
| `pnpm --dir apps/dsh-plugin pack`、`node apps/dsh-plugin/scripts/check-bundle.ts --archive <candidate>`、工作区和解包 `gitleaks dir --no-banner --redact=100 --ignore-gitleaks-allow` | 0 / 0 / 0 / 0 | 候选归档 SHA-256 为 `5b4a84dbec46bbf7cc8815395c86c4a5d66328c7fdf7901bfde4065437e76347`。包内 73 个 JavaScript 文件与编译产物一致。凭据扫描无命中。 |
| 通过 `dsh plugin --profile sdk add <candidate>` 安装，`dsh --profile sdk --patch <overlay>` 使用真实市场观察服务，最后官方卸载 | 0 / 0 / 0 | 隔离 Profile 以真实前窗构建一份 v5 格式的回放计划，Host 从已认证的观察路由读取真实后窗并自动封存结果。模型 MAE 为 49.0959681374 基点，基线为 49.1576082499 基点，结果通过。SDK 记录零次模型请求。源账簿、原回执和结果在退出及卸载后校验一致。 [实测记录](evidence/dsh-research-follow-up-outcome-2026-11-29.json) |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方隔离流程通过安装、升级、失败恢复、降级及卸载，合成 OAuth 和用户状态保留。 |
| `pnpm run sbom`、`UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 重新生成 234 个 npm 组件和 107 个 Python 组件的 CycloneDX 清单。708 个手写源码和测试文件均在 500 行内。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 全仓门禁通过。Python 1,036 项通过、53 项跳过，npm 和 Python 依赖审计均未报已知漏洞。 |
| `git diff --check`、`git ls-remote --exit-code --heads origin refs/heads/codex/bybit-ai-quant-sdd` | 0 / 0 | 差异检查通过，远端基线为 `52537755cbe50eedcc8c226d69497767134d6292`。提交和推送待整体验收。 |

上述结果属于历史回放。12 月 1 日的原定预测检查仍等待该窗口及标签成熟。签名覆盖、归属与同组净收益核验使用模拟数据，真实签名反馈和交易验收仍待账户准入。

## 2026-11-29 已核验结果进入下一轮研究

v6 将此前封存的核验投影接入策略研究。Host 最多纳入三项同计划、同标的且在本轮窗口与发布时间内的证据。证据包含观察指标、原检查条件和来源摘要。策略回执保存选中的结果、核验分类和它对后续研究检查的影响，面板可打开原任务。 [设计及提示](../features/DESIGN_DSH_SCHEDULED_RESEARCH.md#v6-将核验结果纳入后续分析)

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run build`、`node apps/dsh-plugin/test/research-team.ts`、`node apps/dsh-plugin/test/client-research.ts`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 / 0 / 0 / 0 | 首轮补充排序样本时有重名测试变量，修正后通过。回归覆盖重启后的核验读取、当轮与历史范围、跨计划和未来结果的排除、最多三项去重、引用与分类拒绝、限长分析和面板导航。 |
| 安装版首轮 `dsh --profile sdk --patch <overlay>`，在前窗回放计划上读取真实后窗 | 0 | 初版归档 `77d1cef0dea613a7bec42043a0ad132fa7b79f82994f1c535bc32d64c1219ab8` 用 114.1 秒完成八个限定会话并封存正确的结构化引用。策略摘要只重复预测比较，因此把核验的研究影响调整为独立必填字段。 |
| 新候选的 `dsh --profile sdk --patch <overlay>` 本地模型首轮探针 | 1 | 真实策略角色提交了正确引用，并把核验结果作为继续验证模型的依据。本机负载升高后达到 180 秒团队时限，已保存部分回执与超时终态，SDK 正常退出。 |
| 第二轮 `dsh --profile sdk --patch <overlay>` 本地模型探针 | 1 | 七个分析师提交通过，策略角色引用正确并写入影响说明。组合经理把定期回合当成普通对话，返回自由文本，触发缺少组合回执的终态。随后为定期组合经理补充专用观望提交提示。 |
| 最终归档的 `dsh plugin --profile sdk add <candidate>`、`dsh --profile sdk --patch <overlay>` 和官方卸载 | 0 / 0 / 0 | 隔离 Profile 复用真实 BTCUSDT 前后窗与预置前窗计划。Host 封存后窗结果并传入本轮策略上下文。八次限定会话共 97.0 秒。策略角色引用了实际结果摘要，说明这次比较支持继续以同一冻结模型复核新的 47 条配对预测。组合经理经观望提交工具返回零敞口。源账簿及回执在退出和卸载后校验一致。 [实测记录](evidence/dsh-reviewed-follow-up-evidence-2026-11-29.json) |
| `pnpm --dir apps/dsh-plugin pack`、`node apps/dsh-plugin/scripts/check-bundle.ts --archive <candidate>`、官方 `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 / 0 / 0 | 最终候选的 SHA-256 为 `9eb2ad7fe63a7f96f6c09dac02e9916b7a99d060d93075fdf5440c034a62232a`。74 个 JavaScript 文件与编译产物一致。隔离环境的安装、升级、失败恢复、降级与卸载通过，保留合成 OAuth 与用户状态。 |
| `pnpm run sbom`、`UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --skip-nx-cache`、仓库及解包 `gitleaks dir --no-banner --redact=100 --ignore-gitleaks-allow` | 0 / 0 / 0 / 0 | CycloneDX 清单含 234 个 npm 组件和 107 个 Python 组件，仓库和归档扫描无命中。709 个手写源码与测试文件均在 500 行内。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 全仓门禁通过，Python 1,036 项通过、53 项跳过。两套依赖审计均未报已知漏洞。 |
| `git diff --check`、`git ls-remote --exit-code --heads origin refs/heads/codex/bybit-ai-quant-sdd` | 0 / 0 | 差异检查通过，远端仍为 `52537755cbe50eedcc8c226d69497767134d6292`，提交与推送待整体验收。 |

本轮实际策略分析使用公开预测结果。归属与净收益相关的签名场景在模拟投影中验证，真实账户签名反馈和执行待准入。
