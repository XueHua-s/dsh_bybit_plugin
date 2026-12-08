# BUILD REPORT：普通研究角色活动诊断

后续独立审查已发现并修正 RST-04：初版计数不能单独作为终态“接受”的依据。本报告保留初版实际执行历史；当前读侧修正、失败先验和新的回归见 `BUILD_REPORT_RESEARCH_ROLE_ACTIVITY_RST04_2026-12-03.md`。初版机器证据的 source hash 不替代修正后候选的绑定。

## Metadata / Mode Selection

日期 2026-12-03，实现与复核使用独立工作树，基线 `a47b110f4cae43f1e011724ec057bc5c7185332a`。设计为 `sdd/features/DESIGN_RESEARCH_ROLE_ACTIVITY_2026-12-03.md`。需求为协调者授权的有限诊断子项，不扩展原 RESEARCH-DEGRADED-01 研究合同/质量修复范围，不虚构新前期材料。

使用顺序 default。九角色的活动协议在一个纯模块中集中，既有编排仅旁观接线；UI 格式在独立小模块中集中。无新依赖、runtime prompt 或安全/资金权限表面；实现与独立审核分人。协调者负责版本、正常 test:unit 挂接、产品文档、最终构建/归档和全门。

Status：实现与定点验证完成；最终同包独立审查及总验收待协调者确认，不预签发布通过。

## Summary / Drift Detected

旧终态只留 accepted reports，正常 Host 将“实际尝试但无合格回执”和“因前批屏障停止而未开始”统一显示 missing。实现前用精确 D7 1.7.1 归档，经正常注册的只读路由读取合成五报告失败记录，实际 bull/risk/portfolio 均为 missing；exit 0，无模型/网络/凭证调用。临时原件和有限回执在 `W/baseline-projection.{mjs,json,log}`。这只证明消费者混淆，不能重建缺失的真实 bull 参数。

新普通任务记录固定九角色的有限活动：宿主进入角色、实际 followup turn 请求、通过原票据/角色守卫的 validator 接受/拒绝。计数上界 255、接受最多一次，超限显式 capped。正常终态沿用原 0600、限长、摘要、不可覆盖存储一并封存；不新建明文日志或复制原始输出。重启读取同记录；旧记录/缺字段/异常活动/崩溃 unsealed 均保持未知。既有已接受报告、提案和独立质疑仍按原事实显示。

未知、过期、重放 ticket 或错协议/跨角色调用在原守卫处返回，不改变活动统计；原返回码与模型反馈不变。无法归属的外层工具参数不猜角色。新字段只含固定角色、状态、计数和布尔，完全不接收原文、原因字符串、参数、身份、ticket/其摘要、凭据或资金。

八角色 `roles` 与既有 Agent API/SDK enum 保持，独立 challenge 活动另投影。UI 使用简洁中英文，常态一次成功不追加计数；只有多次/拒绝/未收到可确认提交时给有限说明。旧完成任务的未知次数任务级只显示一次。接受一次不等于整个研究任务完成，原清理、完整团队屏障、冻结与 challenge 条件不变。

## Task Execution / Files Changed

| Manifest | 文件 | 实施 |
|---|---|---|
| R1 | `src/lib/research-role-activity.ts`（新） | 有限 recorder、版本和严格安全投影；不依赖文本/票据、不做 I/O |
| R2 | `src/lib/research-team.ts` | 普通任务接线、正常终态/运行快照、原接受/拒绝旁观计数；494 行 |
| R3 | `src/lib/research-team-agent.ts` | 原 followup 旁可选计数，不增调用、重试或预算 |
| R4 | `src/host-research-panel.ts`、`src/research-panel-contract.ts` | 原 phase 复用、attempted/not_started/unknown、有限 activity 与独立 challenge_activity |
| R5 | `src/client-research-activity.ts`（新）、`client-research.ts`、`client-research-challenge.ts`、`client-research-strings.ts` | 双语人话、异常计数及单次未知说明，无新 fetch/轮询 |
| R6 | `test/research-role-activity.ts`（新）与现有 `research-team.ts`、`research-challenge-recovery.ts`、`client-research.ts` | 原组件/Host/编排真实本地 Mock 回归及双语渲染 |
| R7 | 本设计/报告及有限机器证据 | 基线反例、命令/退出码、旧样本只读与剩余边界 |

上表源/测试路径均相对 `apps/dsh-plugin/`。所有手写文件低于 500 行。没有修改 Python/wheel、SDK/OpenAPI、validator、工具 schema、prompt 版本、评分、真实账户、数据库或旧归档，没有提交/推送。

## Verification Results

