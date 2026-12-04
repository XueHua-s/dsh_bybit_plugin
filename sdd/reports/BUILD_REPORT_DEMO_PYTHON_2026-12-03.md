# Demo 原生读侧与保护控制：Python 实现回执

2026-12-03（Asia/Singapore）。实现者 `/root/selection_study`；需求/发布协调、TS/SDK/UI与独立复核分别由其他执行者承担。设计见 [Python 边界](../features/DESIGN_DEMO_PYTHON_BOUNDARIES.md)，原 drift 见 [Demo 复审](DEMO_DASHBOARD_REVIEW_2026-12-03.md)。本回执是离线实现证据，不是账户/成交、盈利或交付归档验收。

## 最终行为

Demo 风险使用本会话原生对账数据和自己的保护事件。没有常驻策略限额时 `limits=null`；过期、错环境/会话/代次/修订的证据不提供敞口。Demo book 的 `recent_fills` 使用真实写入合成账本并已对账的 fills，保留 fresh 空列表与不可观测的区别，不从内部模拟盘取数据。签名 Demo venue-history 复用现有 UID/UTA/环境核验、订单/成交分页与 owner/session/window 句柄隔离。

保护控制复用 `NativeEntryControl(DEMO)`、`BybitEntryGate`、原生取消/StopDrain。新独立 `--entry-control-socket` 发放 control capability；只允许 freeze/stop。请求持久绑定 Demo session、request ID 与原始应用修订，重复相同请求读同一结果，异内容冲突；与新单 admission/final handoff 使用相同串行边界。观察 token 不能控制，不存在这条路径的 open/resume。

重复 `--stop-symbol` 只启动对应托管挂单的取消 runtime。签名权限、账本所有权、scope/account/session/lease 核验仍在。stop 接受、取消已 handoff、签名终态确认是不同状态。未配置取消范围/能力时明确 disabled/pending；故障回到观察并旋转 capability，保存原取消身份供对账，不盲发第二次。资金和仓位不自动处置，不添加 Demo 自动开仓或主网能力。

## 兼容 drift 与最小调整

独立旧 1.5.2 strict SDK 对候选默认 `/api/v1/demo/status` 的新增字段返回 invalid_response。旧调用者不能改，故普通 GET 仍精确旧12字段，包含原 required-nullable 字段；只有 `?include_entry_control=true` 添加控制元数据。使用单字段 `exclude_if`，没有全局 `exclude_none` 或放宽 validator。内部 `trading_status()` 的直接调用默认也是普通布尔 false。

TS 同事按该最终合同执行必要的第二次六份 OpenAPI/SDK 导出，此后只 check；他回报 SDK50项、build/typecheck/generated check均0。本实现者没有生成 TS 或静态 OpenAPI。新 SDK 对旧 owner 忽略参数后缺失元数据保持 unknown/disabled。

## 文件与复杂度

新增 `bybit_demo_control.py`、`bybit_demo_launcher.py` 与三份 Demo dashboard/history/stop 测试；修改 Demo owner/status、operator launcher、shared native risk/book/history 和 StopDrain。`local_http_auth.py` 提取原 Testnet 的有界读取供双方共用，未改变预算或业务期限。owner 保留兼容 main，CLI 拆出后417行；新控制152行，status165行，新 dashboard 测试363行、stop测试212行，均≤500行。

`docs/runbooks/demo-reconciliation-owner.md` 的新保护控制小节记录 CLI、取消范围、结果/恢复和兼容选择。没有 schema 迁移；quant_data、quant_execution、研究冻结行为文件未修改。轻量核对当前行为 manifest 与 v4 base 冻结文件：96项逐字段相同。版本、lock、SBOM由协调者维护。

设计自查9/10：沿用共享深模块负责权限、身份、幂等、admission与对账；Demo owner只组合环境和生命周期。未量化设计投入占比，跨进程生命周期仍需已有真实进程回归及独立交付验证。

## 实际验证

以下命令在仓库根执行，均退出0：

```sh
uv run --project python --locked ruff check python/apps/quant-engine
uv run --project python --locked ruff format --check python/apps/quant-engine
uv run --project python --locked pyright python/apps/quant-engine
uv run --project python --locked pytest python/apps/quant-engine/tests/test_demo_dashboard.py python/apps/quant-engine/tests/test_demo_venue_history.py python/apps/quant-engine/tests/test_bybit_demo_stop_process.py python/apps/quant-engine/tests/test_bybit_demo_owner_process.py python/apps/quant-engine/tests/test_bybit_demo_order_process.py python/apps/quant-engine/tests/test_bybit_demo_cancel_process.py python/apps/quant-engine/tests/test_bybit_demo_exit_process.py python/apps/quant-engine/tests/test_bybit_operator_launcher.py -k 'not postgres'
```

