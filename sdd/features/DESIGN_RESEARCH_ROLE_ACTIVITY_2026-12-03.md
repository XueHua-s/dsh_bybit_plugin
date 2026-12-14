# 普通研究角色活动诊断：1.7.2 最小设计

状态：已在 `a47b110f4cae43f1e011724ec057bc5c7185332a` 的新工树实施，定点 Mock/Client 与静态门已运行，结果见 Build 报告。不得改 M/C7、旧归档或原研究评分。协调者已认可本边界；实现与独立复审分人。

## drift 与失败证明

D7 独立 `research-formal/INDEPENDENT_RESEARCH_REVIEW_171.md` 已核对实际失败：六角色创建，五报告接受，bull 未获合格回执；risk、portfolio、challenge 因批次屏障停止而未创建。`research-team.ts` 只保存已接受 reports，`host-research-panel.ts::projectJob` 将终态无报告角色统一映射 missing。

临时父目录的 `baseline-projection.mjs` 已用精确正式 1.7.1（SHA256 `118d10adbb2ba8979328a9401a8ee68aac1e599198bc825dba34f589f03d2583`）独立解包，通过正常 Host 注册的只读路由读取一个合成五报告 failed terminal。实际 bull、risk、portfolio 全为 missing，exit 0，未请求网络/模型/凭证，临时状态已清理。该合成反例只证明消费者混淆，不冒充真实模型未保存的原始参数；原正式 4/5 及 P2 继续保留。

## 真实可观测接口及消费者

- `collectRole` 实际进入一个已知任务/角色并绑定宿主 ticket；`runResearchTurn` 中既有 `followup` 调用是可直接观察的模型 turn 请求。不得把创建调用或请求计数宣传成成功推理。
- `submit` 原有 active ticket、单次接受和 protocol/role 守卫通过后，validator 的成功/失败可归属该角色；`submitAbstention` 的已知 portfolio/受限 flat 分支也有确定的本地解析拒绝。所有原返回码不变。
- 未知/过期/已接受 ticket、错 protocol/跨角色工具不计入角色活动；无法归属的工具参数不新解析、不关联当前任务、不改变状态或返回反馈。Host 外层 envelope 无法解析的调用也没有可靠角色归属，不将它解释为任何角色拒绝。
- `status`/`panelStatus` 与不可修改 terminal 是持久/运行读取入口。现有 `complete`/`running`/`pending` 已能覆盖已保存报告/当前运行事实，优先复用。
- `/api/bybit-quant/research-team` 的 Host 安全投影供 Client 使用。`host-agent-api.ts` 也消费 `projectJob.roles`，其既有八角色 `running_roles` SDK 合同必须保持；challenge 活动置于独立可选字段，复用独立 challenge 展示，不扩展该 SDK enum/权限。

## 有限数据设计

普通新任务（无 scheduled trigger）内存增加 `role_activity`，版本 `research-role-activity-v1`，固定九角色顺序：七 analyst、portfolio、challenge。每项只含 role、有限状态（not_started/running/finished）、实际已请求 turns、可归属 submissions/accepted/rejected 计数及 capped 布尔。所有计数上界 255；达到上界后显式 capped，界面用“至少”语义，不声称精确总数。accepted 最多 1，重复/晚到单次票据不改变统计。

由已知角色进入创建 recorder，既有 followup 调用前计一个 turn 请求；原 validator 接受/拒绝的返回路径各记一次 matched submission。角色 finally 结束 recorder。统计纯内存、不可抛异常或进行 I/O，不得影响原控制路径。accepted 仅说明本地 validator 曾接受该角色回执；任务结论仍受原清理、完整团队屏障、冻结和 challenge 约束，活动不能将失败任务改为 completed。

正常 terminal 用原 `createResearchStore.append` 的有界、0600、内容摘要和原子不可覆盖方式，随原终态封存该有限快照；重启按同记录读回。运行中 panel 投影内存实际活动。无需修改 store 格式、引入新日志协议或存文本。进程崩溃留下的 unsealed/旧 started 没有完整活动事实，显示 unknown；不从缺文件推断未开始。旧 terminal 缺字段时仍能展示已有报告/提案接受事实，执行历史及次数显式未知。

新字段禁止任何模型原文、拒绝参数/自由原因、凭据、ticket（或其摘要）、用户身份/账户/资金数值。已有研究文件中的原报告/快照行为不扩大。读取边界严格检查固定版本、九角色集合/唯一性、键集合、枚举、计数范围和一致性；异常新元数据降为 unknown，不让它授予完成事实、不泄漏未知字段，也不使合法旧报告不可读。

## 投影与人话 UI

既有 `roles` 仍为八角色，每项可选 activity；另外可选 challenge_activity。保留 table/lookup/polling 等行为。已接受报告复用 complete；新已尝试但未接受用 attempted；新明确未进入用 not_started；缺元数据用 unknown。running 任务未进入的角色仍可复用 pending。

