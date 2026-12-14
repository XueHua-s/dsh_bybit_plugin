# Testnet smoke 失败分类修正

日期 2026-12-03。实施与独立裁判分开。仅修改 smoke 测试与必要定点回归，不改客户端、Host/Skill、package.json 或发布材料。

## Drift / Design

此前严格模式能拒绝失败，但本地模式把 HTTP 200 无法解析、缺少 retCode 和空 ticker 也归为离线并 exit 0。现有五组 × 两模式的反例保留。

沿用 BybitError 抽象，不监听或替换正常 probe 的 fetch。仅对应固定读操作的确切 endpoint、无 HTTP 状态且无业务码，标为 no_http_response 并允许本地 skip。这只是无响应观察，不推断具体网络根因。明确的临时 HTTP 接入状态 403/408/429/502/503/504 且无非零业务码，也允许本地 skip。严格模式任何失败非零。

HTTP 200 解码/协议错误、缺 endpoint、InvalidBybitReadResponse、其他未分类错误和阶段数据验证在两模式均失败。每步立即验证后再读下一步。诊断仅固定操作/分类/结果和有界 HTTP、retCode，不输出 message、headers、body、URL 或行情值。资金费率允许负值和零，但必须有非空记录、正确标的与有效时间。价格/规则/盘口/K线按现有转换结果作基本验证。

## Build / 当前状态

已读 AGENTS、客户端 transport/error/转换合同及现有反例。正常 probe 不替换或监听 fetch，也不读取错误 cause/message。只有独立合成 preload 用固定公开响应测试真实客户端的解析与转换路径。

| 真实命令 / 条件 | Exit | 观察 |
|---|---:|---|
| 原 smoke + 既有 `public-envelope-probe.mjs`，五组 × 两模式 | 本地各 0，严格各 1 | 保存原反例，三个坏 200 包在本地被错误 skip |
| 修后相同五组 × 两模式，当前正常入口 | 见下 | 保留无响应/403合同，坏 200 均失败 |
| `node apps/dsh-plugin/test/smoke-outcomes.ts` | 0 | 33 组 × optional/strict，共 66 个真实子进程，均按预期退出 |
| `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 包含可读独立 TS 夹具及 runner |
| 三测试文件定点 oxlint、oxfmt、`git diff --check` | 各 0 | 没有用 any 逃避类型 |
| 本次五份交付文件的 `gitleaks dir --redact` | 0 | 有限报告为零发现 |
| `BYBIT_QUANT_REQUIRE_PUBLIC_TESTNET=1 node apps/dsh-plugin/test/smoke.ts` | 0 | 真实 unsigned public Testnet 五步全部 passed，原成功 marker 保留 |

固定旧样本最终结果：

| 样本 | optional exit / 最终 summary | strict exit / 最终 summary |
|---|---|---|
| 无 HTTP 响应 | 0 / skipped request_unavailable | 1 / failed request_unavailable |
| HTTP 403 接入问题 | 0 / skipped request_unavailable | 1 / failed request_unavailable |
| HTTP 200 空 ticker | 1 / failed unclassified_error | 1 / failed unclassified_error |
| HTTP 200 缺 retCode | 1 / failed invalid_response | 1 / failed invalid_response |
| HTTP 200 JSON 解析失败 | 1 / failed invalid_response | 1 / failed invalid_response |

每次失败/跳过都先输出固定操作的有界诊断，再输出兼容采集器的 `public_testnet status=failed|skipped category=...`。无响应与临时接入保留 `request_unavailable`。坏数据、业务码及其他错误使用有限失败分类。成功仍为 `public_testnet status=passed category=validated_public_responses`，不输出行情值或响应文本。

66 项还覆盖：有/无明确网络代码的无响应、指定临时 HTTP、非临时 HTTP、HTTP 200/503 的有效业务码、缺/错字段、错误标的、异常 OHLC/规则/盘口、空资金费率、无效时间、零及负资金费率、缺/错 endpoint 的 BybitError、普通应用错误、超出诊断上限的业务码，以及没有任意 message/URL/body/stderr 泄露。每一步完成基本验证后才继续下一步。验证的是现有转换合同，不声称完整原始字段或交易准入验证。

实施时当前 checkout 尚无 dist，首次回归在进入 probe 前退出，不计为业务红灯。先在私有精确 C 程序副本上验证，再在另一作者完成正常构建并确认稳定后，用当前 checkout 正常入口复跑通过。未写/清理任何 dist。测试最初的推断类型 TS7022 已以显式 outcome 类型修正。多行 JS 字符串夹具已改为有普通 export、函数及明确输入类型的独立 TypeScript，类型检查覆盖其正文。

## 交付边界

仅三份测试源码与本报告/有限收据属于本次修改：`test/smoke.ts` 286 行，`test/smoke-outcomes.ts` 83 行，`test/fixtures/public-smoke-response.ts` 165 行。协调者已将 `node test/smoke-outcomes.ts` 加入正常 mandatory `test:unit`，本实现未改 package.json。

有限收据：[public-smoke-boundary-2026-12-03.json](evidence/public-smoke-boundary-2026-12-03.json)。原始日志、原 before 样本及中间失败保留在私有证据目录。Host/Skill、客户端、授权、版本、发布材料和 CI 配置均未由本实现改动。没有真实账户、凭据或订单操作，没有提交或推送。完整工程门与独立裁判由协调者记录。

## Mandatory Nx 色彩环境回归 · 2026-12-03

Drift：整条 `pnpm run check` 的 mandatory Nx 子进程失败于 valid/false 的严格 stderr 断言。Nx 注入 FORCE_COLOR，与继承的 NO_COLOR 冲突，Node 自己产生警告。以 `FORCE_COLOR=1 NO_COLOR=1 node apps/dsh-plugin/test/smoke-outcomes.ts` 原样复现 exit 1，原 Nx 日志也包含色彩冲突警告。本次失败不是公共响应的泄露。

最小设计与实现：仅从合成测试子进程的继承环境删除 FORCE_COLOR。不改变正常 smoke、产品、响应夹具或严格 stderr/脱敏断言。runner 现为 85 行。

| 真实复验 | Exit | 结果 |
| --- | ---: | --- |
| 同一 `FORCE_COLOR=1 NO_COLOR=1 node apps/dsh-plugin/test/smoke-outcomes.ts` | 0 | 66 个子进程均符合预期，stderr 断言原样保留 |
| `FORCE_COLOR=1 NO_COLOR=1 pnpm exec nx run @bybit-quant/dsh-plugin:test:unit --skip-nx-cache --excludeTaskDependencies` | 0 | 正常 mandatory 单元入口真实执行，Nx 报 1 task succeeded，用时 52.4 秒。内层收据含 66 项 marker，无 stderr 断言失败 |
| 定点 oxlint、oxfmt、完整 `typecheck:tests` | 各 0 | 不改产品或类型边界 |
| 本轮三份交付文件 `gitleaks dir --redact`、`git diff --check` | 各 0 | 零发现，原 stderr 断言未放松 |

Nx 命令明确跳过构建依赖，使用协调者已完成的正常构建，未清理或写入 dist。外层 Node 的色彩警告保留在私有日志，不被冒称为业务失败或被过滤；本次仅消除测试自建子进程的环境冲突。[本轮有限收据](evidence/public-smoke-color-environment-2026-12-03.json)。
