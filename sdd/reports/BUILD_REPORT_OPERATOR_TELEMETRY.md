# OpenTelemetry 运维验收

2026-11-24（新加坡时间）。原始 §20 的实测指标通过四个 Python 启动器的 `--telemetry-port` 导出到本机 OTLP/HTTP。收集项包括行情积压、RSS、CPU、WebSocket 状态和重连、HTTP 耗时、报价延迟、原生订单观测和对账。交易所传输耗时使用固定结果标签，采集端无法取得请求正文、标头、标的或账户身份。 [设计](../features/DESIGN_OPERATOR_TELEMETRY.md) · [运维手册](../../docs/runbooks/engine-service.md#opentelemetry-metrics)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv lock --project python`、`uv sync --project python --locked --all-groups`、`uv lock --check --project python` | 0 | 固定 OpenTelemetry Python SDK 与 Protobuf 编码依赖。 |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_operator_telemetry.py` | 0 | 4 项通过。真实本机 HTTP 接收器解包市场、模拟盘及 Testnet/Mainnet 隔离进程的 OTLP。覆盖对账、重连、模拟成交延迟、禁用开关、请求内容过滤和拒绝跟随重定向。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 PYTEST_ADDOPTS='-x --tb=short' pnpm run python:test` | 0 | 整仓 799 项通过，用时 442.94 秒，含 331 条 Starlette 和 Pandas 弃用警告。 |
| `PYTHONPATH="$PWD/python/apps/quant-engine/tests" python/.venv/bin/python /tmp/bybit-otlp-public-probe.py` | 0 | 真实 Bybit Testnet 公开 WebSocket，`/health` 就绪并核对 SQLite 行情来源。已观察周期指标及 SIGTERM 后携带额外 HTTP 请求的最后一批。 |
| `python/.venv/bin/python /tmp/bybit-otelcol-receipt.py <temporary-directory>` | 0 | GitHub 官方 `otelcol 0.165.0` arm64 压缩包按发布 SHA-256 校验。独立 Collector 使用 debug exporter 接收周期及关闭批次，成功解析报价延迟和 HTTP 耗时。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 工程 Verify Gate 和四份 OpenAPI 一致性通过。既有交易 API 参数保持兼容。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` | 0 | Python 检查通过。 |
| `uv build --project python --package bybit-quant-engine --wheel --out-dir <temporary-directory>` | 0 | 解包 wheel 确认导出模块和固定 SDK 依赖。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py`、`pnpm run security:deps` | 0 | npm SBOM 包含 201 个组件，Python SBOM 包含 98 个组件。两套依赖扫描未发现已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'`、`gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 差异格式、36 个历史提交及 8.32 MB 工作区文本通过。 |

首次公开行情探针收到周期指标后退出 1。检查固定版本的 Uvicorn 行为后，发现其在 ASGI lifespan 完成后会重新发出停止信号。最终收集已移入行情和模拟服务的 lifespan，随后公开行情和官方 Collector 探针均验证最终批次。

拒单率、持久化风控事件计数、DSH Agent 运行状态和真实交易所订单验收仍待完成。

2026-11-29 的真实 Testnet 断线复验补齐所有者就绪指标。OTLP 观测呈现断线前、断线后、恢复后和关闭时的 `1 → 0 → 1 → 0`。Mainnet 的观察就绪使用其已有状态，并由模拟交易所的独立进程测试覆盖。 [断线与遥测验收](BUILD_REPORT_TESTNET_PRIVATE_STREAM.md#2026-11-29-live-disconnect-in-process-recovery-and-readiness)
