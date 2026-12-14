# Demo dashboard：Python 边界与执行设计

2026-12-03。承接 [已确认范围](DESIGN_DEMO_DASHBOARD_2026-12-03.md)、[§18 drift基线](../reports/DEMO_DASHBOARD_REVIEW_2026-12-03.md) 及协调者的明确决定。实现者负责Python，DSH/SDK与独立复核另人处理，不生成静态OpenAPI。版本/lock/SBOM由协调者维护；无用户库迁移、账户操作或发单。

## 合同与边界

- Demo `GET /api/v1/demo/risk` 使用现有NativeRiskObservation，仅共享environment允许demo。无常驻策略政策时limits=null；过期、错session/env/generation/revision的快照不能提供敞口，事件仍来自Demo自己的原生账本。观察不改账户权限。
- DemoTradingBook的recent_fills来自本会话已对账历史，同TradingFill形状，不制造示例成交；fresh book为空成交是[]，缺证据为不可用。`GET /api/v1/demo/venue-history`复用Demo签名reader与OwnerVenueHistory的身份校验、窗口/游标/去重/并发界限。观察token只读。
- 独立`--entry-control-socket`提供environment=demo、scope=control的既有broker。HTTP `POST /api/v1/demo/entry-control`接收严格DemoEntryRequest：environment/demo、session_id、request_id、action=freeze|stop；返回DemoEntryReceipt，与Testnet同字段、literal demo。授权为独立cap + 本次DSH工具调用的一次批准；持久request_id幂等，不增加私有stop frame。无open/resume动作。
- stop与新单最终handoff共用NativeEntryControl(DEMO)+BybitEntryGate，保持账户身份及owner-before-entry锁顺序。控制HTTP从线程执行，并保持owner租约；控制token不能在错误session/env、停止的owner或另一进程重放。
- 显式可重复`--stop-symbol`只在单独control socket存在时启用取消托管挂单的Nautilus runtime；重新验证Demo签名交易权限、scope/account/session/lease。共享StopDrain用Demo环境的OperatorCancel和NativeCancelStore，只处理stop前已托管、已对账、相符symbol的开放订单，绝不自动平仓或开仓。没有取消runtime时可持久stop，但明确cancellation_enabled=false/pending，不能报已撤。已claim的取消按原ID对账恢复，不把handoff当完成。
- 旧1.5.2严格SDK的独立反例要求默认GET /api/v1/demo/status保留精确旧字段及required-nullable；仅?include_entry_control=true返回entry_control，使用单字段exclude_if，不全局exclude_none。内部trading_status直接调用使用普通bool默认False。旧owner忽略参数时新SDK将缺失控制信息作为unknown/disabled。
- DemoStatus.entry_control：control_enabled、cancellation_enabled、mode、frozen、revision、managed_pending、outside_native_scope、other_open_orders、latest_cancel_outcome、latest_cancel_reasons。真实owner始终提供；旧/外部None只表示未知/未开启。身份和权限缺失不得隐式继承paper/Testnet。

## File Manifest / ADR

修改shared native_risk_observation.py、trading_observation.py、venue_history.py只扩充已有Demo读能力，不改变计算与执行成本。bybit_demo_status.py注册本环境风险/历史/严格控制路由；新bybit_demo_control.py集中控制合同、状态与持久stop，复用共享StopDrain。bybit_stop_drain.py泛化到BybitAccountSession与既有Demo reader，但拒绝Mainnet。

local_http_auth.py提取既有有界控制JSON读取供Demo/Testnet共同使用；bybit_operator_launcher.py只转发独立控制socket与stop-symbol，不改变已有批准管道。bybit_demo_owner.py继续拥有生命周期/身份核验，接入可选取消runtime和独立brokers。其现有CLI拆至bybit_demo_launcher.py，并在原模块保留兼容main入口，以保证每个手写模块≤500行、CLI不吞入长期交易细节。必要时新增bybit_demo_observation.py集中观察回调，避免owner暴露每个投影实现。旧CLI动作、管道和验证保持，不增加自动执行订单。

新增针对性Demo risk/history/control/stop测试（独立文件≤500行），保留既有Demo order/cancel/exit/owner和Testnet stop验证；修改docs/runbooks/demo-reconciliation-owner.md的读侧及取消配置段。若本设计需要触及quant_execution或研究冻结manifest，会先另报协调者，不静默修改旧证据。

## Verify Gate

本地Mock/临时SQLite与独立PG回归：Demo身份签名与跨环境拒绝；fresh/stale/wrong-scope risk、limits=null；真实fills跨重启去重且不读未来；历史页句柄隔离与认证；observe不能控制、disabled明确、重复ID幂等/冲突；stop与新单竞态原子、取消只认托管单、未配置/未知/未确认保持未完成；崩溃恢复不盲发第二次，不处理仓位。再跑相邻Demo/Testnet流程、ruff/pyright。协调者最终生成合同并独立核验已安装DSH。

局部复杂度自查9/10：共享账本/风险/分页和取消管线保持深模块，Demo只连接环境与配置，不复制交易权限模型。剩余显式生命周期依赖由owner封装并以进程/恢复测试覆盖。结果与未完成项写本轮build report；该设计不代表验收通过。
