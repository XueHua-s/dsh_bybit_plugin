# DSH 设置页验收

2026-11-24（新加坡时间）。完成原始需求 §18 的设置摘要和显式 API 权限检查。 [设计](../features/DESIGN_DSH_SETTINGS_DASHBOARD.md)

设置面板显示当前 Profile 的环境、默认标的与市场、配置或已保存的候选列表、分析周期、回测费率、AI 模拟限额及自动化状态。版本参数和原生风控配置沿用其他面板的权威来源。账户、策略和调度的编辑仍由已有 DSH 及原生控制面承担。

只有点击「检查 API 权限」才检查当前环境的凭证。Host 调用 Bybit 的只读 API，并仅返回固定访问模式、受支持的权限枚举或受限错误状态。浏览器拒绝显示来自其他环境的结果。API Key、Secret、Key 后缀、身份、备注、IP 和原始响应均排除在投影之外。 [Bybit API Key 文档](https://bybit-exchange.github.io/docs/v5/user/apikey-info)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` 与 `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 构建、静态检查、类型、插件单测、Bundle、SDK 与工具验收通过。 |
| `node apps/dsh-plugin/test/bybit-read-tools.ts` 与 `node apps/dsh-plugin/test/client-settings.ts` | 0 | Mock 验证 Testnet 的签名 GET、初次打开无读取、秘密字段脱敏、无凭证、畸形响应、环境隔离及关闭页面取消请求。 |
| `dsh plugin --profile web add <packed-bundle>`、`dsh --profile web --patch <isolated-overlay> --no-open --host 127.0.0.1 --port 0`、Chrome Headless 与 `dsh plugin --profile web remove @bybit-quant/dsh-plugin` | 0 | 匿名设置页返回 401。已安装的 Web Client 显示 Testnet 配置。浏览器在打开设置时没有权限查询，按钮仅发起一次检查并显示缺少凭证。风险链接打开目标面板，紧急停止仍只准备未发送的草稿。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 临时 Profile 完成安装、升级、失败恢复、降级与卸载。合成凭证、账户和交易状态保留检查通过，交易所请求数为 0。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects`、`pnpm exec nx graph --file=<temporary-directory>/graph.json` | 0 | 发现 9 个项目。Host 指向 TypeScript SDK 和契约，Python 引擎指向数据、执行、组合、风控和策略包。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py` 与 `pnpm run security:deps` | 0 | 201 个 npm 与 93 个 Python 组件。两份 SBOM 无本地文件引用，扫描未报告已知依赖漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` 与 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 提交历史及工作区文本通过脱敏扫描。 |

正向权限结果来自 Mock，已安装的 Web Client 验证的是无凭证分支。真实 Testnet 凭证与交易所验收、活动 DSH Profile 升级及正式发布仍待完成。 [风控及整仓测试状态](BUILD_REPORT_DSH_RISK_DASHBOARD.md)

## 2026-11-29 真实 Testnet OAuth 权限诊断

在 Testnet 设置中点击权限检查时，Host 解析一次当前凭证，以它读取 Bybit 密钥信息和统一账户可用余额。签名结果显示绑定、委托权限、其它权限及资金的有限状态。余额读取不可用时仍可核对已取得的权限。上游由已生效的 DSH Profile 环境决定。 [产品设计](../features/DESIGN_DSH_SETTINGS_DASHBOARD.md#testnet-oauth-只读诊断) · [Bybit 密钥字段](https://bybit-exchange.github.io/docs/v5/user/apikey-info) · [Bybit 余额字段](https://bybit-exchange.github.io/docs/v5/account/wallet-balance)

| 命令及范围 | 退出码 | 结果 |
| --- | ---: | --- |
| `node apps/dsh-plugin/test/bybit-read-tools.ts`、`node apps/dsh-plugin/test/oauth-managed.ts`、`node apps/dsh-plugin/test/client-settings.ts` | 0 / 0 / 0 | 浏览器只在点击后加载诊断。账户切换发生在读密钥信息之后时，钱包 GET 仍沿用本次签名凭证。测试校验正、非正与未知余额，通配符、合法地址和畸形 IP 字段，以及上游私有字段的投影。 |
| `pnpm typecheck` 和 `pnpm typecheck:tests` | 0 / 0 | Host、Client 及测试的严格类型检查通过。 |
| `pnpm --dir apps/dsh-plugin pack`、`dsh plugin --profile web add <archive>`、`dsh --profile web --patch <overlay> --no-open --host 127.0.0.1 --port 0` 与 Chrome Headless，随后官方卸载 | 0 | 以既有 OAuth 选定的 Testnet 凭证文件完成实际签名读取，文件前后校验一致。匿名权限请求返回 401。打开设置无请求，点击后发起一次 GET，显示的四组状态与浏览器收到的有限响应一致。Bybit 实际报告了合约委托和额外权限，IP 未绑定，统一账户可用余额为零或负。 |
| 安装版 `quant-engine-bybit-owner preflight --environment testnet --symbol BTCUSDT` 沿用同一 OAuth 选择与既有 UID 绑定 | 1 | 实际签名准入返回 `ip_binding_missing` 和 `permissions_unknown_or_excessive`，未观察到正的合格资金。委托准入关闭，凭证内容校验一致。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`、`check-bundle.ts --archive` 与候选解包 Gitleaks 扫描 | 0 / 0 / 0 | 官方管理器通过安装、升级、失败恢复、降级、卸载和合成用户状态保留。本轮候选包 SHA-256 为 `abe9cb43c38b8ba39d224cebea457734303aa22cfbc5a95ac88413e4cb3f387b`。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check`、`git diff --check` 和工作区脱敏 Gitleaks 扫描 | 0 / 0 / 0 | 最终全仓通过，默认 Python 回归 1,036 项通过、53 项跳过。依赖审计无已知漏洞报告，工作区及候选包扫描无命中。候选包的 70 个 JavaScript 文件与编译产物逐字节一致。 |

实际 Web 验收限于隔离 Profile，使用 OAuth 选定的既有授权文件作为读取来源。DSH 凭证托管路径与请求中途切换由测试覆盖。交易所侧的资金、密钥授权范围和 IP 绑定继续决定实际 Testnet 订单与签名对账是否能通过验收。 [浏览器与原生验收记录](evidence/dsh-testnet-oauth-diagnostics-2026-11-29.json) · [Testnet 账户核对](../../docs/runbooks/testnet-reconciliation-owner.md#check-the-oauth-key-and-funds)
