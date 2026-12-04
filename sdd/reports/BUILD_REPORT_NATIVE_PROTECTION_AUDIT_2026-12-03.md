# F25-38 原生保护历史修正

2026-12-03；实现者与发现者、独立复核者分离。对应 [drift 与最小设计](../features/DESIGN_NATIVE_PROTECTION_AUDIT.md)。本轮只修改 Python 原生持久化/会话边界及测试，不修改 DSH、保留的 1.5.1 归档、实际账户或用户数据库；尚不代表新 wheel/归档已发布或安装。

## 修正与可查范围

独立审查在精确 1.5.1 的正常 `BybitAccountSession.protect` 入口发现：
`native_order_preparation_failed` 后再发生 `testnet_reconciliation_read_failed`，前因被覆盖，`EmergencyState.updated_at_ns` 未更新，也未追加风险历史。原复现留在私有部署证据 `evidence/coverage-audit/native-audit.json`；既有归档及该失败记录保留。

- 新增 [native_protection.py](../../python/packages/quant-data/src/quant_data/native_protection.py) 与 [0031](../../python/packages/quant-data/alembic/versions/0031_native_protection_history.py)。每个内部观察独立留存事件 ID、session、generation、对账 revision、来源、原因、可选同账户/同代次已验证的原生命令、原始观察时间及生效时间；保存账户与紧急状态完整前态。原始观察时钟可落后，生效时钟按前状态和先前保护观察单调推进，两者分别保存。
- `protect`、重启代次和不完整对账共用同一写入规则。账户写锁覆盖原始状态读取、历史与当前状态、提交；失败全部回滚。已有重启恢复/命令身份保持原合同。新会话的初始 protected 默认值不冒充历史事件。
- 默认重复调用保留每一次观察；显式 `event_id` 表示同一发生的重试，同一上下文幂等且不会覆盖较新的当前原因。复用 ID 换原因/代次/revision/命令拒绝。默认调用合同 `protect(reason) -> None` 保留。
- `BybitAccountSession` 的保护、代次、对账和激活写入绑定持有的 generation，PG 经 owner 的物理连接提交。刷新新代次的读视图不能让旧 owner 取得写权；失租约拒写。临时 PG 后端在审计 INSERT 前被终止时，整个事务回滚，新 owner 可接替。
- 不把内部保护混入操作员命令序号。`emergency_events`、entry-control、撤单/退出及 Mainnet 许可日志继续承担原权限语义；新表 `source` 为 `runtime/reconciliation/generation`，不创建审批、命令或资金权限。
- 现有 `risk_activity` 和 `NativeRiskEvent(kind="emergency")` 摘要可读真实原因码，最多20项；无新 HTTP 路由、kind 或响应字段。128字符的合法内部旧值保留完整明细，有界旧客户端摘要回退 `native_protection`，避免整个响应失败。新增只读 `session.protection_history(after=0, limit=100)` / store 同名查询，按环境与会话分页，跨代次历史不丢失，limit 为1…1000，cursor 为上一页末条 `sequence`。

相邻写路径检查：`native_entry_control.protect_entry` 由已有 operator/revocation 日志驱动；`native_cancel.record_cancel_claim`、`native_position_exit.journal_position_exit` 自带原紧急命令历史；paper `admission_events.protect_record` 已有独立 paper 保护日志。此次修复原生 `protect`、不完整对账、重启代次三条无历史路径，不改变这些操作员/纸面权限模型。

## 迁移、版本与冻结研究

包为 quant-data 0.1.1 与 quant-engine 0.2.1；无新增第三方依赖。版本、最小依赖、lock、SBOM、新 wheel 由协调者独立维护；`quant_execution` 未修改。新原生 owner 要求 0031，缺表旧库启动时明确拒绝。研究只读数据库的既有 schema 合同未提高。

0031 additive 创建新表/索引，0030 数据原样保留且新历史为空，不推断已丢失的旧原因。UPDATE、DELETE、SQLite REPLACE、PG TRUNCATE 被拒绝。空历史可降级；有历史时拒绝删除式降级并要求验证备份恢复。SQLite 演练经既有 `upgrade_sqlite` 生成备份及 SHA，通过 `restore_sqlite` 恢复到新文件，恢复字节与备份一致且确认为0030。PG 演练只在一次性 schema 验证0030状态、原操作员事件/控制版本原样、空表可逆与有历史拒删；没有声称已做实际用户 PG 备份恢复。

v4 基准冻结记录的96项 `behavior_dependencies` 与当前现场逐项相同，`changed_keys=[]`。本次原生 data/session 路径不参与离线研究 replay，未改旧封印、经济结果或归档。本轮仅证明这些行为依赖未变，不把旧研究证据扩大为新原生包验收。

