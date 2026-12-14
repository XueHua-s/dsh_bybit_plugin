# Testnet 市场状态与策略观望验收

2026-11-29。Testnet 选择器覆盖上涨、下跌、震荡、高波动、低波动、突破、市场压力和流动性异常。当前 K 线摘要、盘口时点和判定数字随原生计划保存。低波动和突破匹配已有评审链路中的显式标签。市场压力或流动性异常时受影响品种没有策略目标，现有敞口仍计入组合。已有计划缺少新证据对象时继续可读。 [需求](../features/DEFINE_TESTNET_MARKET_REGIMES.md) · [设计](../features/DESIGN_TESTNET_MARKET_REGIMES.md) · [操作手册](../../docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-plans)

实际公共 Testnet 在截止 2026-11-28 23:00 UTC 的 BTCUSDT 和 ETHUSDT 窗口分别返回 128 根已收盘小时 K 线。结合公开最优买卖价、合约最小限额和标记价格，BTCUSDT 判定为下跌，ETHUSDT 判定为震荡。盘口距离采样时刻分别为 1,464 和 1,494 毫秒。本探针使用无签名的公共 HTTP 读取。原生进程使用其既有的新鲜度校验。 [Bybit K 线](https://bybit-exchange.github.io/docs/v5/market/kline) · [公开盘口](https://bybit-exchange.github.io/docs/v5/market/orderbook) · [合约报价](https://bybit-exchange.github.io/docs/v5/market/tickers)

在隔离的 Testnet 原生模拟进程中，已经批准的 SMA 候选遇到 40 bps 盘口后返回 `abnormal_liquidity` 和 `regime_wide_spread`。`quant_select_strategy` 返回 `abstain`，`/api/v1/decisions` 保留观望原因。原生队列产生拒绝回执，订单表和策略选择投影均为零条新记录。SQLite 和 PostgreSQL 均通过。

DSH 工具的旧 Schema 单独维护市场状态和原因列表，遗漏了原生策略的冷却观望。此次把这两个字段统一到生成契约，并通过已编译 Host 的实际工具入口校验状态、原因和输出 Schema。

同一市场档案的策略矩阵完成 38 次小时回放。两个样本外窗口一共出现 3 次突破，低波动样本为 0，无法用这两个窗口核验新状态的策略表现。阈值采用固定的 Testnet 初始口径，未做跨品种校准。 [策略验证矩阵](STRATEGY_VALIDATION_MATRIX_2026-11-29.md)

另从公开 Testnet 对齐读取 BTCUSDT、ETHUSDT、SOLUSDT、XRPUSDT 各 768 根小时线，并按每个时点当时已收盘的最近 128 根分类。2,564 次分类中有 43 次突破、18 次由收盘跳变触发的市场压力、19 次高波动，低波动为 0。此探针统计状态覆盖，未回放收益，也未补造历史盘口。

| 命令或操作 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked --no-sync python` 调用 `BybitPaperMarket.instrument`、`sample` 和 `detect_regime` | 0 | 真实 BTC 与 ETH 公共 Testnet 行情探针完成，全程只读。 |
| `uv run --project python --locked --no-sync python` 调用 `closed_window_query`、`parse_closed_klines` 和 `detect_regime` | 0 | 4 个品种各 641 个可用时点，验证真实历史状态分布。 |
| `uv export --locked`、`uv build --all-packages --wheel` 与 `docker run --network none --read-only --user 65534:65534` | 0 / 0 / 0 | 装好的六个 wheel 在隔离 Linux 进程中重跑 38 份报告，逐字节匹配。 [构建记录](STRATEGY_VALIDATION_MATRIX_2026-11-29.md#命令与归档) |
| `pnpm exec nx run quant-engine:openapi --skip-nx-cache`、`pnpm sdk:generate` 与 `pnpm build` | 0 / 0 / 0 | 重新生成接口和 SDK。DSH 工具输出 Schema 复用生成后的状态和原因类型。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked --no-sync pytest -q --tb=short`，选择策略、原生计划、异常盘口、研究评审和内部模拟合约用例 | 0 | 最终 43 项通过，1 项 PostgreSQL 实例单独运行。首次测试误用请求 ID 参数，修正 HTTP 查询参数后通过。 |
| PostgreSQL 17 一次性容器运行 CI 的 38 个选择器，再使用编译 Host 复验异常和正常策略流程 | 0 / 0 | 全套 47 项通过，最终 Host 两项通过。首次因本机缺少 libpq 加载失败，用等版本的缓存驱动补齐独立测试环境后通过。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 在一次性 Profile 完成安装、升级、失败恢复、降级和卸载，保留模拟用户与 OAuth 状态。 |
| `pnpm --dir apps/dsh-plugin pack --pack-destination <目录>`、`check-bundle.ts --archive <归档>` 与解包后 `gitleaks dir --redact=100 --ignore-gitleaks-allow` | 0 / 0 / 0 | 归档 SHA-256 为 `e46e32d66b12e82e17d909f1c0e645fcf2551bef8ebcccf35ca17d59d6378974`。Bundle 声明、Host、Client 和 patch 均通过，扫描无凭据发现。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache` 与 `uv lock --project python --check --offline` | 0 / 0 / 0 | 生成 234 个 npm 和 107 个 Python 组件的 CycloneDX 清单。Python 锁定文件解析 109 个包。 |
| `gitleaks dir --redact=100 --ignore-gitleaks-allow` 与 `gitleaks git --redact=100 --ignore-gitleaks-allow --log-opts=--all` | 0 / 0 | 工作区和 37 个提交的历史扫描均无凭据发现。 |
| `git ls-files --cached --others --exclude-standard -z` 结合源码行数检查，`git diff --check`、`pnpm exec nx show projects --json` 和 `pnpm exec nx graph --file=<路径>` | 0 / 0 / 0 / 0 | 679 个手写源码及测试文件均至多 500 行。Nx 发现 9 个项目和 9 条内部依赖边。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 最终 Python 回归 1014 项通过，47 项 PostgreSQL 实例由隔离套件完成。构建、TS/Python 检查、OpenAPI、SDK、原生 Host 和依赖审计通过。测试报告包含 841 条第三方依赖弃用警告。 |

当前阶段验证本地实现、模拟订单边界和公开 Testnet 行情。已选 Bybit OAuth 子账户的真实签名订单与对账仍待准入通过。 [真实账户预检](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
