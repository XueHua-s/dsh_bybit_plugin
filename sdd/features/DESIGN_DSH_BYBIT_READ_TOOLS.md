# DSH Bybit 只读工具

依据 §17 与 AT-027。现有 `bybit_market`、`bybit_account`、`bybit_instruments` 提供通用入口，原需求指定的六个名称及各自的参数、返回值与权限契约尚未注册。继续支持现有入口及其参数。

- 六个工具在 Host 注册。输入拒绝未知字段、错误类型和不适用的选项。公开工具不解析凭证，签名工具只使用 Host 按当前环境解析的凭证。所有调用均为固定的 V5 GET，信号传给 HTTP 客户端。签名连接仅证明账户信息读取成功。
- 公开工具显式报告行情来源。Testnet 配置使用公开 Testnet，Demo 与 Live 配置使用公开主网行情。账户读取报告实际的签名环境。工具参数不能更改目标主机。
- 账户读取采用现行 V5 文档的 UNIFIED 余额接口。仓位及开放订单保留交易所下一页游标。现货订单支持直接查看全市场的第一页。合约目录支持游标，现货目录遵循 V5 的无游标规则，超过输出上限时标明截断，可按交易对或基础币筛选。
- 严格响应解析只投影明确字段。保留价格和数量的十进制字符串，文档允许的空值以 null 表示。校验交易分类、对象形状、签名查询范围与状态。错误只返回固定代码和可用的数字 retCode。
- 独立的 V5 读取模块封装交易所协议。现有 BybitClient 提供签名与传输，工具注册负责应用权限范围及参数，统一的封闭输出 Schema 用于 SDK 发现与渲染。这样各工具无需知道 URI、签名细节或交易所任意字段。
- 验证覆盖真实 Bundle 注册、升级、自动恢复与卸载，公开 Testnet 行情以及 Mock 签名请求、响应拒绝和分页。

参考 [Bybit 账户信息](https://bybit-exchange.github.io/docs/v5/account/account-info)、[钱包余额](https://bybit-exchange.github.io/docs/v5/account/wallet-balance)、[合约仓位](https://bybit-exchange.github.io/docs/v5/position)、[开放订单](https://bybit-exchange.github.io/docs/v5/order/open-order)、[交易品种](https://bybit-exchange.github.io/docs/v5/market/instrument)。

## 兼容账户工具和签名错误边界

源代码复核发现 `bybit_account` 的旧密钥视图还会向模型返回密钥后缀、自由文本备注、账户数字标识、IP 地址和原始权限。REST 传输错误也使用了交易所与底层 HTTP 的原文。这里应用 `sdd-seguranca` 的错误信息与外部内容要求。签名头只用于固定 Host 发起的请求。工具结果只采用受校验的数值、标识和固定枚举。错误保留操作信息与整数响应码，交易所自由文本、底层异常及外部响应片段在传输边界丢弃。 [Bybit 密钥元数据](https://bybit-exchange.github.io/docs/v5/user/apikey-info) · [V5 信封](https://bybit-exchange.github.io/docs/v5/guide#common-response-parameters)

兼容工具继续接受 `balance`、`positions`、`orders` 和 `key`。复用现代签名账户读取的字段验证、调用级错误转换和封闭输出 Schema。余额继续支持本地工具既有的账户类型回退。老接口保留余额与仓位数量的数字格式，缺少账户总额用 `null` 表示。订单与仓位仍返回首个符合范围的页面。现货订单按 V5 支持的过滤条件读取，仓位使用合约类别。密钥视图从 Bybit 的主账户标记判断账户类型，从受支持的权限组投影权限，从受限的日期格式读取到期时刻。该投影用于观察，交易准入由原生预检负责。

| 文件 | 职责 |
| --- | --- |
| `lib/bybit-transport.ts`、`lib/bybit-error.ts` | 在传输边界收束凭证相关错误，校验 V5 信封、成功结果和数字代码。 |
| `lib/bybit.ts`、`lib/bybit-{types,read-account,read-schema}.ts` | 复用私有账户读取和字段安全投影，约束兼容响应。 |
| `host-tools-account.ts`、`host-tools-bybit-read.ts` | 将旧账户工具接入签名读取的共同错误与注册逻辑。 |
| `test/bybit-account-boundary.ts`、`test/trade-cutover.ts`、插件测试命令与官方生命周期探针 | 验证签名安全投影、兼容调用和错误信息隔离。 |
| 双语 README、验收报告和最终审计 | 交付操作约定与安装版证据。 |
