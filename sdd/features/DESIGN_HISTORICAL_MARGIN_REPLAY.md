# 研究回放的保证金模型设计

保留现有默认回放和已封存的哈希。新增独立研究场景命令，沿用已验证的历史数据、信号时序和 Nautilus 执行。输入另行绑定标记价格序列、当前风险档位快照、其观测时间、档位上限、维持保证金比例、扣减金额以及杠杆上限。研究报告保留两份输入摘要及明确的单合约全仓 USDT 假设。 [Bybit 标记价格](https://bybit-exchange.github.io/docs/v5/market/mark-kline) · [Bybit 风险限额](https://bybit-exchange.github.io/docs/v5/market/risk-limit)

标记价格确定权益和持仓名义额。按命中档位计算名义额乘维持保证金比例，再扣减档位金额并加估算平仓费用。在已观测时点触及阈值后，原生仅减仓订单使用该次盘口和深度，后续时点继续处理未成交余量。归档快照固定同一组档位用于可复现试验，报告仅覆盖该场景的标记价格观测时点。 [Bybit 维持保证金](https://www.bybit.com/en/help-center/article/Maintenance-Margin-USDT-Contract) · [Bybit 强平规则](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process)

可复用研究核心在 `quant-execution`。研究 CLI 负责输入配对与报告。委托继续通过现有模拟限价和数量规则。使用无网络的 wheel 运行验证多空、触发后的部分成交和残余风险，并重复基准回放以检查摘要一致性。

`quant-engine-margin-replay` 的 `capture` 子命令取得公开证据，`replay` 子命令使用原生策略信号和成交路径生成对照报告。BTCUSDT 的真实 Testnet 归档覆盖 386 个已收盘标记及 35 档当前风险限额。同一 SMA 连续窗口比较了 1 倍和 5 倍，各运行两次均得到相同回执。实际归档窗口未触发强平，合成多空、无深度、部分成交与存留头寸分支由单独原生测试覆盖。
