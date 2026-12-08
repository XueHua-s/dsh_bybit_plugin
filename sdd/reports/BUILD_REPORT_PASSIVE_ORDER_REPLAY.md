# 网格与做市挂单回放

研究 CLI 提供 `passive-capture`、`passive-inspect` 和 `passive-replay`。采集器在单次公开 Testnet 连接中保存 50 档盘口和逐笔成交，记录接收顺序，拒绝截断、重置、跨序号断档和冲突的成交 ID。归档以私有权限发布，原文件受覆盖保护。网格按固定价位分配预算并用实际成交量挂退出单。做市按下一次有效盘口观察刷新两侧挂单，并根据库存调整数量。两种策略都等待旧单撤回再发新单。 [设计](../features/DESIGN_PASSIVE_ORDER_REPLAY.md) · [运行手册](../../docs/runbooks/strategy-research-approval.md#replay-grid-and-market-making-orders)

原生回放使用 NautilusTrader 1.231.0 的 L2 排队和流动性消耗模型。只有更新于提交时刻的同一品种对手方成交才有资格触发 maker 成交。迟到的旧成交在进入撮合前被过滤，避免提前消耗新挂单的队列。非公开限价簿成交单独计数。保护条件拒绝使用量超出原始逐笔成交量的回放。每份报告保留最后估值、资金费、报价、订单状态、模拟成交和代码摘要。 [Bybit 盘口](https://bybit-exchange.github.io/docs/v5/websocket/public/orderbook) · [Bybit 成交](https://bybit-exchange.github.io/docs/v5/websocket/public/trade) · [Nautilus 成交模型](https://nautilustrader.io/docs/latest/concepts/backtesting/trade-based-execution/)

## 公共行情与安装版回放

安装锁定的非 editable wheels 后，使用公开 ETHUSDT Testnet 逐笔行情。2026-11-26 21:53:06 至 21:53:34 UTC 的 28 秒归档有 16 个盘口记录和 7 条成交。使用 Bybit 公开合约规格、相同的 3,000 USDT 模拟资金和 50% 预算上限。该归档 SHA-256 为 `34b7abe0980888028edb69d67c87e9dd279510a2a1c9205dde5f4a5398330ceb`。

| 策略 | 模拟订单获确认 | 其中部分成交 | 模拟撤单 | 重跑轨迹 |
| --- | ---: | ---: | ---: | --- |
| 网格 | 3 | 0 | 3 | `7cf352dcd9961e49f259c90681f91a670ef17c0aa611544244a8e4b843797b96` |
| 做市 | 8 | 1 | 8 | `6915dc47c8f645c6280a610544a415544f8a46234697afbdae1ee38aae367382` |

两种策略各实际运行两次并比较完整报告，分别得到逐项一致的结果。网格全程零成交，做市只有表中的一笔部分成交。归档读取回传同一摘要，重复打开原路径采集被拒绝。Testnet 只用于采集公开行情，订单由离线引擎模拟。

## 验证命令

| 命令或验收 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q -x --tb=short`，选择挂单回放、公开流、旧的事件与 K 线回放、策略证据及定投集成测试 | 0 | 32 项通过。覆盖成交通道去重、归档精确读回、拒绝覆盖和断档、对手方成交量约束、队列部分成交、末尾撤单、网格退出与做市撤单确认。早期测试发现复用的绩效计算要求成交时点也有持仓估值，补齐原生事件的估值后测试通过。 |
| `python/.venv/bin/python` 运行跨资金费结算时刻的确定性网格探针 | 0 | 持仓 0.025、结算标记 100.5、费率 0.001 时扣除 0.0025125 USDT。缺少该时点的资金费记录时拒绝回放。 |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline` 后运行 `quant-engine-research passive-capture`、`passive-inspect` 和两种 `passive-replay` | 0 | 使用安装版 wheel，重复回放和归档完整性验证如上。早期轮包启动探针超时，扩大启动时限后取得公开盘口。一次最终版本探针已完成公开归档，但独立读取合约规格从上游返回传输错误，重试公开读取后通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects`、`pnpm exec nx graph --file` 和 `uv lock --project python --check --offline` | 0 | Nx 发现 9 个项目，图中执行包依赖策略包和数据包。Python 解析 102 个锁定包。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | 官方 DSH 0.2.2-rc.5 在临时 Profile 安装 1.4.6、升级至 1.4.7 试验归档、降级、拒绝无效 Bundle 后卸载。用户状态保持，生命周期探针无交易所请求。 |
| `uv sync --project python --locked --all-packages --all-groups --extra postgres --no-editable --offline` 后运行 CI 的 34 个 PostgreSQL 测试选择器 | 0 | PostgreSQL 17.12 上 42 项通过，产生 137 条依赖弃用警告，临时容器已清理。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`gitleaks git --redact=100 --no-banner --log-level error` | 0 | CycloneDX 清单含 234 个 npm 和 100 个 Python 组件，无本机文件 URL。Git 历史密钥扫描通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 全量 Python 回归通过 958 项，42 项按配置跳过且由独立 PostgreSQL 套件覆盖，产生 611 条依赖弃用警告。Bundle、SDK、OpenAPI、格式、类型、密钥和依赖扫描通过。依赖扫描跳过六个 editable 工作区包。 |
| `uv run --project python --locked quant-engine-research passive-replay-schema` 和 `pnpm security:secrets` | 0 | 文档所列命令通过，Schema 枚举包含 `grid` 和 `market_making`。 |

挂单回放已可用研究 CLI 运行。策略中心的数据发现、独立窗口比较和持久化待接入。签名 Testnet 验收、剩余高级策略、托管 CI 和远端发布仍待完成。
