# §6 README 原文补证

日期 2026-12-03。实施与独立审查分开。

## Drift / Design

真实研究评估三次要求审定 Freqtrade 的 README.md。先前清单仅登记核心实现、许可与版本材料，不能满足仓库用途说明的精确文件请求。原清单及 104 份读取记录保留，不将已有核心摘要冒称 README。

本次只在相同 14 库、26 个固定提交的完整根树内查找 README，保留实际扩展名与大小写。对真实路径作匿名精确 GET，单独记录 UTC、HTTP、字节数、SHA-256 与 Git blob 一致性。README 是仓库用途材料，不代替许可证原文或源码，也不构成运行、交易授权或方法正确性的证明。不执行上游代码。

采用新唯一 revision 清单，原 104 份记录逐字段保持。每快照另列真实 README 路径与推荐入口，超过产品 128 KiB 读取上限的文件明确标注限制。不扩展到任意 URL 或未审定路径，错误扩展名只能提示真实登记路径。

## Build / Verify

原清单 SHA-256 为 `de0bd0daef74f628a6f80746d666e66f8f9ce9cf842d1eb29376a452f79fb6db`，保持原字节。新增 [readme-v2 完整派生清单](evidence/upstream-reviewed-manifest-2026-12-03-readme-v2.json)，SHA-256 为 `9a4915d1c858d26cff9d513a2f6fc8431e10c6e9bfc374619ec0c8051f1321be`。原 104 份 files 记录逐字段不变，新增 28 份读取记录，合计 132。首轮 summary 保留历史统计，新统计在 readme_appendix。Freqtrade 策略样例的 README 原先属于依赖材料，本次按 README 另行读取，两个角色的同路径摘要一致。

根树使用首轮已封存的 26 份完整响应，逐字核对原 response_sha256 与 truncated=false 后查找实际 blob 名称。README 精确 GET 请求开始时间为 `2026-12-03T08:38:03.747173Z–08:38:18.025955Z`，28 次均 HTTP 200，大小及 Git blob SHA-1 均匹配树内记录。每份文件另记 SHA-256、UTC、URL、大小与 128 KiB 上限状态。

| 真实命令 / 条件 | Exit | 结果 |
| --- | ---: | --- |
| `python3 collect_readmes.py`，匿名 urllib 精确 GET | 0 | 14 库、26 根树、28 份 README 全部成功 |
| `python3 finalize_readmes.py` | 0 | 新唯一 revision，104 旧记录逐字段保持 |
| `python3 validate_readmes.py`，全部原字节、根树、README 摘要与大小独立复算 | 0 | 旧清单未变、104 旧记录保全、26 完整根树、28 README 全部吻合 |
| 三份交付文件 `gitleaks dir --redact`、`git diff --check` | 各 0 | 脱敏扫描零发现 |

采集/封存脚本、完整原文与日志保留于隔离私有证据目录，不把第三方 README 正文复制入仓。复查者可对清单每份固定 URL 作匿名 GET，并独立计算 SHA-256。未安装或执行上游，未接触账户、Profile、凭据或交易。

## 从实际 README 观察到的仓库用途

下列是原文转述，不是性能、收益、部署或法律结论。全部快照的逐一 provenance 与用途行锚在新清单的 repository_purpose_observation。

| 仓库 | 同范围固定快照数 | README 用途观察与采用边界 |
| --- | ---: | --- |
| NautilusTrader | 3 | Rust/Python 多资产事件驱动交易引擎，连接研究、模拟与实时执行。旧文案强调一致性，2.x README 还明确列出现实执行差异，本次不验证一致性主张。实际运行仍锁定 1.231.0。 |
| pybit | 3 | Bybit 的 Python HTTP/WebSocket 连接器，也包含认证操作示例。连接器能力不代替执行授权。 |
| Hummingbot | 2 | 面向中心化/去中心化交易所的自动交易机器人框架。仍只参考其连接器与执行器生命周期。 |
| TradingAgents | 2 | 旧 README 是 Python 多角色金融研究框架。1.0.1 是终端金融研究应用，由主代理、工具、专家与 Markdown Skills 协作，不混用两代入口。 |
| RD-Agent | 1 | 数据研发代理提出假设、实现因子/模型、执行实验并依据反馈改进。只观察其方法，不执行生成或安装指令。 |
| Qlib | 2 | 带数据、模型和工作流的 AI 量化研究平台，覆盖监督学习与强化学习。开发分支的未发布变更不推及可选 0.9.7。 |
| Freqtrade / FreqAI | 3 | Python 加密货币交易机器人，含回测、绘图、资金管理、优化与自适应预测。README 的交易所支持清单不证明本项目已实盘验证。 |
| freqtrade-strategies | 1 | Freqtrade 策略示例与起点，要求自行回测和 Dry-run，不是可保证直接使用的收益策略。 |
| VectorBT | 2 | Python 数据分析、策略模拟、交易/费用/回撤查看及可视化。社区版与 PRO 区分，另有真实中文 README，附加许可条款仍以独立 LICENSE.md 为据。 |
| FinRL-Trading | 1 | README 名为 FinRL-X，以目标组合权重连接数据、策略、回测与券商执行。其生产及一致性主张未在本次复现。 |
| FinRL | 2 | 原金融强化学习库，定位教育、基准和研究原型，生产架构读者被引向 FinRL-X。 |
| FinRL-Meta | 2 | FinRL 生态的市场环境与基准层，用于开发、评估和比较强化学习代理。 |
| FinRL-Crypto | 1 | 加密货币强化学习过拟合研究，提供 Binance 导向的优化、验证和回测说明。上游盈利主张保持未复现。 |
| ElegantRL | 1 | 轻量模块化深度强化学习算法与并行训练框架，不等同于 Bybit 连接器。 |

## 路径建议与限制

26 个快照都真实包含 `README.md`，VectorBT 两个快照另包含 `README.zh-CN.md`。本轮没有 `.rst` 或大小写变体，错误路径只可提示清单中的真实名称，不能静默当作命中。所有文件为 4,588–44,277 字节，均在产品 131,072 字节读取上限内。产品既有 20,000 字符展示截断仍应诚实标识，不以原文可读取推定完整展示。

仓库用途问题可显式请求同快照 `README.md`，实现问题继续选择 core_source，许可问题继续使用同提交 license_or_notice。未传 path 的既有核心入口保持原义，不用 README 代替。README 的命令、外链和建议仍是不可信上游材料，不产生授权。

本实现只交付文档与原文取证清单。来源目录的产品扩编、模型实际调用及独立裁判由其他工作流记录，不能据本报告推定完成。
