# 公共行情盘口就绪与恢复验收

原始需求 §11 和 §20 要求识别缺失、过期的行情并恢复数据连接。此前 Ticker 仍在更新时，深度接口可能已返回 503，健康接口却继续报告就绪。现在每个配置标的都需要当前连接的有效 Ticker 和新鲜双边盘口。健康接口和深度接口共用可用盘口的判断。 [设计](../features/DESIGN_ENGINE_SERVICE.md#independent-ticker-and-depth-freshness) · [运行手册](../../docs/runbooks/engine-service.md#http-observation-and-lifecycle)

Ticker 和深度分别维护单调时钟上的截止时间，由最后可用的交易所时间戳约束。过期重放以及单边盘口无法续期。持续有新 Ticker 时，失去深度也会触发重连并重新取得源行情快照。 [Bybit Ticker](https://bybit-exchange.github.io/docs/v5/websocket/public/ticker) · [Bybit 盘口增量协议](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook)

## 实测

隔离安装的 Python wheel 经 Uvicorn 提供已认证的 HTTP 服务。测试使用真实公开的 BTCUSDT Testnet 连接。在客户端接收边界屏蔽第一条连接的 18 条深度帧，其余行情继续传递。用 `stale_after=3` 观察健康变化，保留生产 45 秒连接超时。健康与盘口接口均从 `200 → 503 → 200`，中间的 Ticker 返回 200，且交易所时间戳继续前进。就绪在屏蔽后 1.641 秒撤销，看门狗在 43.373 秒关闭原连接，45.842 秒后建立了下一连接。新连接的盘口时间戳更新。真实 OTLP 接收值为 `runtime.ready=1 → 0 → 1`，停机正常。

从已验证的 DSH 1.4.6 候选归档直接加载 Host 入口，连接隔离引擎的权限代理套接字，执行三个注册工具。`quant_get_engine_status` 依次报告 `ready → degraded → ready`。`quant_get_market_snapshot` 在三个阶段均有可用 Ticker，`quant_get_market_orderbook` 在失去深度时返回不可用，在新快照后恢复。该轮屏蔽 20 条实际深度帧，45.545 秒后进入下一连接。服务停机时清理了私有 socket。

| 命令 | 退出码 | 结果 |
| --- | ---: | --- |
| 改动前 `uv run --project python --locked --no-sync pytest -q --tb=short python/apps/quant-engine/tests/test_public_market_stream.py -k 'requires_fresh_current_order_book or do_not_keep_connection_alive'` | 1 | 四项均复现。Ticker 单独到达时健康接口误报 200。深度静默、深度重放和 Ticker 重放均没有触发预期重连。 |
| 改动后 `uv run --project python --locked --no-sync pytest -q --tb=short`，选择公共流、服务、行情验证和遥测测试文件 | 0 | 80 项通过、1 项跳过，含以上四项回归和既有 HTTP、遥测兼容测试。 |
| `uv run --project python --locked --no-sync ruff check` 与 `ruff format --check`，选择变更范围 | 0 / 1 → 0 | Ruff 发现一处换行格式，格式化后通过。 |
| `UV_PROJECT_ENVIRONMENT=<隔离环境> uv sync --project python --locked --offline --all-packages --no-editable --no-dev` | 0 | 安装的服务从 `site-packages` 导入实际运行时。 |
| 隔离环境 `python -I <公开 Testnet 盘口恢复探针>` | 0 | 真实 Bybit 流经本机控制的单路数据中断、HTTP 就绪撤销和重连，并完成真实 OTLP 导出。 |
| 隔离环境 `python -I <归档 Host 工具盘口恢复探针>` | 0 | 加载归档的 Host 注册入口，注册工具通过真实本机代理连接，完整辨别盘口中断和恢复。 |
| `uv build --project python --all-packages --wheel --offline`、内容比对、解包后 `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow` | 0 / 0 / 0 | 构建六份 wheel。安装版、归档版和源码的三个变更模块逐字节一致。引擎 wheel SHA-256 为 `24a99837559d21205fc83efecc855fabd67916fcfd5a0908d63fc93d710e59be`。凭证扫描无发现。 |
| `pnpm run sbom` 与 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 从锁定环境重新生成 234 个 npm 组件和 252 个 Python 组件的清单。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 构建、格式、严格类型、OpenAPI、生成 SDK、依赖漏洞扫描和凭证扫描通过。Python 1,050 项通过、57 项跳过，输出 941 条警告，包括已有的 Pandas API 弃用提示。 |

真实 Testnet 成交、成交后签名对账和提交推送仍待已授权账户通过开仓预检。 [最近的签名预检](BUILD_REPORT_BYBIT_PRIVATE_WS_LIMITS.md#testnet-范围)