中文/英文简洁区分“回执已接受 / Report accepted”“已尝试，未取得合格回执 / Attempted without an accepted report”“未开始 / Not started”“角色活动状态未知 / Activity unknown”。只在有诊断意义时显示提交/拒绝数或多次 turn 请求；常态一次成功不加冗余计数。旧已完成任务的尝试/提交次数未知只在任务级显示一次，不在八个接受角色和 challenge 重复；旧缺席角色仍分别明确 unknown。零 matched submissions 只说未观测到可确认的提交，不声称 Agent 没有任何工具调用；原因无法证明时不补原因。

## File Manifest

| ID | 文件 | 范围 |
|---|---|---|
| R1 | `src/lib/research-role-activity.ts`（新） | 有限 recorder、版本/读取与安全投影；不接触业务 validator |
| R2 | `src/lib/research-team.ts` | 普通任务 recorder 接线、终态/运行快照、原 submit 返回路径旁观统计；保持 ≤500 行 |
| R3 | `src/lib/research-team-agent.ts` | 原 followup 调用旁的可选观察 callback，不变预算/重试/执行 |
| R4 | `src/host-research-panel.ts`、`src/research-panel-contract.ts` | 有限安全投影、既有 phase 复用及 challenge 独立活动字段 |
| R5 | `src/client-research-activity.ts`（新）、`src/client-research.ts`、`src/client-research-challenge.ts`、`src/client-research-strings.ts` | 简洁双语活动诊断，不增加 fetch/模型/轮询 |
| R6 | `test/research-role-activity.ts`（新）、现有 `test/research-team.ts`、`test/client-research.ts`、`test/research-challenge-recovery.ts`（必要时） | 真实 Mock 角色调用/安全守卫/持久重启/正常 Host 读侧与双语输出回归 |
| R7 | SDD 设计/Build 报告/有界机读执行回执 | 真实命令、exit、范围和待独审项 |

路径均位于新工树 `apps/dsh-plugin/`，SDD 除外；根/插件版本与 test:unit 挂接由协调者修改，避免并行改 package。无新增依赖，无 SDK/OpenAPI/Python/PG 或业务表迁移。

## 可检验门

1. 固定本地 Mock（不调用模型/PG/Chrome）从原 `createResearchTeam` 真正驱动第一/二批：角色先开始，bull 有可归属拒绝后无接受；同终态、同 read API 对比 bull=attempted 与 risk/portfolio/challenge=not_started，五合格报告和 failed/proposal=null 保持。重启读回活动字节及同界面投影。
2. 无提交、已拒绝、接受前有拒绝、直接接受、多次 challenge 既有 turn、异常/中断/创建失败等可观测事实按原路径记录；接受后不重试，原报告与冻结/评分不变。
3. 未匹配/晚到/重放 ticket、错协议/跨角色调用不改变状态/计数，原返回码保留；任何无界/额外字段、超限/矛盾计数、未知版本均不能原样投影。拒绝输入正文、ticket 及其摘要不进入新增文件/投影。
4. 旧 terminal/started/provisional 及缺字段、unsealed 保持可读，缺活动明确 unknown；有旧报告可说已接受，但不能推算历史尝试次数。
5. 达 cap 后有界并标至少；常态成功 UI 无多余计数；中英文实际 React 元素显示三类不同人话及 unknown，不以 CSS/字符串存在检查替代状态驱动。
6. 运行既有 research-team、accepted-receipt、challenge/recovery、scheduled、Agent API、Client 相关 Mock 回归和 type/lint/format/build 检查；先记录未运行，实际结果后填。模型、真实正式五例和独立审查由协调者另排，不重跑到偶然通过。

## 设计约束与停止条件

布局/诊断知识各自集中在新深模块；核心只增加旁观接线，不拆交易边界或暴露原始工具参数。不引入新权限、模型调用、重试、反馈类别、validator 放宽、评分或财务状态。若必须改变上述任一项，先停该修改向协调者报告；不能以可诊断性补丁消除原研究 P2 或把旧 4/5 改分。新归档/源码和独立复审绑定后才更新验收，现阶段不写 pass。

## RST-04 独立复审 drift 与修正设计

独立精确安装包审查在有效封装的本地可写终态中，构造 bull `accepted=1/submissions=1/rejected=0` 但没有对应报告，旧投影却返回 `complete/report=null` 并显示接受。此为真实诊断边界缺陷，需要本地记录写入能力，不称远程攻击；原定点通过不能覆盖它。

修正前先用正常 Host 只读路由加失败回归。之后将活动的接受计数与已验证的发布工件分别处理：终态 analyst 必须有现有安全投影接受的持久报告，portfolio 必须有有效已完成或冻结提案，challenge 必须有现有严格 challenge 投影接受的回执。元数据声称接受而缺相应工件的行丢弃为诊断未知；存在有效旧工件仍可显示接受，不用元数据补造历史。反向矛盾（有工件但元数据说未开始/未接受）也丢弃活动计数，保留实际工件接受事实。

运行中刚 submit、等待原清理/publish 的实际窗口，活动仍为 running；即使已观测一次 validator 接受，也不能在对应工件发布前显示“Report accepted”。对该窗口保留有界观测及 running 展示，终态若最终未发布则诊断未知。此绑定只在读侧，不修改编排、validator、计数入口、报告发布、模型或交易状态。覆盖 analyst、portfolio、challenge 三类矛盾，真实 pending-publish 转换、有效旧记录及原成功/失败合同；最终新归档另 SHA 复审。
