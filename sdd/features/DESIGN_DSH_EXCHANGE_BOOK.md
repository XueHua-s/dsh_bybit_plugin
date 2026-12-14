# DSH 交易所账簿

原始需求 §18 Overview / Trading 及 AT-016、AT-028、AT-032 要求在插件 UI 中显示真实账户与交易证据。当前图表和模拟盈亏能呈现，Mainnet 状态卡只报告运行与保护。两个交易所所有者已有只读签名账簿，但浏览器没有接入口，钱包展示值、交易所限价、止盈止损及成交历史未投影到该界面。

## 设计决策

- 在已认证 DSH Host 的同源查询增加 `view=trading-book`。由 Profile 选择 Mainnet 或 Testnet 所有者，SDK 验证对应的 loopback 会话及环境。浏览器只发手动刷新，带 `no-store` 与取消控制，签名及本地 Capability 始终在 Host 内。Demo 和失效的所有者显示明确状态。图表过滤器不参与查询。
- 显示签名 UTA 总权益（USD）及独立 USDT 钱包余额、可用交易保证金、累计已实现盈亏及未实现盈亏。继续使用既有 `equity_usdt` 风控额度语义。新增可观测字段缺失时返回 `null`。从最新已对账持仓及挂单投影已提供的止盈止损和限价。REST 的展示补充不改变私有 WebSocket 事件身份。
- 从同账户、同环境的完整历史对账中取最近一天已保留的受管订单成交，按交易所订单与成交 ID 去重。查询限最近 512 份含成交快照与最新 25 笔成交，当前快照版本冻结历史上界，重启保留既有证据。UI 明示时间范围和来源。原始签名参数、原始事件报告及凭证均不进入响应。
- 布局作为现有 DSH 面板组件。保留独立的市场展示和模拟区域。复用只读运行状态的请求、超时、过期和卸载处理。货币值保留十进制字符串。将风控和交易权限留在所有者及既有工具界面。

| 层 | 预计修改 |
| --- | --- |
| Bybit 报告和账簿 | `bybit_wallet.py`、`bybit_report_reader.py`、`bybit_reconciliation.py`、`trading_observation.py` |
| 历史读取和观察 | `reconciliation_store.py`、`reconciliation_history.py`、`bybit_session.py`、`bybit_status_server.py`、`bybit_mainnet_owner.py` |
| API 与 SDK | Testnet / Mainnet / Paper OpenAPI、生成 typings / validators，沿用当前 `book()` |
| DSH Host 与 Client | `host-panel.ts`、`client-observation.ts`、`client-mainnet.ts`、`client-exchange-book.ts`、面板和字典 |
| 验证与说明 | 对账 / 观察进程、Client、临时 Profile 生命周期、双语 README、Build Report |

Verify Gate 沿用 `pnpm run verify` 和真实 Python / OpenAPI / 流程验证。签名夹具覆盖字段缺失、订单身份和历史窗口，Client 验证拒绝混用环境及数据过期。真实交易所私有账户、交易所全部历史、其他 §18 页面和正式发布仍须分别验收。无新 LLM 提示或数据库迁移。

[Bybit 钱包字段](https://bybit-exchange.github.io/docs/v5/account/wallet-balance) · [Bybit 成交历史](https://bybit-exchange.github.io/docs/v5/order/execution)
