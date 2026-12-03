# 兼容 AI / 研究团队工具合同补齐

2026-12-03。实现者范围仅 `host-tools-ai.ts` 四项、`host-tools-research-team.ts` 六项团队工具及已复现的 sentiment 根输入错误；基线为 ca7d497 的 §17 漂移，由协调者安排独立输出审查。共享 Host、SDK、pkg/CI、模型提示、题目与 Git 不在本项修改范围。

## 已确认 drift

- `quant_brief`、`quant_decide`、`quant_decide_background`、`quant_review` 与团队 start/get/四个表单继承开放输出对象。真实数据包含多种 local/paper、拒绝、重复、未知与恢复分支，不能用统一成功包络代替。
- 输入 schema 声明额外字段禁止，但若只靠根对象检查，额外或错误类型可先触发 discovery、行情、预留或研究任务。输入须用共享 `validToolArguments` 在任何 I/O/写入前核验，不转换、不删除、不补默认值。
- `quant_analyze_sentiment` 非对象根被 Host 返回 `{ok:false,code:'invalid_arguments'}`，原输出枚举没有它。保留原成功和具体失败形状，补广告合同。
- `ResearchSnapshot.facts` 历史合同允许固定五类中的对象扩展。已封存旧记录的 facts 与摘要必须原样保留，不能以当前 producer 字段清单裁掉历史值或重算内容。

## 合同与职责

领域 schema 分离市场/账本/paper、研究证据/报告、后续观测与 job 状态。所有有限对象关闭额外字段；使用 DSH 实际支持的 type/oneOf/properties/required/boolean additionalProperties/items/enum/const。公开数据和既有表单结构复用，nullable、历史可选字段、unsealed、failed、pending/expired_unknown/unavailable、paper unknown/uncertain 均保留。

应用返回前以完整领域合同验证，不丢合法字段或仅验外层；持久化读取遇到不合法记录返回原领域 `research_record_unavailable`。已存在的 digest、challenge、follow-up 校验继续承担因果/绑定判断，新增结构校验不能把未知证据变成成功或授权。

DSH 只允许 boolean additionalProperties，无法表达 typed dictionary。动态符号/时间周期字典由应用逐键检查；研究 facts 的已知字段按实际 producer 的类型校验，旧扩展逐项检查有限、普通、无环且有界深度的 JSON 值及键。DSH 声明注明这一能力边界，完整 job/report 不开放。接受旧扩展只证明它保持合法不可信 JSON，不能事后证明来自当前 producer；不新增来源证明、不修改旧 hash。

表单先保留现有 ticket/协议域的拒绝路径（`invalid_research_arguments`、`research_ticket_inactive`、`research_report_invalid`、role unavailable）；再使用共享参数校验阻止额外字段/畸形值进入提交。普通/后台 `cycleId` 的具体文案先行保留，尤其现有 integration 回归。AI 禁用、权限、工具可见范围和后台调度逻辑不变。

## 实施文件

- 指定两个 registrar：增加输入前置核验与输出声明/领域检查。
- 新增职责单一的 `lib/ai-research-schema.ts`、AI 市场与账本/paper 输出模块、研究证据/报告/后续观测/job 输出模块；每个手写文件不超过 500 行。
- 对应领域合同与真实入口测试，必要时只扩展已有 fixture；不改共享 Host、SDK、CI 或模型提示。

软件设计哲学：领域维护自己的完整数据合同和不可表达边界，registrar 不展开长 schema，避免 DTO、权限和执行流程相互泄漏。新增模块按数据知识而非调用时序拆分；最终验证报告记录实际复杂度复核与未通过项。

## 验证计划

1. 真实注册入口验证每项声明，成功/拒绝/错误根/额外字段与错类型均对照 schema；恶意输入前 discovery、网络、任务、预留及持久化调用计数保持不变。
2. 本地 AI discovery/detail/open/reject/flat/review/duplicate，以及 internal_paper fixture/risk/filled/rejected/unknown/uncertain/recovery 分支。
3. 正常团队启动与读取：运行、完成、失败、存储失败、未知 ID、unsealed；四类真实表单接收/拒绝；普通与 scheduled 的完整持久化/后续结果。
4. 读取入口至少一份合法旧已封存扩展 facts 记录保持原字段与 hash；一份同样有正确存储 envelope 但已知字段错类型的记录准确拒绝。完整 job、嵌套 report/proposal/challenge/follow-up 和额外字段反例不能通过。
5. 沿用已存在领域回归、严格类型、lint/格式与文件行数检查。统一构建由协调者执行；初版合同完成时先通知，不启动模型或真实账户/交易。

命令、退出码及后续 drift 在 Build 报告补记；本文件当前为实施前设计，不冒称验证已通过。

## B 独立复审 drift：持久研究标的绑定（P2）

独立证据 `PUBLIC_FINDING_RESEARCH_INSTRUMENT_BINDING.json`（REQ17-RESEARCH-BINDING-01）确认：两个官方 validator 均接受正确存储校验和但 request.symbol/category 与 snapshot/proposal 矛盾的历史形状合成记录。当前 producer 在 `assertResearchSnapshot(gathered, job.request, clock())` 已校验一致，读取的新增语义检查遗漏同一约束；这不是当前 producer 已生成坏记录、来源认证或执行授权漏洞的证据。

正常工具入口要求大写 USDT symbol 与精确 linear/spot，无 trim/大小写别名；scheduled 入口固定 linear 并取 review.symbol。读取不引入归一化，精确绑定保存的 request 与顶层 snapshot、frozen_research.evidence.snapshot；已有 proposal/frozen/challenge 校验继续绑定派生提案与证据。不能把 sentiment 主题、repository、supported_markets 或跨标 cohort 引用一概当作 job 标的。

同一纯读取约束同时复用于 `researchTeam.status` 与 `panelStatus` 的持久化返回及活动任务的 provisional 冻结证据，避免仅工具回包校验而面板仍显示完成。失败返回原 `research_record_unavailable`，HTTP 面板映射原 503/unavailable；不改存储、重写字节、回算摘要或在查询时追加记录。running/未持久化失败没有 snapshot 的合法形状不新增 request 条件，旧缺失角色活动与未知观测语义保留。

回归沿现有 mandatory `research-team.ts` 的正常 fixture：两项 request-only 符号/类别矛盾、合法同标的旧 linear/spot 历史、顶层与冻结/未封存记录，以及工具拒绝和 HTTP 503；合法与非法读取前后文件字节不变，合法原 hash 与扩展保留。C 集成由协调者执行；B 的 Nx/PostgreSQL 尚在读共享 dist 时不重建它。

C 预冻结额外回放发现一处旧合成测试把“缺少历史 quote-time 字段”写成同时丢掉 request 的不完整 terminal；协调者确认最早可查真实 producer 已保存 request。测试应从完整正常持久记录构造，仅移除 priceObservedAt 并重算受影响摘要，继续表达 completed/观测 unavailable；真正没有 request 却含 snapshot/frozen 的记录明确拒绝。不能为了保留该合成测试而放宽 job 标的绑定。修正后的原命令已通过，初始失败保留在 Build 补证。
