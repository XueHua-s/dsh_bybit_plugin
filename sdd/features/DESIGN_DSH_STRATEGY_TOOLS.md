# DSH 策略工具

§17 指定六个策略入口。现有 TypeScript `quant_backtest` 运行轻量版回测。Python 已拥有统一注册表、审阅后的 Testnet 策略选择和 Nautilus 事件回放。六个正式工具缺失，直接将轻量回测改名会丢失已实现的原生证据。

## 契约和数据流

- `quant_list_strategies` 与 `quant_get_strategy_details` 读取 Python 内置策略注册表的精确版本和完整配置、来源及风险元数据。目录也返回已配置的回放数据版本。
- `quant_run_backtest` 与 `quant_compare_strategies` 调用本地 Python 研究服务，以明确的数据版本和策略版本运行既有 Nautilus 回放。服务启动时按运维显式提供的文件读取并验证闭合的一小时 K 线、结算资金费率、合约规则、成本和时间切分。工具仅传版本标识，不能指定文件路径或输入代码。
- 对比使用同一份不可变输入和相同时间窗。每个结果提供来源、数据及成本摘要、实现、默认配置及指标代码摘要和分窗口指标。保留归档假设摘要，也保留各回放窗口和成交轨迹摘要。全部候选完成才更新缓存。每个服务进程只允许一个回放请求，最多四个候选。历史结果不授予部署资格。
- `quant_get_strategy_performance` 按归档和精确版本读取本服务进程已经完成的回放指标，重启后可使用同一归档重放。长期批准记录继续由既有研究证据账本管理。
- `quant_select_strategy` 通过官方 Host 配置的 Testnet 观察权限调用现有规划器，从已批准策略和已审阅证据中返回指定交易对的选型结果或弃权原因。工具只投影选型依据。没有原生服务、账户证据或批准时按现有边界返回错误或弃权。
- 保留原有轻量工具行为。本增量不引入 Python 之外的第二个原生回放实现。SDK 从 OpenAPI 生成 DTO，校验响应的请求关联和回放窗口。Host 通过 SDK 固定环回地址访问服务，登记封闭 Schema 并传递取消信号。新增的 POST 仅运行离线研究。

## 文件与验证

| 层 | 文件 |
| --- | --- |
| 研究服务 | `research_strategy_api.py`、`research_strategy_models.py`、`research_files.py`、`api.py`、`bootstrap.py`、`research_cli.py` |
| SDK | `contracts/openapi/quant-engine.v1.json`、`packages/ts/quant-api-client/src/{index,strategy,validation}.ts` 及生成文件 |
| Host | `apps/dsh-plugin/src/{index,host-tools-strategies}.ts`、`lib/engine.ts`、`lib/strategy-tool-schema.ts`、Bundle 官方探针 |
| 验证 | `test_research_history.py`、`test_service.py`、`strategy-research-process.ts`、`testnet-observation-process.ts`、已归档 Testnet 数据的 Nautilus 复验与实际 Bundle 生命周期 |
| 用户文档 | 中英文 README 与策略研究 Skill |

验证覆盖策略范围、版本不匹配、重复候选、无数据、缺少历史结果、请求大小、相同归档的分窗口一致性、真实 Native 回放以及受权限保护的选择。