`$REPO` 表示独立工作树，原始定点日志位于 `$EVIDENCE/checks/`，repo 命令从新仓库根、Node 测试从正常 app cwd 执行（个别明确全路径复算也留在日志元数据）。

| 命令 / 方法 | Exit | 实证范围 |
|---|---:|---|
| `pnpm exec nx run @bybit-quant/dsh-plugin:build --skip-nx-cache` | 0 | 3 tasks succeeded，明确跳过缓存；协调者另负责最终冻结源 fresh 构建 |
| `node test/research-role-activity.ts` | 0 | 原编排确实运行两批；bull 两拒绝或零可确认提交，后续未开始；正常 Host 读侧、同记录重启、旧/崩溃未知、守卫不变、创建失败与 turn=0 分离、有界/capped、晚到无改写 |
| `node test/client-research.ts` | 0 | 实际 React 中英文三类状态/未知、拒绝数、普通成功无多余计数、历史任务仅一次未知说明 |
| `node test/research-team.ts` | 0 | 正常九角色和缺源 flat、已有 source/timeout/shutdown/重载、安全边界与 scheduled 研究/后续核验全部保持 |
| `node test/research-agent-receipt.ts` | 0 | 已接受回执及时结束原 turn，原清理不变 |
| `node test/research-challenge-recovery.ts` | 0 | 既有 challenge 一次受限重试、接受后不重试；计数等于实际 followup |
| `node test/research-thesis-challenge.ts` | 0 | 原冻结/独立反方及后续观测回归 |
| `node test/agent-api.ts` | 0 | 既有结构化 Agent API 回归，未扩角色枚举或权限 |
| `pnpm --dir apps/dsh-plugin run typecheck` | 0 | 应用类型门 |
| `pnpm --dir apps/dsh-plugin run typecheck:tests`，首次 | 2 | 新测试直接引入既有 react-dom/server 时缺类型声明（TS7016）；实际运行本身为 0，没有归因产品故障 |
| 同测试类型命令，按现有 render.ts 的 createRequire + 显式最小 SSR 合同修正后 | 0 | 无新依赖、无 any/宽松声明或跳过门 |
| 定点 `pnpm exec oxlint …` | 0 | 新文件 shadow/reverse 警告已局部消除；仅四项原 client/test scoping/shadow/loop 警告保留，不改无关代码 |
| 定点 `pnpm exec oxfmt --check …`、`git diff --check` | 0 | 格式/空白与文件行数符合约束 |

所有模型/网络均为本地替身或显式拒绝；没有执行新的真实模型场景、PG 或 Chrome。定点 Mock 不能证明模型完成率改善，也不取代同包独立审查。第一次新增测试的 TS7016 与新增 lint 警告按原诊断修正、保留首次日志，没有改产品校验。

## 真实 D7 旧完成样本只读复核

协调者提供 CAS 的正式 fresh_trend 旧 terminal，字节 SHA256 为 `5fb17071154c664244e0bf22cb8c0f55e5bbcf752bf73528cf65c432d214ec53`。只读核对源文件及内部 document 摘要，临时独立 Host 读取旧记录，再以真实 Client React 渲染两语言，exit 0：保留 7 analyst 报告、8 团队角色及独立 challenge 的接受事实；活动字段未知；每语言恰 9 个接受标签，未知次数说明各恰 1 次。源文件前后摘要不变，0 模型/网络/凭证调用，临时状态清理。

`W/legacy-completed-view.{mjs,json,log}` 仅输出有限计数和哈希，没有把正文、HTML、ticket 或原输出复制入仓；原记录仍在原私有 CAS。本检查不宣称浏览器布局已验收。

## Acceptance / Advisor Ledger

角色区分、有限安全元数据、原守卫和返回码、持久/重启、旧字段未知、真实旧接受事实、双语正常/失败布局均已有本地证据。协调者关于旧完成任务重复提示的审查意见已采用“单任务说明”，真实旧记录两语言计数证明其只出现一次；指定英文为 “Attempted without an accepted report”。

普通研究仍须七分析师完整屏障、原缺源方向限制、组合表单、冻结和独立质疑。此前真实 4/5 与 RESEARCH-DEGRADED-01 工作流履约/研究质量 P2 保留；本补丁只修其可诊断性子项，不更改旧记录、评分或有效研究结论，不将安全失败算研究成功或授予交易权。

## Final Status

源码、词条和定点测试冻结；实现及上述本地门完成。待协调者将最终 1.7.2 归档、同 head CI/全门、独立实现复审/真实客户端验收绑定，之后才能签署最终发布。不存在需要资金、真实订单或私有账户操作的待办。
