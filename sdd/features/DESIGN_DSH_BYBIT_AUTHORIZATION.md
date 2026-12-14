# DSH 托管 Bybit 授权设计

本机运行 DSH `0.2.2-rc.5`。上游标记解析为 `9c2670d3bce5275e0d1610272958121af87787bb`。该版本的 `authorization.registerFlow`、`authorization.begin`、会话 `commit` 及凭证提供方 `readRecord` 构成唯一托管写入面。使用有明确插件所有权的环境记录。Bybit OAuth API 只与选定的固定环境通信。 [DSH 凭证契约](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/subsystems/credentials.md) · [Bybit OAuth](https://www.bybit.com/en/learn/ai-subaccount/agent-connect)

| 组件 | 职责 |
| --- | --- |
| `lib/bybit-oauth-protocol.ts` 与 `lib/bybit-oauth.ts` | 集中 Bybit PKCE 环境、回调和有限响应解析。旧 CLI 的文件步骤继续可用。 |
| `lib/bybit-managed-authorization.ts` | 注册并取消 DSH 授权，从回调获取令牌后列出已有子账户。经显式选择及服务端身份校验后写入单条版本化授权记录。OAuth 临时令牌仅在本次 Host 尝试内使用。 |
| `host-runtime.ts`、`host-panel.ts` 与 `index.ts` | 托管记录查询供 Host 内部消费并更新连接状态。记录缺席时沿用既有来源。 |
| `host-bybit-oauth-panel.ts`、`bybit-oauth-panel-contract.ts` 与设置面板 Client | 使用 DSH 已认证连接读取状态及执行同源授权操作。无请求体的读取走缓冲路由，带 JSON 请求体的操作走限长流式路由。每个 Host 只持有一个带时限的授权尝试。令牌与密钥不进入浏览器。 |
| OAuth、设置、Bundle 测试和操作文档 | 验证回调、身份绑定、凭证读取和卸载边界。 |

托管记录以环境为单位，同一 DSH Home 的相同环境共享这份显式选择。Demo 沿用独立凭证来源。授权不会触发账户创建、资金划转、订单写入、数据库迁移或原生所有者进程启动。

## 托管授权交接给原生启动器

同一台机器的操作员执行 `quant-engine-bybit-owner link-dsh`，显式指定 DSH 已连接的 Testnet 子账户 UID 和本机记录名。终端显示一次性码，DSH 设置通过已认证的同源操作提交它。Host 只根据格式受限的接收端标识连接由同一系统用户持有的本机套接字。双方用短时随机挑战和一次性码的 HMAC 验证同一次交接。Host 只在接收端证明正确且 UID 与托管记录相符后发送凭证。接收端验证环境、UID、完整帧与 HMAC，再调用现有的独占记录写入。确认回执在记录写入后返回。端口和公开 API 没有凭证读回面。

兼容的 CLI OAuth 和手动凭证配置继续使用原入口。独立启动器可以在 DSH 退出后使用已绑定的受保护记录。凭证更新时以新记录名重新交接。终端持有者和 DSH 设置操作者各确认自己的步骤，交易防线继续由独立启动器、交易所签名预检和原生进程执行。

设置和运行手册区分 Bybit OAuth 连接、可选的独立引擎交接和订单准入。OAuth 完成后，设置可以用当前授权检查权限。独立引擎通过交接沿用同一子账户，`--profile-ref` 表示交接记录的本机标签。已经由 CLI 选定的 OAuth 凭证可直接交给签名预检。

| 组件 | 职责 |
| --- | --- |
| `bybit-oauth-panel-contract.ts`、`host-bybit-oauth-panel.ts`、`client-bybit-oauth.ts` 与设置文案 | 显示已连接 Testnet UID，认证并提交一次性码，公开结果。 |
| `lib/bybit-owner-handoff.ts` 与 `lib/local-capability.ts` | 复用私有套接字身份校验，验证接收端证明，完成有限帧传输与清理。 |
| `bybit_owner_handoff.py` 与 `bybit_operator_launcher.py` | 从真实终端启动接收端，限制生命周期，绑定预期 UID，并复用独占凭证持久化。 |
| OAuth 设置测试、Python 启动器测试和双语运行文档 | 验证真实跨语言交接、签名预检及拒绝分支。 |

## 签名预检时钟

实际 Testnet 读取复查返回 `source_stale_or_future`。原生启动器与订单准入在第一笔网络请求前固定比较时刻，适配器则在各笔请求返回后记录本机观察时刻。多笔正常请求合计超过 5 秒时，最后返回的资料会被当作超前数据。

生产入口把同一个本机时钟交给共享预检，在全部读取前后分别采样。用完成时刻校验凭证有效期和资料年龄，保留 30 秒时效与 5 秒允许超前量，并对整批读取实施同一 30 秒上限。测试或回放可以沿用固定时间戳。变更覆盖 `bybit_preflight.py`、原生会话与订单预检入口、CLI 启动器及预检时钟回归用例。

## Testnet 接入简化

原始需求 §14 把 IP 白名单列为建议。早期 `DESIGN_TESTNET_READONLY_PREFLIGHT` 将 IP 纳入强制准入，随后订单和保护操作继承了这一限制。本节修正该偏差。共享密钥准入函数集中验证交易权限、身份及有效期，移除调用者选择是否要求 IP 的参数。交易所读取仍保留 IP 证据，设置页和现有 Mainnet 投影可继续显示该证据。

设置页复用现有权限 GET 和同一次凭证读取。进入 Testnet 设置时检查一次，OAuth 选定成功时使旧请求失效并刷新。复查沿用同一生命周期和环境检查。连接区显示余额与处理建议，技术字段收起。交易所密钥变更由独立的授权操作完成。

| 组件 | 职责 |
| --- | --- |
| `client-settings.ts`、`client-settings-strings.ts` | 自动复用既有权限读取，呈现处理建议和可展开详情。 |
| `bybit_preflight.py`、`bybit_http_provider.py`、`bybit_mainnet_preflight.py` | 统一密钥准入规则。原有 IP 投影、资金及风控入口继续使用既有边界。 |
| `test/client-settings.ts`、`test_bybit_preflight.py` | 覆盖自动读取、重新授权取消旧请求和无 IP 的合规密钥。 |
| 双语 README、Testnet 运行手册、SDD 验收记录 | 更新接入顺序和当次命令结果。 |

软件设计诊断中，原实现的主要缺口是同一份密钥条件需要调用点传递策略标记，且用户承担成功授权后的读取时序。共享准入规则收回环境参数。设置只触发现有能力，复用 Host 投影与取消边界。两项改变各有回归验收。

## 固定 OAuth 权限下的 Testnet 执行边界

Bybit Testnet OAuth 对接需要处理交易所授予的组合权限。用户当前授权报告了钱包划转权限。项目交易密钥的交易所范围继续由签名预检严格校验。兼容固定 OAuth 授权的准入策略需由用户确认。 [Bybit 钱包及合约权限](https://bybit-exchange.github.io/docs/v5/user/apikey-info)

现有 Testnet 配置把凭证也交给了公开行情组件，并使用支持借款、还款和账户设置的通用 SDK 客户端。将权限逻辑收纳在 Testnet 专用工厂。工厂复用 Nautilus 的行情、执行和报告处理，固定连接环境和产品，使用显式匿名的行情及品种目录配置。签名 REST 客户端、私有报告 WebSocket 和订单 WebSocket 各持有自己的操作白名单。依照现有原生所有者的合约和审批规则构造订单。该边界约束进程内的 SDK 调用，独立风控、签名凭证和模型隔离继续由所有者负责。 [Bybit Testnet 订单流](https://bybit-exchange.github.io/docs/v5/websocket/trade/guideline)

| 组件 | 职责 |
| --- | --- |
| `bybit_account.py` | 为 Testnet 公开行情生成显式匿名配置。 |
| `bybit_testnet_execution.py` | 在原生 Testnet 构造时限制可调用的 REST 和 WebSocket 能力，避免向调用方暴露通用 SDK 能力。 |
| `bybit_native_node.py` | 在正常 Testnet 入口选择受限工厂。 |
| `test_bybit_account.py`、`test_bybit_order_mapper.py` | 通过真实 SDK 构造验收匿名行情、签名读写分工、拒绝越界和节点兼容性。 |
| `client-settings-strings.ts`、Testnet 运行手册 | 账户已连接时说明只读可用状态和现行下单条件。 |

## 用户批准的 Testnet OAuth 验收

本次准入例外以可信启动器的 `--accept-testnet-oauth-scopes` 为起点。只接受已有 Testnet OAuth 选择文件或新建的 DSH OAuth 交接记录。批准不写入凭证记录，通过当前启动的私有凭证帧绑定环境、资料标识和预期 UID。原生进程将此条件传给现有的 `ProfileBinding`，实际订单或退出仍需独立批准帧，自动策略委托保持精确权限准入。

Bybit 把实测 OAuth 凭证标注为个人类密钥，因此不从通用 `type` 推断 OAuth 来源。签名证据必须明确为从属账户、同时包含合约 `Order` 与 `Position`，并限于审核过的权限组和值。已核对的附加权限是 Spot、Derivatives、Options、Exchange、Earn 及 Wallet 的 `AccountTransfer` 与 `SubMemberTransferList`。实际可执行 SDK 调用限于账户查询和经批准的 USDT 永续订单，划转、提现及借贷均无调用入口。身份、有效期、资金、品种、风险及核对复用原准入逻辑。 [Bybit API 密钥信息](https://bybit-exchange.github.io/docs/v5/user/apikey-info)

实现调整签名证据投影、`bybit_preflight.py`、可信启动器、私有帧和 Testnet 会话绑定。范围识别集中在交易所签名响应边界。预检和保护操作复用同一准入判定，避免引入第二套交易路径。更新设置说明和中英文运行说明，并用真实 Testnet 本机验收账本记录订单、成交及签名对账。

Testnet 账本身份由 `TrustedBybitProfile` 使用原有六个账户绑定字段生成。临时授权只参与准入判断。实际所有者、撤单恢复和测试构建都使用同一账本身份方法，重启时可恢复旧记录。

保护启动发现直接构造的 Nautilus 1.231.0 REST 客户端在提供显式凭证时保留默认主网地址。为签名 REST 明确传入 Testnet 端点，并在离线构造测试中检查运行时客户端地址。所有委托都要等测试网原生连接与对账就绪。 [固定版本 REST 构造](https://github.com/nautechsystems/nautilus_trader/blob/v1.231.0/crates/adapters/bybit/src/http/client.rs)

首次 IOC 审批在认领命令前因风险参考超时而被拒。签名探针证实，按市场串行排查七项外围敞口会占满 20 秒的读取窗口。风险参考在验证签名身份和保证金模式后，用至多四个工作线程读取相互独立的市场敞口及品种参数。分页、交易所限流、20 秒总时限、验证失败时拒单和提交前的最终对账都继续生效。调用方继续接收完整的一份风险参考。 [Bybit 接口限流](https://bybit-exchange.github.io/docs/v5/rate-limit)

第二次原生审批取得风险参考和最终签名快照，委托在证据重检时被拒，账本保留零委托和零成交。开仓先收集耗时的风险参考，再取得签名预检和最终快照，缩短品种资料到委托的间隔。签名对账并行读取钱包、仓位和挂单，并按已有委托标识逐笔关联成交，共享原有 20 秒期限。只减仓退出并行收集签名费用资料和最终对账。退出仍需当前世代、准确的只减仓数量、15 秒风险证据时效及 3 秒行情时效。

保护状态的真实行情采样发现，连接就绪时可能尚无盘口，之后仍有报价或标记价格超过 3 秒的间隔。受批准的开仓和退出在同一原生缓存上等待至多六秒，等待期间不认领委托。如果没有新鲜行情，回到保护循环，在同一不可变审批到期前重新读取签名证据。取到数据后继续检查账户世代、审批、品种和全部时效。行情阈值继续使用原有值。

只减仓准备阶段等到可用行情后，在持有账户执行窗口时再次按最终决策时钟读取行情。沙箱在生成成交时使用这次报价的事件时间。只用准备阶段的报价会使成交回执早于准入决定，导致正确的旧回执拒绝逻辑拦截本次沙箱成交。最终读取保证报价检查与准入时钟一致，并维持已有的签名到达顺序约束。

## 2026-12-09 手动访问令牌交付漂移修订

### Decision

| Attribute | Value |
|---|---|
| Status | Accepted |
| Source | Official Bybit Agent Connect delivery paths and observed DSH behavior |
| Choice | A local DSH settings attempt races the loopback PKCE callback against a DSH `secret` prompt. The prompt sends a short-lived access token over the authenticated local Host action. The flow keeps it in memory while it lists accounts and retrieves the selected pair from the fixed Bybit environment. Other DSH callers retain the callback-only method. |
| Rationale | Bybit explicitly supports a success-page token when no callback reaches the local agent. DSH authorization already defines masked `secret` prompts and per-prompt cancellation. |
| Alternatives Rejected | Accepting a token in chat or URL would expose a bearer credential. Persisting the bearer token would duplicate the credential lifecycle and expand the blast radius. |
| Consequences | The settings panel needs a token-submit action and an `enter_token` status. A successful commit still contains only the selected sub-account API pair. |

### Contract changes

- `DshConnectAction` gains `submit_token` with an attempt identifier and bounded token field.
- `DshOAuthAttempt` gains `enter_token` with the original validated consent URL.
- The managed flow shares account selection and record commit across both methods. Its local method races the PKCE result with a cancellable secret prompt and validates the token before any upstream request. The losing input closes before account lookup.
- The Host never returns the submitted token, and all failure messages are fixed strings.
- The installed DSH Desktop validates the application renderer before relaying an authenticated request. It strips Origin and Fetch Metadata. For that request shape, the secret actions require the Host's internal route, a physical loopback Host header, and the explicit action marker. Web requests that supply Origin still pass the same-origin checks.
- Use the subaccount UID as the Settings label so provider-supplied free text never enters the authorization prompt. The CLI keeps its existing account-list format.
- The legacy terminal `start` command observes the same listener's terminal result. A refused or expired callback exits nonzero; the successful callback still stores only encrypted pending state for `exchange`.
- Mainnet settings may link the selected account to the separate owner with a one-time receiver offer. The receiver independently binds the expected UID. Mainnet and Testnet use distinct HMAC proof domains. The Mainnet receiver creates an encrypted, exclusive file in the existing live OAuth selection format, which the launcher already reads for signed preflight and protected startup. Linking performs no signed preflight, changes no exchange permissions and carries no entry authority.

### Replacement signing key check

Browser consent has returned the same signing key after the earlier credential disclosure. The runbook required a local comparison, and the launcher had no way to perform it. Add optional `--replaces-credentials-file` to the native launcher for signed preflight and protected start. Read both records through the same owner-only file and Mainnet account validation. Compare their API key identifiers before handing anything to the signer. The launcher retains the existing private FIFO interface and reports a fixed error if the key is the same. Only the selected pair enters the FIFO. Older deployments without an archived reference can use the existing launcher arguments. The optional check never modifies either record or changes the protected start and order admission rules.

### File manifest extension

| Path | Purpose |
|---|---|
| `python/apps/quant-engine/src/quant_engine/dsh_gateway_contract.py` and `contracts/openapi/quant-dsh.v1.json` | Define and regenerate the submit-token action and enter-token response schemas. |
| `packages/ts/quant-api-client/src/generated/dsh-{paths,schema}.ts` | Regenerate the strict wire types and validators. |
| `apps/dsh-plugin/src/lib/bybit-managed-authorization.ts` | Race callback and masked token prompt. |
| `apps/dsh-plugin/src/host-bybit-oauth-panel.ts` and local origin/protocol helpers | Gate the local secret prompt, consume the token and project status. |
| `apps/dsh-plugin/src/client-bybit-oauth.ts` | Render the masked token form and preserve the consent link. |
| `apps/dsh-plugin/src/client-settings-strings.ts` | Add bilingual prompt and status strings. |
| `apps/dsh-plugin/src/lib/bybit-oauth.ts` and `apps/dsh-plugin/scripts/bybit-oauth.ts` | Report the terminal callback's result to the command caller. |
| `apps/dsh-plugin/src/lib/bybit-owner-handoff.ts`, `python/apps/quant-engine/src/quant_engine/bybit_owner_handoff.py` and the two owner launchers | Share the one-shot protocol with a Mainnet proof domain and persist a new encrypted live selection. |
| `python/apps/quant-engine/src/quant_engine/bybit_mainnet_launcher.py` and `python/apps/quant-engine/tests/test_bybit_mainnet_launcher.py` | Verify replacement key identity locally and confirm that retired keys and invalid reference records cannot reach the signer. |
| OAuth, settings, official lifecycle fixture and native process tests | Exercise both input paths, rejection and cancellation, and the live/Testnet handoff boundary. |
| Bundle/engine versions, SBOMs, CI, bilingual READMEs, runbook, Build Report and Handoff | Release the paired Bundle and launcher, show the operator path and record verification. |
