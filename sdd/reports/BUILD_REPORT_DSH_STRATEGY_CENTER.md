# DSH 策略中心验收

2026-11-24（新加坡时间）。完成原始需求 §18 策略中心的策略库、版本、默认参数、原生回测、候选与 Testnet 运行视图。 [设计](../features/DESIGN_DSH_STRATEGY_CENTER.md)

策略目录、回测与候选通过现有独立引擎读取。候选列表最多 12 条，并通过原始摘要校验。回测根据精确版本与归档显示分窗样本、收益、最大回撤、成交订单和夏普指标。Testnet 视图列出当前授权版本和本授权周期的最近选型，再列出最多 12 个已持久化的历史计划，关联入场和反向订单的状态。每项权重均作为计划证据展示，未生成数据库迁移。本增量没有新的执行权限。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` 与 `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 构建、静态检查、类型、插件单测、Bundle、SDK 和工具测试通过。本授权周期的最近选型与上一代计划的显示隔离通过组件测试。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` 与 `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Python、OpenAPI 与生成的客户端一致。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short`，目标 `test_research_history.py`、`test_research_lab_api.py` 与 `test_bybit_strategy_execution_process.py` | 0 | 11 项通过。覆盖归档回放、候选摘要及恢复、Host 未测量状态、观察权限、当前授权、计划权重、原生成交和重启恢复。 |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_strategy_transitions_process.py` | 1 | 反向、冻结和重启用例通过。减仓用例启动替换进程后未在 20 秒内观察到私有流就绪。 |
| 同一命令单独选择 `test_strategy_position_transition_and_durable_leg_receipts[reduce]` | 0 | 减仓用例重跑通过。减仓和反向计划与各自的原生回执均通过验证。 |
| 临时 `dsh plugin --profile web add`、`dsh --profile web --patch <strategy-overlay> --no-open --host 127.0.0.1 --port 0`、Chrome Headless 与 `dsh plugin --profile web remove` | 0 | 未登录路由返回 401。已安装面板通过真实本地引擎读取 386 小时 BTCUSDT Testnet 归档的 Nautilus 回测、可选版本及已留存候选。切换到未测量的版本后清除上一份回测并显示缺失状态。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 临时 Profile 安装、升级、失败恢复、降级、卸载和合成状态保留通过。 |
| `pnpm run sbom`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --output-style=static` 与 `pnpm run security:deps` | 0 | 201 个 npm 与 93 个 Python 组件，无本机文件依赖地址，未发现已知依赖漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` 与 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 36 个提交的历史及约 7.97 MB 的工作区文本通过。 |

## 整仓验收

上一轮的 `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` 退出 1，共 774 项通过和 13 项失败。失败涉及子进程超时及原生进程未及时达到预期状态。标准定向复跑中 11 项通过。撤单和减仓等待再次超时，随后隔离运行相同测试函数，两项均通过。最后用 `uv run --project python --locked pytest -q --tb=short` 单独执行上述撤单和减仓测试，2 项在 11.57 秒内通过，至此原 13 项均通过定向复验。新一轮整仓 Python 正在运行。风控与设置页面、真实交易所验收及正式发布仍待完成。BTCUSDT 前瞻模拟已完成独立验收，审批账簿保持空。 [前瞻模拟结果](BUILD_REPORT_PAPER_MARKET_RECOVERY.md)
