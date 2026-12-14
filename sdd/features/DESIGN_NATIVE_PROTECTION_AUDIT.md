# 原生内部保护事件审计：F25-38 drift 与最小设计

2026-12-03。来源为独立审查对精确 1.5.1 wheel 的 veto-only 本地复现；实现者与发现者分离。本轮不修改 DSH、已验归档或真实环境，也不迁移用户库。

## 先记录 drift

原 §25 要求所有风险事件可审计。`ReconciliationStore.protect` 当前只覆盖
`account_sessions` / `emergency_states` 的可变原因，不追加历史，且未更新时间。
正常 `BybitAccountSession.protect` 连续收到 `native_order_preparation_failed` 与
`testnet_reconciliation_read_failed` 后，前因无法读回。其 SQLite 路径还未固定调用者
持有的 generation，PG 路径未通过持有所有权物理连接提交。相邻的不完整对账与重启
代次保护也只有状态写，应作为同簇修复。

`emergency_events` 的现有序号/前缀参与操作员 freeze/open/stop、退出与撤单语义；
把内部故障写成这些命令可能影响控制版本或制造授权。纸面保护表绑定 PaperSession，
通用 trade_events 又缺原生代次/前态合同。因此新增独立 typed、append-only 的
`native_protection_events`，复用现有只读风险投影而不改操作员命令表。

## 接受合同

- 一个事务、同一账户写锁内记录事件和保护状态；任一持久化失败全部回滚。记录
  session、generation、reconciliation revision、source、原因、唯一事件身份、发生/
  接收时间、原始状态/原因/代次及可选已验证的原生命令关联。source 只表明内部
  runtime/reconciliation/generation；不创建操作员命令、策略审批或资金权限。
- 默认每次真实调用是独立保护观察，即使原因重复也保留；可选稳定 occurrence ID
  为同一次重试提供幂等，重复不覆盖后来状态，换原因/上下文复用 ID 必须拒绝。
  事件 ID 不作为授权。原始观察时间保留；生效时间若遇先前状态或保护历史时钟领先，单调推进并
  明确记录两者，不能悄悄倒退或用旧时间冒充新事件。
- 修改前先获取账户写锁并比较期望 generation；陈旧 owner 不写新代次状态或事件。
  `BybitAccountSession` 始终使用其持有的代次，并通过 `_owned_store` 保持 PG 租约
  至事务提交。失去租约时拒绝持久化，不越过新 owner。
- `protect`、重启 `begin_generation` 和不完整 `record` 共用深模块，不复制审计规则。
  新建会话的初始 protected 默认值不是追溯补造的风险观察；迁移不为旧状态伪造历史。
  正常 operator/cancel/exit 已有独立命令或授权日志，保留其权限/序号语义。
- 继续以既有 `risk_activity` / `NativeRiskEvent(kind="emergency")` 呈现真实内部原因码，
  原有操作员/授权事件不变，不新增 HTTP 路由或 kind。完整关联通过环境/session
  scoped 的只读保护历史查询分页读取；列表不是新的执行入口。旧客户端有界字符串
  无法容纳的历史值保持完整存储，并以通用保护码安全投影，不令整个只读接口失败。

## 模块与迁移

影响包为 quant-data、quant-engine；无新增第三方依赖。数据/引擎版本、锁、SBOM 与
wheel 由协调者负责。计划下一 additive Alembic 修订 `0031_native_protection_history`：
创建独立表、索引、UPDATE/DELETE/替换与 PG TRUNCATE 保护；0030 旧数据原样保留，
不回填不可知原因。空表可降级，有审计数据时拒绝删除式降级，使用既有验证备份恢复。
所有迁移测试只针对临时 SQLite / 独立 PG schema。

实现边界：独立 model/持久化/只读模块；ReconciliationStore 委托；既有风险读投影
合并；BybitAccountSession 固定代次及租约；已知 handoff 可传原生命令 ID。新 owner
需要明确 schema gate，不能在缺审计表的旧库继续工作；旧历史记录不被重写。
每个手写文件≤500行。此分层隐藏原子写入、幂等与分页知识，避免泄漏到调用者。

v4 研究封印不包含这些原生 data/session 写路径，且此路径不参与离线选择器数值
计算；不改旧封印。若实现触及研究依赖清单或 quant_execution 源，将先通知协调者，
另按新依赖封存重跑。新 wheel 仍需独立复核与精确安装验收。

## 验证与独立关闭

先保留原复现失败证据，再测试普通 session protect 的两因读回、时间、前态、重启、
重复/幂等/冲突、跨代与并发、事务回滚、数据不可修改、0030 升级/备份恢复及无伪造
旧事件；用同一场景验证 SQLite 与 PG，另验丢租约。风险只读 API 复验旧 kind/code
合同和20项摘要，详细历史不因摘要上限丢失。再跑原 reconciliation、entry-control、
operator/cancel/exit、授权、原生 handoff 与已有关联回归。

本文件记录的是设计合同，不宣称实现或回归已经通过。实际命令、退出码、跳过和限制
写入本轮 build report，交协调者及独立审查者复核，失败不得用原 1.5.1 包通过覆盖。

局部复杂度自查：9/10。事务、前态、幂等和分页集中于一个深模块；原有操作员权限模块不泄漏新事件规则。剩余显式前置条件是调用者须持有账户写锁；因为它必须与原生对账/代次同事务而保留该合同，SQLite/PG 并发及回滚测试直接验证，不能封装成另开独立事务的表面简化。