## 真实验证

以下命令从仓库根执行。PG runner 由协调者提供，只绑定 loopback 的一次性 PostgreSQL17、隔离 venv/schema，结束停止容器；测试没有读取凭证或接触既有数据库。CI 已由协调者登记新测试选择器。

| 命令 | 真实结果 | 范围 |
|---|---|---|
| `uv run --project python --locked pytest python/packages/quant-data/tests/test_native_protection.py python/packages/quant-data/tests/test_native_protection_migration.py python/apps/quant-engine/tests/test_native_protection_session.py -q --tb=short` | exit0；17 passed /20 skipped | SQLite；跳过为未注入PG及SQLite不适用物理PG租约 |
| `python3 $ACCEPTANCE_TMP/run-review-postgres.py python/packages/quant-data/tests/test_native_protection.py python/packages/quant-data/tests/test_native_protection_migration.py python/apps/quant-engine/tests/test_native_protection_session.py -k postgres` | exit0；18 passed /2 SQLite不适用skip /17 deselected | PG最终新测试；包含真实后端终止、并发、代次和0030保留 |
| 同runner加 `python/packages/quant-data/tests/test_postgresql_migrations.py -k postgres` | exit0；26 passed /2 SQLite不适用skip /15 deselected | 增补Demo/Mainnet初始状态两例之前；含原PG迁移回归 |
| `uv run --project python --locked pytest python/packages/quant-data/tests/test_native_protection_migration.py python/packages/quant-data/tests/test_reconciliation_store.py python/apps/quant-engine/tests/test_bybit_private_stream.py -q` | exit0；33 passed | 原对账与私有流恢复；PG新迁移用例增补前 |
| `uv run --project python --locked pyright python/packages python/apps` | exit0；0 errors/warnings | 全Python类型 |
| `uv run --project python --locked ruff check python/packages python/apps` 与 `ruff format --check python/packages python/apps` | exit0；480 files already formatted | 全Python lint/格式 |
| `pnpm exec nx run quant-engine:openapi-check` | exit0；6类schema | 既有HTTP合同逐字一致 |
| `git diff --check` | exit0 | 空白检查 |
| `uv run --project python --locked pytest python/apps/quant-engine/tests/test_bybit_admission.py -q -k preparation --tb=short` | exit0；1 passed /7 deselected | 真实 handoff 准备失败，两因及前命令关联读回 |
| `gitleaks stdin --no-banner <` 本报告及机器证据（分别） | exit0；0 leaks | 新证据脱敏 |

初轮发现的迁移联动与实现问题已纠正：旧测试硬编码0030；新表令 downgrade 更早拒绝，因此保留既有 `refusing downgrade` / `contains user data` / `history must be preserved` 诊断；命令模型的代次字段正确使用 `account_generation`。一条探索命令误用了不存在的 `quant_engine.openapi` 模块（exit1），后续使用项目真实 Nx OpenAPI gate，不能把该探索命令算通过。

扩大 `uv run --project python --locked pytest python/packages/quant-data/tests python/apps/quant-engine/tests -q -x --tb=short`：249 passed、36 skipped 后，Mock native `test_bybit_operator_exit.py` 的 `sqlite-close_position` 在原8秒等待 filled 超时，exit1；同条件单例第二次仍超时，不能视为全门通过。同一驱动延长诊断观察至12秒时真实 filled=0.002、exit0、stderr空，新历史也可读回窗口关闭及停止原因；未修改产品或测试时窗。原8秒单例第三次重跑在首段 filled 已通过，随后 replacement 的8秒 existing 状态等待超时（exit1），仍不算该测试通过。最后一次计时诊断首个 filled 响应为启动后 **5.233秒**，Mock admission 在10秒业务授权截止前 **4.887秒**，worker exit0、stderr空。此诊断没有证明前两次超时的精确首次成交时刻，也不替代原测试门；未改变业务授权时限。协调者已要求不重复竞争整套，改由主门独占复验。

## 关闭条件与限制

最终机器记录保存为 [native-protection-audit-2026-12-03.json](evidence/native-protection-audit-2026-12-03.json)，附本任务源码摘要。完整 Python/PG/secret/dependency 门、匹配 PR head 的 CI、新 wheel 的0030迁移和精确安装验收由协调者与独立审查者复核；本报告不替代他们的结论。没有真实账户、订单或实际用户库迁移，不触动已验证 DSH 归档。F25-38 必须在实现另人复核且同条件重跑后才可关闭；上述8秒进程等待不确定性保留到真实复验解决。

公开命令中的 `$ACCEPTANCE_TMP` 表示本次验收临时目录。完整调用和原始报告保存在私有交付目录。
