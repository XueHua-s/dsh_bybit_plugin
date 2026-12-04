# DSH 风控管理验收

2026-11-24（新加坡时间）。完成原始需求 §18 风控管理在原生 Testnet 和 Mainnet Profile 下的只读视图，并接入现有紧急停止审批。 [设计](../features/DESIGN_DSH_RISK_DASHBOARD.md)

限额来自当前所有者的配置。敞口使用同一会话和对账修订下的已签名持仓及挂单预留，以十进制字符串传输金额。对账或持仓标记证据超过 30 秒时显示缺失状态。权益、日亏损和回撤使用剔除划转后的已核对账簿。历史最多展示 20 条拒绝、应急和授权记录，只投影类型、代码、时间和可用标的。AI 模拟限额保留独立来源。本次沿用已有数据库表和权限。

原生进程复验中，主网只读账簿偶尔在数据库刚提交对账时读到不一致的内存修订。现改成一次读取固化的账户及该修订的对账快照。若读取风险预留期间修订又变化，返回限额和审计历史，同时将敞口标记为缺失。主网进程用例在 HTTP 探测时持续排空输出管道，冷启动等待沿用既有 20 秒的进程夹具上限。交易授权和运行时超时沿用原流程。

配置了控制能力时，操作员可从面板准备带环境的 DSH 草稿。Web 探针观察到原生输入框载入 Testnet 草稿，并在发送前结束。Demo 显示 AI 模拟限额并支持已配置的内部模拟应急入口，内部模拟所有者的完整原生风险视图仍待实现。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -q --tb=short`，目标 `test_native_risk_context.py`、`test_bybit_status_process.py`、`test_mainnet_owner_exposes_only_capability_scoped_observation` 与 `test_bybit_mainnet_control_process.py` | 0 | 11 项通过。覆盖范围隔离、十进制持仓敞口、有效限额、模拟签名对账、审批授予和应急历史。 |
| `dsh plugin --profile web add <packed-bundle>`、`dsh --profile web --patch <risk-overlay> --no-open --host 127.0.0.1 --port 0`、Chrome Headless 与 `dsh plugin --profile web remove @bybit-quant/dsh-plugin` | 0 | DSH 0.2.2-rc.5 临时 Profile。匿名 GET 返回 401。通过新 Profile 的预览确认后，已安装的 Web Client 在观察套接字不可用时显示缺失状态，控制入口仍准备一份带 Testnet 范围的未发送草稿。两轮前置探针未完成新 Profile 的预览确认，退出 1。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` 与 `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Python 静态检查通过，OpenAPI 与两种原生所有者契约一致。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` 与 `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 两个页面与 SDK 的构建、静态检查、类型、单测和 Bundle 检查通过。 |

## 整仓验收

风控变更前启动的 `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` 退出 1，共 783 项通过、4 项失败。失败分别发生在模拟子进程启动、两项 Testnet 进程等待和 Mainnet 模拟进程的启动冲突测试。4 项都已通过定向复验，历史整仓结果仍为未通过。

启用构建后 Host 探针的 13 项定向运行退出 1。12 项通过，包含 Mainnet 观察读取、启动冲突、进程恢复、控制及修订并发回退。Testnet 用例的读取和控制断言已结束，退出等待超过夹具从探测开始计时的 30 秒限制。夹具现在对 SIGTERM 后的退出单独计时。`BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_status_process.py` 隔离复跑退出 0，该用例在 21.42 秒内通过。

最新 `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` 退出 0，789 项全部通过，用时 539.15 秒。测试输出包含 331 条 Starlette 和 Pandas 的弃用警告。真实 Testnet 交易所验收和正式发布仍待完成。 [设置验收](BUILD_REPORT_DSH_SETTINGS_DASHBOARD.md)
