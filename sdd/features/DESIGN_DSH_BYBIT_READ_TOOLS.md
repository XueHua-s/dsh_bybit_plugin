# DSH Bybit 只读工具

依据 §17 与 AT-027。现有 `bybit_market`、`bybit_account`、`bybit_instruments` 提供通用入口，原需求指定的六个名称及各自的参数、返回值与权限契约尚未注册。继续支持现有入口及其参数。

- 六个工具在 Host 注册。输入拒绝未知字段、错误类型和不适用的选项。公开工具不解析凭证，签名工具只使用 Host 按当前环境解析的凭证。所有调用均为固定的 V5 GET，信号传给 HTTP 客户端。签名连接仅证明账户信息读取成功。
- 公开工具显式报告行情来源。Testnet 配置使用公开 Testnet，Demo 与 Live 配置使用公开主网行情。账户读取报告实际的签名环境。工具参数不能更改目标主机。
- 账户读取采用现行 V5 文档的 UNIFIED 余额接口。仓位及开放订单保留交易所下一页游标。现货订单支持直接查看全市场的第一页。合约目录支持游标，现货目录遵循 V5 的无游标规则，超过输出上限时标明截断，可按交易对或基础币筛选。
- 严格响应解析只投影明确字段。保留价格和数量的十进制字符串，文档允许的空值以 null 表示。校验交易分类、对象形状、签名查询范围与状态。错误只返回固定代码和可用的数字 retCode。
- 独立的 V5 读取模块封装交易所协议。现有 BybitClient 提供签名与传输，工具注册负责应用权限范围及参数，统一的封闭输出 Schema 用于 SDK 发现与渲染。这样各工具无需知道 URI、签名细节或交易所任意字段。
- 验证覆盖真实 Bundle 注册、升级、自动恢复与卸载，公开 Testnet 行情以及 Mock 签名请求、响应拒绝和分页。

参考 [Bybit 账户信息](https://bybit-exchange.github.io/docs/v5/account/account-info)、[钱包余额](https://bybit-exchange.github.io/docs/v5/account/wallet-balance)、[合约仓位](https://bybit-exchange.github.io/docs/v5/position)、[开放订单](https://bybit-exchange.github.io/docs/v5/order/open-order)、[交易品种](https://bybit-exchange.github.io/docs/v5/market/instrument)。