Ruff通过、281文件格式已一致；Pyright 0 errors/warnings；pytest **39 passed、1 skipped、9 deselected，47.97s**。唯一 skip 是 `BYBIT_QUANT_TESTNET_HOST_PROBE != 1` 的受控 DSH Host 链接探针，未把未执行项算通过。9个PG变体本命令主动排除。Starlette TestClient 发出一条现有 httpx 弃用提示，不影响断言。

本次新增普通 HTTP 双 shape 回归与旧 Demo owner/order/cancel/exit、trusted launcher 同跑，成功/拒绝判断、旧单次批准管道未放宽。历史中一次新 stop fixture 缺少 json import 导致测试失败，已修正测试导入后重跑；没有以加时或产品逻辑绕过。

协调者在新 loopback PG17 环境独立回报以下已纳入 CI 的精确节点；不是本实现者自跑结果：

| 节点（路径前缀 `python/apps/quant-engine/tests/`） | 协调者结果 |
|---|---|
| `test_demo_dashboard.py::test_demo_risk_fills_and_scope_use_its_reconciliation[postgres]` | 三节点合跑3 passed / 1.95s / exit0 |
| `test_demo_dashboard.py::test_demo_control_api_has_separate_authority_and_durable_identity[postgres]` | 同上 |
| `test_demo_dashboard.py::test_demo_stop_serializes_with_entry_and_is_scoped[postgres]` | 同上 |
| `test_bybit_demo_stop_process.py::test_demo_stop_cancels_only_managed_orders_and_recovers_without_replay[postgres]` | 1 passed / 4.81s / exit0 |
| `test_bybit_demo_stop_process.py::test_demo_stop_without_cancel_scope_reports_managed_pending[postgres]` | 1 passed / 2.40s / exit0 |

原生订单均为本地 Nautilus Sandbox 与签名 Mock 合成回执。原生取消测试实际观察 pending→native fault→observer recovery→签名 Cancelled，核对一次取消和零开仓/平仓；无取消范围测试核对持久 stop、未完成数量及原 Accepted 状态保持。

## 剩余验收

协调者负责最终全门、非 editable wheel/归档、SBOM/安全扫描和发布；独立审查者负责真实安装 DSH→Python 合成账本混合版本和界面验收。该处未完成项不由本报告代填通过。未访问用户凭证、生产库、OAuth或交易所；没有真实资金、真实私有 Demo或前向成熟/盈利证据。

## 1.7.0 CI 竞态夹具复验（仅测试变更）

1.6远程CI触发`Demo entry requires an IOC order`：旧合成开仓漏设IOC，Barrier常让stop抢先，因此旧本地pass不能证明开仓支路。只改`test_demo_dashboard.py`，不改交易/对账/授权产品代码或六轮：设真实`immediate_or_cancel=True`，在同一既有[sqlite]/[postgres]节点中用两个独立Demo会话执行两种事件同步交错。opening-first必须先持有真实gate，stop的非阻塞同门探针必须报告busy，随后恰一次READY入账，stop将未dispatch意图改为Cancelled；stop-first必须先持久提交，再拒绝旧授权且零入账。两者最终mode=stop、同Demo环境protected，Testnet读该会话仍拒绝。没有概率Barrier、额外下单或放宽产品有效期。

复算标准：每个原CI节点都必须满足顺序`[admitted,stopped]`/`[stopped,fenced]`、同账户入账数1/0、无dispatch及最终保护断言；不能仅看二线程未报错。`uv run --project python --locked pytest python/apps/quant-engine/tests/test_demo_dashboard.py -k 'not postgres' -q --tb=short`退出0，4 passed/3 deselected/1.80s；定点Ruff/Pyright0。`python3 $ACCEPTANCE_DIR/acceptance-drivers/demo-entry-interleavings-pg.py`在新loopback、标签核验的PG17.12内按原两个精确node执行，退出0，2 passed/1.57s（pytest进程实际6.45s），临时容器/网络/home均清理；命令与源hash见`N/demo-entry-interleavings-pg.json`、日志`N/demo-entry-interleavings-pg.log`。原节点名未变，可由同runner重跑；N为本轮隔离根`$ACCEPTANCE_DIR`。实现过程首次静态门提示loop闭包未绑定，改为逐次调用局部helper；新增环境断言最初误用Enum identity，核对DTO为str后改为`.value`比较，均为测试错误，最终两后端已重新实跑。
