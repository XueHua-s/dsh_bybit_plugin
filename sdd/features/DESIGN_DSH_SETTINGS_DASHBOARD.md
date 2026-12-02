# DSH 设置页

§18 要求可以查看 API 连接、账户环境、API 权限、策略参数、交易标的、风控配置和自动化程度。现有系统状态只提供部分运行信息，API Key 权限工具还返回身份字段与 Key 后缀，不能直接作为设置页响应。策略中心、观察列表与风控页已有各自的配置来源。 [定义](DEFINE_BYBIT_AI_QUANT.md)

- 设置页通过 DSH 当前登录连接读取受限摘要。Host 只投影已生效的环境、默认标的和市场、已保存观察范围、分析周期、回测费率、模拟限额和当前调度状态。策略版本参数继续由策略中心读取，原生风控参数继续由风控页读取。
- API 权限检查仅由按钮触发，按当前 DSH Profile 调用 `GET /v5/user/query-api`。断开连接时取消查询，浏览器请求仅接受固定路径和枚举。只显示经校验的只读模式及固定枚举的交易权限。凭证、Key 后缀、账户 ID、IP、备注和交易所原始消息留在边界内。权限证据与原生执行授权独立。 [Bybit API Key 文档](https://bybit-exchange.github.io/docs/v5/user/apikey-info)
- 使用既有 DSH 凭证解析和 Bybit 签名客户端，Home/Profile 配置及原生进程设置由其原有控制面管理。设置页不取得数据库迁移、交易或配置文件写权限。

验收覆盖无需凭证的初次打开、通过按钮读取受限权限、无凭证与畸形响应、当前环境隔离、设置和其他面板的来源一致，以及打包后的 Web Client。测试使用 Mock 和 Testnet。

## Testnet OAuth 只读诊断

实际 Testnet 预检已识别 IP、权限与余额三个账户条件。早期设置页的投影只包含访问模式与权限名，操作员无法从该页确认 IP 绑定或统一账户可用余额。沿用按钮和已认证的固定 GET 路由。当前环境为 Testnet 时，一次检查只解析一次当前凭证，在同一份内存凭证下先查询 `/v5/user/query-api`，再读取统一账户余额。若授权在两次读取之间更新，仍以本次检查捕获的凭证计算结果。其他现有签名调用继续通过相同的传输和指标入口。 [Bybit API Key 文档](https://bybit-exchange.github.io/docs/v5/user/apikey-info) · [统一账户余额字段](https://bybit-exchange.github.io/docs/v5/account/wallet-balance)

Host 把 IP 字段映射为已绑定、未绑定或未知。合约委托来自返回的合约 `Order` 权限，其它活跃权限仅记录是否报告。可用余额取 Bybit 的 `totalAvailableBalance`，只公开正、非正或不可用。空字段、不可确认的形状和余额读取失败均保留为未知。两边各自设置请求时限，关闭或切换设置时原有取消和环境校验仍适用。密钥内容、IP、余额数值、账号标识与上游正文不进入这条设置响应。原生预检继续检查账户、品种、保证金计价和风控准入。

| 文件 | 职责 |
| --- | --- |
| `lib/bybit.ts`、`lib/bybit-read-account.ts` | 为权限检查捕获一次签名凭证，同一账户边界负责密钥和余额字段投影。 |
| `host-settings-panel.ts`、`settings-panel-contract.ts` | 由 Host 固定 Testnet 范围并返回有限的诊断状态。 |
| `client-settings.ts`、`client-settings-strings.ts` | 在已有连接区域用中英文呈现状态。 |
| `test/bybit-read-tools.ts`、`test/oauth-managed.ts`、`test/client-settings.ts` | 覆盖凭证一致、空或无效字段、环境隔离、浏览器投影及现有鉴权流程。 |
| 双语 README、Testnet 运行手册、验收报告 | 记录实际签名检查及整体待验收项。 |
