# 拒单率、风控与 Agent 监控验收

2026-11-24（新加坡时间）。本次补齐原始 §20 中的拒单率、风控事件计数和 DSH Agent 执行状态。Alembic `0022_runtime_order_metrics` 从已提交的回报和风控记录补算会话累计值，后续记录在同一事务中更新投影。只有首条经验证的订单回报进入拒单率分母，准入否决单独计数。DSH Host 在启用 `telemetryPort` 后向同一本机 Collector 提供后台调度和研究角色状态。 [设计](../features/DESIGN_DURABLE_ORDER_METRICS.md) · [运维手册](../../docs/runbooks/engine-service.md#opentelemetry-metrics)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -xq --tb=short python/packages/quant-data/tests/test_runtime_order_metrics.py` | 0 | 2 项通过。覆盖历史回报补算、同一订单只计一次、未确认订单、跨环境隔离、事务回滚和迁移后新增记录。以备份 SHA-256 恢复原数据库副本，对比命令、回报和准入历史。测试降级与再升级可以重建相同投影。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 PYTEST_ADDOPTS='-x --tb=short' pnpm run python:test` | 0 | 整仓 801 项通过，用时 435.13 秒，含 331 条 Starlette 和 Pandas 弃用警告。进程测试验证内部模拟盘成交、否决重放及关闭前的最终保护事件。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 通过构建、类型、单元测试、Bundle、SDK 和工具检查。实际 Host 装载测试向本机接收器发送进行中、关闭和失败状态，并比对环境限制与 AI 开关。指标负载省略测试标的、模型名、研究票据和外部内容。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH `0.2.2-rc.5` 官方管理器在临时 Profile 安装、升级、降级和卸载，Host 拒绝无效 Bundle，且验收数据保留。交易所请求数为零。 |
| `python/.venv/bin/python "$(cat /tmp/bybit-durable-collector.path)"` | 0 | 官方 `otelcol 0.165.0` 解析构建后 DSH 导出器的初始、周期和关闭 JSON 批次，同时接收 Python Protobuf 的订单、风控和 `0.5` 合成拒单率。最初的探针错把每个 `stopping` 标签都当作活跃，退出 1。更正后查验两个活跃点，并通过全部负载断言。 |
| `node apps/dsh-plugin/test/research-team.ts`、本机 HTTP 307 探针 | 0 | 验证配置状态、限定环境及结束状态。内存探针确认拒绝跳转，两次失败只记一条固定诊断，重复关闭返回同一个操作。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 市场、模拟盘、Testnet 与 Mainnet 四份服务契约均一致。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` | 0 | 307 个文件格式正确，类型检查零错误。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py`、`pnpm run security:deps` | 0 | npm SBOM 包含 201 个组件，Python SBOM 包含 98 个组件。锁定的第三方依赖扫描未发现已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'`、`gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 差异格式、36 个历史提交和工作区非忽略的文本通过检查。 |

进程测试发现关闭时的短期采集缓存可能漏掉刚提交的模拟盘保护记录。退出前使缓存到期后，最后一批指标包含该保护计数。准入否决的重放也经过实测，仍只累计一次。

本次仅使用临时数据库、模拟交易和已构建 Host。真实 Testnet 订单、撤单及恢复的验收仍缺少独立的账户归属与可用保证金证据。单独的原生策略生命周期指标和托管 CI 仍待验证。整体发布条件尚未达成。
