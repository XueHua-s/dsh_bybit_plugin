# DSH 托管 Bybit 授权需求

依据原始需求第 4、14、18 节和用户选用 OAuth 的要求。SDD 验收保留现有文件方式，在安装了官方授权服务的 DSH Profile 提供新的托管方式。

| ID | 可执行验收 |
| --- | --- |
| AT-01 | 操作员从当前环境设置发起 OAuth 时，Host 注册的授权流程建立限时本机 PKCE 回调，用固定 Bybit 环境交换凭证。插件只提供已有子账户的选择。 |
| AT-02 | 回调 state、环境或选中账号与已确认列表不一致时，拒绝提交记录。取消、超时和 Host 卸载关闭未完成的回调。 |
| AT-03 | 选定子账户后，只由 DSH 凭证提供方保存版本化密钥对。浏览器状态只包含授权链接、公开账号标识和有限状态。日志和错误不携带密钥、令牌或不可信响应内容。 |
| AT-04 | Host 只读连接按请求解析当前环境托管的凭证。缺少托管记录时已有完整来源可继续运行。跨环境、损坏记录保持失败状态。 |
| AT-05 | 配置 API 使用 DSH 已认证连接，拒绝跨来源写入、无动作标记、未持有当前授权尝试标识的请求以及过大的输入。Bundle 卸载移除流程和临时监听，托管记录及已有交易相关状态由各自提供方保留。 |
| AT-06 | 已授权 Testnet AI 子账户可通过一次性本机交接完成原生启动器绑定。临时接收端绑定操作员预期 UID，双方验证新鲜挑战后才发送或接收凭证。跨环境、账户不符、过期、截断及重复请求失败。 |
| AT-07 | 交接仅创建新的权限受限启动器记录。浏览器只收到结果，旧记录保持原样。使用该记录的签名预检继续检查身份、资金、权限及品种；启动仍沿用独立的指令、审批和私有凭证管道。 |
| AT-08 | 签名预检以固定读取结束后的本机时钟判断资料时效和凭证有效期。读取历时超限、时钟倒退和真正过期或超前的资料仍拒绝。 |
| AT-09 | Testnet 设置核对权限时，Host 以同一份当前授权查询密钥信息和统一账户的可用余额，并显示有限的 IP、合约委托、其它权限和余额状态。余额字段缺失或读取失败时显示未知。响应只包含投影，现有原生预检决定账户准入。 |
| AT-10 | Agent 调用旧账户工具的任一视图时，Host 仅返回各视图 Schema 允许的经校验字段。密钥视图返回账户类型、访问模式、白名单状态、权限和期限。密钥材料、后缀、账户标识、地址和交易所自由文本排除在工具输出及错误中。上游错误以固定失败类型和可验证的数字代码表示。 |
| AT-11 | 用户完成 Testnet OAuth 后，设置使用当前子账户自动检查权限。设置及双语 README 标明独立引擎交接用途，设置默认折叠交接表单。 |

TypeScript 单元测试覆盖以上边界，使用真实 DSH 的一次性官方安装流程检查 Host 入口和资源生命周期。全仓验证使用项目的 `pnpm run check`，并运行 `git diff --check`。连接资金和权限继续由独立预检验证。

使用真实 Python 启动器与编译后的 Host 验证双方协议、已有凭证记录不被覆盖及接收端清理。使用合成交易所响应通过正常签名预检路径，并验证不合规权限仍被拒绝。

## 2026-11-30 接入验收

| ID | 可执行验收 |
| --- | --- |
| AT-12 | 打开 Testnet 设置或成功选定 OAuth 子账户时，设置自动查询密钥权限和可用余额。关闭设置或更换授权时取消旧读取。复查仍可由用户触发。 |
| AT-13 | 可用余额和待修正的权限显示在连接区域。技术权限及 IP 状态可在详情中查看。缺失或畸形信息保留为未知。 |
| AT-14 | Testnet 非主账号在读取及合约下单权限合规时，空 IP 白名单可通过只读预检及保护操作的密钥检查。身份、密钥有效期、资金、品种、风控及订单授权仍按原有入口校验。默认拒绝带划转、提现或未知权限的密钥。 |
| AT-15 | 构建原生 Testnet 节点时，行情和品种目录客户端使用显式匿名配置。独立执行客户端固定 Testnet 和 Linear。公开接口、私有读流和订单流只能调用各自允许的操作。运行包中检查未列出的 SDK 方法、借款、偿还、账户模式及杠杆变更在调用第三方 SDK 之前被拒绝。 |
| AT-16 | 用户明确批准后，可信启动器可在当前一次验收中接受已绑定子账户的 Testnet OAuth 固定范围。授权与凭证的环境、资料标识和预期 UID 经私有管道传递。签名范围超出已审核权限、主账户、缺少有效从属身份、另一 UID、过期、只读和任意提现权限仍拒绝。普通密钥、Demo、Mainnet 和自动策略委托无法借此准入。 |
| AT-17 | 从同一 Testnet OAuth 完成实际保护预检，以已批准的有限价小额订单通过 Nautilus 下单。使用同一账本核对原订单、成交、签名持仓和保护状态，单独为本次产生的测试仓位生成有界退出指令。用停启复查证明原请求不会重发。 |

## 2026-12-09 OAuth 交付路径漂移

官方 Bybit Agent Connect 文档说明无本机回调时，授权成功页可显示短期访问令牌。现有托管流程只等待 PKCE 回调，因此在该交付路径下会停在授权页。此处补齐同一授权尝试内的受保护 `secret` 输入，交换完成后只保留用户明确选择的 AI 子账户凭证。主网独立所有者增加本机一次性交接，复用签名预检已经支持的加密记录格式。

| ID | 可执行验收 |
| --- | --- |
| AT-18 | When Bybit completes authorization without a local callback, the Host shall expose a masked one-time token prompt with the original consent link and shall exchange the in-memory token through `/oauth/v1/resource/restrict/ai_accounts`. |
| AT-19 | If the token is invalid, oversized, submitted for another attempt, or the attempt expires, then the Host shall reject it without persisting it or exposing it in a response, log, error, or credential record. |
| AT-20 | When the PKCE callback wins the same attempt, the Host shall withdraw the token prompt and continue the existing callback exchange without changing the stored credential contract. |
| AT-21 | When the Mainnet operator starts a local link for an independently verified UID and confirms it in DSH Settings, the launcher shall create an encrypted live credential source for the existing signed preflight. |
| AT-22 | If the environment, UID, offer code or destination record differs from the expected state, then the link shall fail without replacing an existing credential. Testnet links shall continue to work with the existing proof domain. |
| AT-23 | When the terminal OAuth `start` command opens a callback listener, it shall report success after the matching callback is durably saved and exit nonzero on refusal or timeout. |
| AT-24 | When the operator supplies an existing retired Mainnet credential record for comparison, the launcher shall refuse to sign with the same API key, including when consent returns a different token. Both preflight and protected startup shall compare locally before launching. A different signing key shall continue through the existing account, permission and protection checks. |
