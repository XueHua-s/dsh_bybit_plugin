# 定投与集成策略验收

策略中心收录 `dca@0.1.0` 和 `ensemble@0.1.0`。定投用每期固定 USDT 预算提交模拟买入，遇到部分成交或无成交时余款留在现金中，终点只估值。集成策略组合趋势强度、多周期动量与 Z 分数回归，方向按各成员的预设权重计算一致度。缺少必需信号时策略等待，方向分歧时回到空仓目标。研究和交易审批仍各有独立证据。定投用于离线研究。 [设计](../features/DESIGN_DCA_AND_ENSEMBLE.md) · [操作手册](../../docs/runbooks/strategy-research-approval.md#replay-historical-data)

## 公共 Testnet 回放

样本为 2026-11-10 19:00 UTC 至 2026-11-26 21:00 UTC 的 BTCUSDT USDT 永续行情，结束时刻不计入。使用 386 根已收盘小时 K 线、48 条已结算资金费率和 Bybit 公布的合约规格。两种策略共享 3,000 USDT 模拟起始资金、50% 资金分配、6 bps taker 手续费和同一套合成开盘深度。连续段覆盖 256 个小时决策时点。归档字节 SHA-256 为 `d056b8eea710995e058a83e6bd9ca7e348d50c427d73359385a35c8d58d90d6d`。 [Bybit K 线](https://bybit-exchange.github.io/docs/v5/market/kline) · [资金费率](https://bybit-exchange.github.io/docs/v5/market/history-fund-rate) · [合约规格](https://bybit-exchange.github.io/docs/v5/market/instrument)

| 连续回放 | 获得成交的模拟订单 | 其中部分成交 | 手续费（USDT） | 资金成本（USDT） |
| --- | ---: | ---: | ---: | ---: |
| DCA | 6 | 0 | 0.6964542 | -22.114066164297 |
| Ensemble | 39 | 19 | 5.48152626 | 1.40825803386 |

引擎使用 NautilusTrader 1.231.0。经编译后 DSH Host 的 `quant_compare_strategies` 运行后，两个 `quant_get_strategy_performance` 响应与比较结果逐项一致。重启临时引擎后，仅用读取接口从 SQLite 取回报告，归档标识、五个窗口和全部轨迹摘要仍逐项一致。两个进程均完成应用关闭并清理能力套接字。探针凭证解析器拒绝访问，Bybit 请求只有公开行情 GET。测试使用模拟资金。

- DCA 原生轨迹 SHA-256 为 `18a731a9bfcc236e28b87267269e2949af5d2411288b9a51412616bbf528affa`。
- Ensemble 原生轨迹 SHA-256 为 `a8cd3d03ea417cb7e4f38f861978f14c777e38793748357ed31d75d5bab760b8`。

## 验证命令

| 命令或验收 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q -x --tb=short`，选择策略族、原生历史回放、两种新增策略回放、策略注册、证据 API 与参数敏感性测试 | 0 | 69 项通过，1 项独立 Host 用例按配置跳过，产生 277 条依赖弃用警告。覆盖定投因果时点、错过一期和部分成交、费用和精度、资金费率、终点估值、禁止生成定投审批草稿、集成信号分歧及缺失数据、100% 一致阈值，和持久化报告。首次登记因 DCA 暖机下界违反既有注册契约而失败，修正为一个开盘观测后重跑通过。 |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline` 后，以 `quant-engine --strategy-dataset … --research-artifacts …` 和编译后 DSH Host 验收 | 0 | 使用安装版 Python 轮包。首次探针冷启动超时，放宽启动时限后读到两份结果。宿主会在完成优雅关闭后报告 SIGTERM，探针改为同时核对应用关闭状态和套接字清理，随后两轮启动完整通过。 |
| `uv sync --project python --locked --all-packages --all-groups --extra postgres --no-editable --offline` 后运行 CI 中 34 个 PostgreSQL 测试选择器 | 0 | 最终轮包在 PostgreSQL 17.12 上 42 项通过，产生 137 条依赖弃用警告，临时容器已清理。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | 官方 DSH 0.2.2-rc.5 在临时 Profile 安装 1.4.6、升级至测试归档 1.4.7、降级、拒绝无效 Bundle、卸载，并保留用户状态。验证了策略工具的 Host 加载。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline` | 0 | 重建 CycloneDX 清单并核对便携性，包含 234 个 npm 组件、100 个 Python 组件。Python 锁文件解析 102 个包。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 全量通过 951 项，42 项 PostgreSQL 测试按配置跳过，产生 599 条依赖弃用警告。Bundle、SDK、OpenAPI、密钥和依赖扫描通过，依赖扫描跳过六个 editable 工作区包。全量测试启动后，集成策略修复了自定义非均匀权重下的 100% 一致阈值，最终修复通过本表的 69 项定向测试、Pyright 和已安装轮包的公开回放复验。 |
| `gitleaks git --redact=100 --no-banner --log-level error && git diff --check` | 0 | 已提交历史密钥扫描与 diff 检查通过。 |

剩余高级策略、真实账户签名 Testnet 验收、托管 CI、提交及推送仍待完成。
