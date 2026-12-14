# 初始策略库验证矩阵

按原始需求第 7 节复核仓库中的策略实现与研究证据。对同一时段的两份公开 Testnet 小时归档运行当前注册表的全部 19 个小时策略。将其余策略关联至原始盘口、逐笔成交、配对和模型验收。 [产品验收标准](../features/DEFINE_BYBIT_AI_QUANT.md)

## 公共小时数据对比

两份归档分别包含 BTCUSDT 和 ETHUSDT 的 386 根连续小时 K 线、已结算资金费和各自的合约规则。样本外时段为 2026-11-15 04:00 至 11-17 20:00 UTC，右端为最终标记开盘价。每个策略另有 64 小时开发窗口、两个 64 小时滚动窗口和 256 小时连续回放。相同品种使用同样的数据哈希和成本哈希。费用模型包括 6 bps 吃单手续费、3 bps 半价差、1 bps 滑点、1 bps 市场冲击、资金费和有限深度。以下成交均由 NautilusTrader 1.231.0 模拟。 [归档与回放说明](../../docs/runbooks/strategy-research-approval.md#replay-historical-data)

这些结果适用于两个指定标的。在目录中保留完整入组记录的前向比较，使用随后增加的封存研究入口。 [多标的研究用法](../../docs/runbooks/strategy-research-approval.md#compare-a-frozen-instrument-cohort)

| 策略版本 0.1.0 | BTC 成交订单 | BTC 净收益 | BTC 最大回撤 | BTC 正收益窗 | ETH 成交订单 | ETH 净收益 | ETH 最大回撤 | ETH 正收益窗 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `sma_cross` | 47 | −0.024% | 0.318% | 1/2 | 61 | −1.259% | 1.295% | 0/2 |
| `ema_cross` | 15 | +0.192% | 0.318% | 1/2 | 60 | −1.221% | 1.257% | 0/2 |
| `donchian_breakout` | 5 | −0.014% | 0.014% | 0/2 | 4 | −0.061% | 0.071% | 0/2 |
| `adx_trend` | 39 | −0.396% | 0.460% | 1/2 | 61 | −0.191% | 0.751% | 0/2 |
| `ts_momentum` | 55 | −0.334% | 0.472% | 1/2 | 63 | −1.152% | 1.188% | 0/2 |
| `bollinger_reversion` | 8 | −0.013% | 0.014% | 1/2 | 10 | +0.160% | 0.049% | 0/2 |
| `zscore_reversion` | 36 | −0.197% | 0.199% | 1/2 | 26 | +0.159% | 0.147% | 1/2 |
| `rsi_reversion` | 21 | +0.034% | 0.059% | 1/2 | 2 | +0.003% | 0.002% | 1/2 |
| `atr_breakout` | 13 | −0.044% | 0.044% | 0/2 | 10 | −0.000% | 0.023% | 1/2 |
| `funding_carry` | 50 | −0.505% | 0.545% | 1/2 | 0 | 0.000% | 0.000% | 1/2 |
| `alpha158_subset` | 57 | −0.096% | 0.119% | 1/2 | 61 | −0.299% | 0.373% | 0/2 |
| `trend_strength` | 17 | −0.146% | 0.181% | 0/2 | 14 | −0.084% | 0.102% | 0/2 |
| `rate_of_change` | 49 | −0.161% | 0.309% | 0/2 | 63 | −0.546% | 0.777% | 0/2 |
| `multi_timeframe_momentum` | 45 | −0.201% | 0.360% | 1/2 | 44 | −0.233% | 0.713% | 0/2 |
| `statistical_mean_reversion` | 2 | −0.003% | 0.004% | 1/2 | 0 | 0.000% | 0.000% | 0/2 |
| `volatility_expansion` | 23 | −0.017% | 0.075% | 1/2 | 16 | −0.264% | 0.393% | 1/2 |
| `volatility_regime` | 34 | −0.146% | 0.157% | 0/2 | 55 | −0.725% | 0.778% | 1/2 |
| `dca` | 6 | −0.173% | 0.201% | 1/2 | 6 | −0.226% | 0.519% | 1/2 |
| `ensemble` | 12 | −0.076% | 0.111% | 0/2 | 2 | −0.011% | 0.011% | 0/2 |

表中正收益窗统计净收益大于零的滚动窗口数。其余数字来自样本外窗口。所有 BTC 策略和 17 个 ETH 策略有样本外成交，滚动窗口均为正收益的策略数在两个品种上都为零。

每个样本外时点仅用当时已收盘的小时数据计算市场状态。BTC 有 24 次下跌、4 次上涨、35 次震荡和 1 次突破，ETH 有 10 次下跌、16 次上涨、36 次震荡和 2 次突破。两份样本均无低波动标签。小时归档缺少当时的盘口与标记价同步观测。

## 特定数据策略

| 策略 | 原生研究证据 | 上线前的复核 |
| --- | --- | --- |
| `funding_basis` | 公开 BTC 短窗口连续段 7 笔模拟成交 | 更长的资金费结算窗口 |
| `open_interest_momentum` | 同一窗口 0 笔 | 覆盖持仓量实质变化的样本 |
| `liquidation_imbalance` | 同一窗口 0 笔，期间无可用强平信号 | 包含强平事件的独立归档 |
| `order_book_imbalance` | 同一窗口 2 笔 | 更多独立时段及深度条件 |
| `volume_profile` | 同一窗口 8 笔 | 更多独立时段及逐笔样本 |
| `grid` | 公开 ETH 盘口及逐笔归档 0 笔 | 覆盖实际触发入队的归档 |
| `market_making` | 同一 ETH 归档 4 笔 | 队列、部分成交及库存覆盖 |
| `statistical_arbitrage` | 真实 BTC/ETH 配对在既定检验下未通过，0 笔。合成双腿回放有 28 笔 | 有资格的独立市场配对和前向验证 |
| 机器学习预测 | 冻结 Ridge 模型与基线比较，定期复核在后续窗口触发退化 | 用后续样本核验新版本后独立评审 |
| 强化学习 | 表格 Double Q-learning 的公共历史样本外落后于两个基线 | 新的冻结窗口和前向模拟 |

盘口和逐笔数据来自既有隔离研究验收。 [市场事件验收](BUILD_REPORT_VENUE_ARCHIVE_REPLAY.md) · [网格与做市验收](BUILD_REPORT_PASSIVE_STRATEGY_CENTER.md) · [配对验收](BUILD_REPORT_STATISTICAL_ARBITRAGE.md) · [机器学习复核](BUILD_REPORT_FROZEN_MODEL_REVIEW.md) · [强化学习验收](BUILD_REPORT_OFFLINE_REINFORCEMENT_LEARNING.md)

## 命令与归档

用 `uv run --project python --locked --no-sync python` 调用 `BybitPaperMarket.history` 采集与原 BTC 归档对齐的公开 ETH 小时数据。随后调用 `quant-engine-research replay --input <归档> --strategy-id <版本对应的策略 ID>`，共 38 次，退出码均为 0。完整窗口、成交、成本和原生轨迹留在验收目录。本轮没有生成策略审批。 [Bybit K 线](https://bybit-exchange.github.io/docs/v5/market/kline)

用 `uv export --locked --offline --no-dev --no-emit-workspace` 与 `uv build --all-packages --wheel` 生成锁定的 Linux 安装输入。固定摘要镜像按哈希安装，保留 uv 已锁定的 `fsspec` 覆盖。第一次构建让 pip 重新求解，引发 Nautilus 的版本元数据冲突，退出 1。按锁文件完整安装后，使用 `docker run --network none --read-only --user 65534:65534` 重新执行 38 次，退出 0。每份完整报告都与宿主结果逐字节一致。

| 品种 | 归档 SHA-256 | 回放数据 SHA-256 |
| --- | --- | --- |
| BTCUSDT | `1314958a1927862defdf5d5af2127b0914d4ddae12f6111d150b86a5e995370a` | `a14565eba844f76419034090154177c99038b083406eea1a5062d9d596c3f021` |
| ETHUSDT | `e20e270d72424723b1e7f4699e1763594dfa4fced555b8e9ee2a84ed095ec8c3` | `1710ea1c6d1a486a858f511e81b8cd3689baa30a587f6b12180dcd37681ab4b9` |
