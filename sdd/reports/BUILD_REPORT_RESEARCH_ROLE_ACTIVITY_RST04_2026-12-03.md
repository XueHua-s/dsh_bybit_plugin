# BUILD REPORT：RST-04 接受事实与诊断元数据绑定

日期 2026-12-03，实现工作在独立工作树完成。独立审查与实现分开；协调者负责重新封装同为 1.7.2 的新候选、独立真实 UI/管理器复验及最终全门。旧归档与首次失败证据保留。

## 实质 drift / 失败先验

D8 独立安装包 `evidence/independent-ui-172/research-ui-accept.json` 的 `claimed_success_without_report` 在合法封装、本地可写的终态里，将 bull 计数改为 accepted=1/submissions=1/rejected=0，却不提供报告。初版 Host 返回 complete/report=null，UI 显示接受。这是读侧实际缺陷，需本地记录写入能力，不能称远程攻击；此前正常/有界/旧记录回归没有覆盖该矛盾，不能以已有通过消除此发现。

先将 analyst/portfolio/challenge 三类无工件接受声明写入正常 Host 路由回归，尚未改产品时运行 `node test/research-role-activity.ts`，实际 exit 1：bull 的 actual=complete、expected=unknown。首轮失败保留在 `W/checks/rst04-red.log`，没有删除、重写旧归档或把失败计为通过。

## 最小修正

- `src/host-research-panel.ts` 从原有安全投影已验证的持久 analyst 报告、有效完成/冻结提案、严格独立 challenge 回执构造发布工件集合。
- `src/lib/research-role-activity.ts` 的读侧投影必须显式接收该集合。终态 accepted 计数与发布事实矛盾的行丢弃为诊断未知，不能显示接受；反向矛盾也丢弃活动，但有效旧工件仍可显示已接受。
- 新本地 Mock 确实 submit 成功后卡在原 dispose/publish 窗口：报告未发布时保持 running。若随即按原流程中断，终态没有报告，曾观测到接受的计数也不能变成接受显示，仍为 unknown。
- 两条双语未知文案泛化，避免将“记录存在但矛盾”误说成“未记录”。最终为“角色活动状态未知 / Activity unknown”“有角色的尝试或提交次数未知 / Some role attempt or submission counts are unknown.”。指定状态仍为 “Attempted without an accepted report”。旧完成记录的全任务未知次数说明仍只出现一次。

只改两个读侧产品文件、这两条双语文案、同一测试文件及 SDD。核心编排、validator、计数入口、prompt/模型调用、预算/重试、评分、授权/交易、CI 和 Python 全部未改；不增加依赖或 SDK 合同。全部手写文件低于 500 行。

## 真实验证

从正常 app cwd 运行 Node 测试，repo cwd 运行 pnpm。完整日志在 `W/checks/rst04-*.log`；机器证据 `sdd/reports/evidence/research-role-activity-rst04-2026-12-03.json` 绑定有限结果、命令与 source/log SHA。

| 命令 / 方法 | Exit | 结果 |
|---|---:|---|
| 失败先验 `node test/research-role-activity.ts`，旧实现 | 1 | 确定复现 complete/report=null 矛盾 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:build --skip-nx-cache` | 0 | fresh 3 tasks 通过，无缓存；最终两条文案之后由协调者再 fresh 构建封包 |
| `node test/research-role-activity.ts`，修正后 | 0 | 三类无工件接受声明均退未知；有效旧报告与矛盾元数据分离；真实 pending-publish→中断终态未知；原守卫、重启、cap 和旧记录场景保持 |
| `node test/research-team.ts` | 0 | 原九角色、缺源 flat、scheduled、清理、重启和研究合同保持 |
| `node test/client-research.ts`，含最终词条复跑 | 0 | 中英接受/尝试/未开始/未知，正常成功无冗余次数，旧记录单任务说明 |
| `node test/research-challenge-recovery.ts` | 0 | 原重试/接受后不重试 |
| `node test/research-thesis-challenge.ts` | 0 | 原冻结/挑战/观测 |
| `node test/agent-api.ts` | 0 | 原结构化 API 与角色边界 |
| `pnpm --dir apps/dsh-plugin run typecheck` | 0 | 读侧产品类型门 |
| `pnpm --dir apps/dsh-plugin run typecheck:tests`，首次 | 2 | 新 pending fixture 的 configure 边界为 unknown，两个参数缺显式类型（TS7006）；保留首轮日志 |
| 同类型门，显式复用 AgentServices 原参数类型后 | 0 | 不使用 any、忽略声明或降低门 |
| 定点 `oxlint`、`oxfmt --check`、`git diff --check` | 各 0 | 此次文件没有新增 lint 警告；行数合规 |
| 真正 D7 旧完成 CAS 再经新 Host / 两语言 React 只读复算 | 0 | 原 7 analyst / 8 团队角色及 challenge 接受保留；每语言 9 接受标签、1 未知次数说明；源 SHA 不变，无原文/HTML 入仓 |

没有模型、PG、Chrome、真实账户或钥匙串调用。旧 CAS 复算只输出有限计数与 SHA，临时状态已清理。原研究 4/5 与 RESEARCH-DEGRADED-01 履约/质量 P2 不因本修正改分或关闭。

## 当前交付状态

源码和词条最终冻结；本地失败先验→修正后定点验证完成。初版 RST-04 未通过的候选仍为历史失败记录；新候选必须有独立 SHA，由原独立审核者按同条件复验。发布、最终真实 UI 和同 head CI 尚需协调者签署，不把本文的定点通过当成发布或交易授权。
