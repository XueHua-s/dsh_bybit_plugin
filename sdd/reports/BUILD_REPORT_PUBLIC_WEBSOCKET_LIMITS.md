# Bybit 公共 WebSocket 限流与录制验收

公共行情、研究录制和私有流现在通过同一连接层访问各自固定的 Bybit 端点。连接层拒绝重定向，识别 HTTP 429 和明确的 403 频率封禁，按源站保存进程内冷却截止时间。连续行情服务用 `rate_limited` 暴露等待状态，按照交易所延迟和本地退避中较长的时间重连。短连接会继续退避。研究录制器遇到限流时返回剩余等待秒数，连续窗口成功后才发布归档。 [设计](../features/DESIGN_ENGINE_SERVICE.md#public-websocket-handshake-limits) · [Bybit 连接限流](https://bybit-exchange.github.io/docs/v5/rate-limit#websocket-ip-limit) · [行情运行手册](../../docs/runbooks/engine-service.md#http-observation-and-lifecycle)

## 安装版实测

使用隔离安装的 Python wheel 和归档版 DSH 1.4.6 Host。第一次握手由本机服务返回 HTTP 429 及 `Retry-After: 6`。行情服务在 6.002 秒后发起下一次连接，接入真实公开 Testnet 并获得新行情和盘口。认证后的 HTTP 健康接口为 `503 → 200`。DSH 状态工具通过真实本机权限代理报告 `rate_limited → connected`，OpenTelemetry 接收端的 `runtime.ready` 为 `0 → 1`。本机拒绝夹具只收到一次请求，服务停机清理了代理 socket。

同一套 wheel 的 `passive-capture` 从真实公开 Testnet 封存了连续五秒的 BTCUSDT 盘口及逐笔成交，记录 3 条深度和 2 笔成交。`passive-inspect` 返回完全一致的身份和摘要。 [研究录制运行手册](../../docs/runbooks/strategy-research-approval.md#replay-grid-and-market-making-orders)

| 命令 | 退出码 | 结果 |
| --- | ---: | --- |
| 改动前 `uv run --project python --locked --no-sync pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_public_websocket_limits.py` | 1 | 五项回归均复现，覆盖 429、403、重定向、短连接退避和录制共享冷却。 |
| 改动后 `uv run --project python --locked --no-sync pytest -q --tb=short`，选择公共和私有 WebSocket、行情适配器、公开流及研究录制测试 | 0 | 44 项通过，含真实 loopback 握手、403 等待取消、短连退避与共享冷却。 |
| `uv run --project python --locked --no-sync ruff check` 和 `ruff format --check`，选择变更范围 | 0 / 1 → 0 | 修正输出与夹具的换行格式，相关源文件通过 Ruff。 |
| `UV_PROJECT_ENVIRONMENT=<隔离环境> uv sync --project python --locked --offline --all-packages --no-editable --no-dev` | 0 | 从独立环境的 `site-packages` 运行引擎。 |
| 安装版 `python -I <公共 WebSocket 恢复探针>` | 0 | 本机握手限流后通过真实 Testnet 恢复，同时核对归档 Host 返回和实际 OTLP 数据。 |
| 安装版 `quant-engine-research passive-capture` 与 `passive-inspect` | 0 / 0 | 真实 Testnet 五秒公开样本封存并复读。两份回执一致。 |
| `uv build --project python --all-packages --wheel --offline`、内容比对、解包后 `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow` | 0 / 0 / 0 | 构建六份 wheel，核对五个变更模块的源码、归档和安装版逐字节一致。引擎 wheel SHA-256 为 `424c64b1c37f032b44f2b3e75650df3f9ac75015fd20e4cd60ae3850006e516f`，凭证扫描无发现。 |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive <验收归档>` | 0 | 复核探针加载的 1.4.6 Bundle 声明、Cordis Patch、Host 和 Client 入口。 |
| `pnpm run sbom` 与 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 两份清单从锁定环境重新生成，包含 234 个 npm 和 252 个 Python 组件。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 构建、格式、严格类型、OpenAPI、生成 SDK、依赖漏洞扫描和凭证扫描通过。Python 1,055 项通过、57 项跳过，输出 941 条警告，包括已有的 Pandas API 弃用提示。 |
| `git ls-remote --exit-code origin refs/heads/codex/bybit-ai-quant-sdd` | 0 | 远端基线为 `5253775`。本轮测试的是候选工作树，远端 CI 待候选提交。 |

## 真实 Testnet 开仓准入

重新对既有 OAuth 绑定运行安装版只读预检。首个探针到达 30 秒总时限。延长探针时限的复查在 22.3 秒内返回 `unavailable` 和 `provider_read_failed`。只记录路径、固定分类和耗时的诊断把最新失败定位到首个签名查询 `/v5/user/query-api`，5.006 秒后返回 `transport_failed`。公开 `/v5/market/time` 同期返回 HTTP 200、Bybit 业务码 0，用时 2.376 秒。

本轮权限和可用保证金记为未核验，两次取得结构化回执的探针确认了现有授权记录前后逐字节一致，订单提交保持关闭。最近一次完成全部签名读取的预检仍记录 `ip_binding_missing`、`permissions_unknown_or_excessive` 和未观察到正可用保证金。真实成交、成交后签名对账及提交推送等待账户准入。 [此前完整预检](BUILD_REPORT_BYBIT_PRIVATE_WS_LIMITS.md#testnet-范围)
