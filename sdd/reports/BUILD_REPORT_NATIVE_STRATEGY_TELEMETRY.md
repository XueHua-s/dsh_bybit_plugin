# 原生 Testnet 策略监控验收

2026-11-24（新加坡时间）。Testnet 所有者现在发布 `strategy.runtime.readiness` 和 `strategy.runtime.phase`。就绪度复用本轮对账、私有流、Nautilus 和准入证据，活动阶段由采集线程从现有队列按环境、会话和所有者世代读取。授权与计划校验仍由原有执行路径处理。 [设计](../features/DESIGN_NATIVE_STRATEGY_TELEMETRY.md) · [运维手册](../../docs/runbooks/engine-service.md#opentelemetry-metrics)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -xq --tb=short python/packages/quant-data/tests/test_native_strategy_phase.py` | 0 | 验证排队、评估、等待平仓、反向评估、世代切换、Mainnet 隔离和缺失库的只读行为。 |
| `uv run --project python --locked pytest -xq --tb=short python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py::test_native_restart_reconciles_original_fill_without_rearming_execution` | 0 | 真实模拟进程本机导出 OTLP。验证暂停在评估阶段的请求、恢复后仅观察、旧授权失效、原订单恢复及关闭状态。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 PYTEST_ADDOPTS='-x --tb=short' pnpm run python:test` | 0 | 最终整仓 802 项通过，用时 595.80 秒，含 331 条 Starlette 和 Pandas 弃用警告。覆盖关闭日志兼容、临时 Host、策略回执和其他既有测试。 |
| `PYTHONPATH="$PWD/python/apps/quant-engine/tests" python/.venv/bin/python "$(cat /tmp/bybit-native-strategy-collector.path)"` | 0 | 将同一模拟所有者进程的指标转发给官方 `otelcol 0.165.0`，确认活跃的就绪、评估、恢复后仅观察和关闭标签，验证负载隐去测试标的、会话与请求编号。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 工程验证和四份 OpenAPI 通过。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` | 0 | 310 个文件格式检查通过，类型检查零错误。 |
| `uv build --project python --package bybit-quant-engine --wheel --out-dir <temporary-directory>` 与同参数 `bybit-quant-data` | 0 | 两个 wheel 已构建，归档包含策略指标、证据判定和队列读取模块。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx graph --file=<temporary-directory>/graph.json` | 0 | 发现 9 个项目、8 条内部项目依赖，核对了引擎到数据包以及 DSH 到 SDK 两条实际边。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx affected --base=HEAD -t build --output-style=static` | 0 | 受影响的 7 个项目通过构建，其中 3 个命中缓存。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py`、`pnpm run security:deps` | 0 | 重新生成 npm 与 Python SBOM，第三方依赖扫描无已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'`、`gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 差异格式、36 个历史提交与工作区文本通过检查。 |
| `pnpm run format:check`、`pnpm dlx oxfmt@0.80.0 --check -c <temporary-config> <typescript-files>` | 1 | 原始 §22 的格式命令仍未接入。以接近现有样式的临时配置检查 189 个 TypeScript 文件，其中 175 个报告格式差异。本轮探针只读。 |

首次整仓运行发现关闭日志多出字段并退出 1。随后恢复了既有 JSON 日志格式，由遥测适配器映射原有恢复和关闭事件。首次 Collector 探针等待策略准入指标时没有及时读取进程 stdout，导致本机请求超时并退出 1；探针改为先暂停实际评估，再持续读取恢复后的 stdout。并行运行的一次专项回归中，既有未授权启动测试在五秒内未退出，专项进程退出 1，仍以随后整仓结果验证。

真实 Bybit Testnet 下单、撤单和网络恢复验收仍缺账户归属和可用保证金证据。同步核对了 Bybit Demo 的原生接入差距。锁定版 Nautilus 的 Demo 枚举与 REST 环境解析通过离线检查，公开端点返回成功，仓库仍缺 Demo 执行、持久化对账和安装联调。 [Demo 设计](../features/DESIGN_NATIVE_BYBIT_DEMO.md)
