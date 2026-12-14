# DSH 托管 Bybit OAuth 验收

使用 Bybit OAuth 选定的 AI 子账户。新版 Bundle 在 DSH 设置中注册官方授权流程，调起 Bybit PKCE，待用户选择现有子账户后把凭证交给 DSH 凭证提供方。Host 在签名读取时解析当前环境的完整凭证对。独立 Testnet 原生进程可以继续使用命令行 OAuth 选出的同一子账户，沿用受保护的凭证文件与私有管道。下单需要独立的风控和审批。 [设计](../features/DESIGN_DSH_BYBIT_AUTHORIZATION.md) · [Bybit OAuth](https://www.bybit.com/en/learn/ai-subaccount/agent-connect) · [DSH 凭证接口](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/subsystems/credentials.md)

## 2026-12-09 本机 OAuth 与主网交接

Bundle 1.8.3 与引擎 0.5.3 补齐了 OAuth 成功页未返回本机回调时的输入路径。DSH 本机设置接受掩码输入，Host 只在当前授权尝试内使用短期令牌。浏览器接收按 UID 标记的已有子账户列表。用户选择后，DSH 凭证服务保存该账户的 V5 签名凭证。独立主网启动器用一次性本机交接取得同一份选择并创建新的加密文件。

发行复核读取了已安装的 DSH 0.2.2-rc.5 的 Desktop 转发和 Host 路由代码。Desktop 先验证渲染器再移除 Origin 与 Fetch Metadata。Host 对这种转发要求已认证的内部路由、回环 Host 和显式 POST 标记。定向测试以该请求形态覆盖输入和主网交接。

| 验证命令 | 退出码与结果 |
| --- | --- |
| `pnpm run verify`、`pnpm run typecheck:tests`、`pnpm run openapi:check` | 0。构建、格式、类型、SDK 合约和工作区测试通过。 |
| `node apps/dsh-plugin/test/oauth.ts`、`node apps/dsh-plugin/test/oauth-managed.ts`、`node apps/dsh-plugin/test/client-settings.ts`、`node apps/dsh-plugin/test/dashboard-origin.ts` | 0。12 项 CLI OAuth 场景以及回调、令牌、来源、过大输入、重复提交、失败后保留凭证和界面恢复场景通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 uv run --project python --locked --offline pytest -q --tb=short`，限定 Mainnet launcher、Bybit operator launcher 和 Mainnet preflight 测试文件 | 0。60 项通过。实际启动器用受保护套接字交接合成凭证，跨环境、错误 UID、错误一次性码、重复交接和覆盖既有文件均被拒绝。签名只读预检使用合成 Bybit 响应。 |
| `pnpm run python:lint`、`pnpm run python:typecheck`、`BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 caffeinate -i uv run --project python --locked --offline pytest -q --tb=short --disable-warnings` | 0。Ruff 和 Pyright 通过，完整回归 1,229 项通过、83 项跳过。 |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive <1.8.3 archive>`、`DSH_BUNDLE_ARCHIVE=<1.8.3 archive> pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0。实际 DSH 0.2.2-rc.5 的 Plugin Manager 在临时 Profile 安装、升级、拒绝损坏包后恢复、降级和卸载。官方授权服务验证 PKCE 和本机令牌路径，合成的凭证、策略和历史均保留。第一次生命周期试跑的夹具导入路径错误，修正后重跑通过。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom`、`pnpm run security:deps` | 0。更新两份 CycloneDX 清单。npm 和 Python 扫描范围内未发现已知漏洞，Python 跳过六个可编辑工作区包。 |

实网公开时钟、品种资料和最新报价返回 HTTP 200 及 Bybit code 0。报价为 47,534.20 USDT，`BTCUSDT` 的最小数量 0.001 BTC 对应 47.53420 USDT 名义额。当前本机主网账本以只读模式检查，Alembic 为 `0035_mainnet_proposal_timing`，完整性通过，委托命令和策略请求各 0 行。主网签名 GET、保护启动及真实首笔订单仍待验收。需要通过本机 OAuth 取得经 Bybit 重新签发且未披露的 V5 签名凭证。 [主网运行手册](../../docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

## 2026-12-09 桌面发行与主网验收

| 验证命令或操作 | 退出码与结果 |
| --- | --- |
| `pnpm run verify`、`pnpm run typecheck:tests`、`pnpm run openapi:check` | 0。最终桌面转发修复通过工作区、测试类型和合约检查。`dashboard-origin.ts`、`oauth-managed.ts`、`client-settings.ts` 的定向回归重跑通过。 |
| `pnpm exec nx show projects --json`、`pnpm exec nx graph --file=<project-graph.json> --view=projects`、`pnpm exec nx run-many -t build,typecheck --graph=<task-graph.json>` | 0。项目图含 9 个项目和 9 条实际依赖；任务图含 16 个任务和 11 条依赖。最终解析使用 Nx 的 `tasks` 顶层字段。 |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive <1.8.3 archive>`、`DSH_BUNDLE_ARCHIVE=<1.8.3 archive> pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0。归档清单、Host、Client 和补丁正确。官方 DSH 0.2.2-rc.5 Plugin Manager 在临时环境通过安装、升级、降级和卸载。合成 OAuth、配置和历史保留，交易所请求为 0。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 python/.venv/bin/python -m pytest -q --tb=short --disable-warnings`，选择器为 `test_postgresql_migrations.py` 与 `test_bybit_mainnet_{launcher,proposal_process,control_process,exit_process,conditional_exit,emergency_process}.py` | 1 → 0。第一次运行 23 项通过、22 项因 macOS 找不到 libpq 而未能初始化。使用已有的 libpq 17.12 路径和一次性回环 PostgreSQL 17 容器重跑，45 项全部通过，覆盖 SQLite、PostgreSQL、Nautilus 沙箱和已构建的 DSH Host。未连接真实交易账户。 |
| `pnpm run security:secrets`、`pnpm run security:deps`、`git diff --check`、`gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow <expanded archive>` | 0。未发现泄密或扫描范围内的已知依赖漏洞。Python 扫描跳过六个可编辑工作区包。核对 CycloneDX 清单包含插件 1.8.3 及引擎 0.5.3。 |
| `dsh plugin --profile desktop add <1.8.3 archive>`，重启后核对 Electron | 0。桌面显示 1.8.3 已启用并运行。清单、补丁和两个入口与归档一致。复核 11 个状态文件、凭证库、受管理补丁和其他包来源，内容与升级前一致。保留 1.8.2 和配置层的校验副本。 |
| 本机「使用 Bybit OAuth 连接」与「取消授权」 | 通过。桌面显示授权入口和访问令牌掩码栏。取消无凭证的验证尝试后恢复连接按钮。未出现已完成的托管 OAuth 账户，未使用聊天中的授权内容。 |
| Bybit 公开 Mainnet GET 与只读 SQLite 完整性查询 | 0。公开时钟和品种接口正常。UTC 2026-12-08 19:15 附近，`BTCUSDT` 最小 0.001 BTC 约 47.64 USDT，`ETHUSDT` 最小 0.01 ETH 约 14.41 USDT，`SOLUSDT` 最小 0.1 SOL 约 6.04 USDT，均按当时标记价且未计费。公开报价未核对账户购买力或批准任何标的。账本 0035 完整，执行命令、命令事件和策略请求均为 0。 |

已验证的桌面 Bundle SHA-256 为 `38c223b40a1020579f9bae0112b4959dffcda51601663112f9dda2acb42b1acf`。新 OAuth 需要在本机完成 UID 选择，再交接给独立引擎。当前凭证的签名权限、保护启动后的私有对账、用户接管的真实订单和成交恢复仍待验收。 [主网验收步骤](../../docs/runbooks/mainnet-reconciliation-owner.md#verify-the-first-mainnet-order-locally)

`git fetch --no-tags origin codex/bybit-ai-quant-sdd` 退出 0。远端草稿 PR 仍为 `71e3341`。当前源码以本机提交 `85a2dbe` 和随后修复桌面转发的工作树为准。完整目标的交付提交及推送仍待主网验收。 [草稿 PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

### 主网签名 Key 在本机核验更换

此前 Bybit 同意授权后仍返回原有的 V5 Key。记录 [Define AT-24](../features/DEFINE_DSH_BYBIT_AUTHORIZATION.md#2026-12-09-oauth-交付路径漂移) 和 [Design](../features/DESIGN_DSH_BYBIT_AUTHORIZATION.md#replacement-signing-key-check)。`preflight` 和 `start` 接受可选的 `--replaces-credentials-file`。原记录只在本机读取。候选 Key 相同则在启动签名进程前以固定错误退出 2。候选 Key 不同则继续现有账号、权限和保护检查。旧记录和比较参数不会交给签名进程。 [本机恢复步骤](../../docs/runbooks/mainnet-reconciliation-owner.md#resume-oauth-after-a-signing-credential-is-disclosed)

| 验证命令或操作 | 退出码与结果 |
| --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 UV_OFFLINE=1 uv run --project python --locked --offline --no-sync pytest -q -rs --tb=short --disable-warnings`，限定 `test_bybit_mainnet_launcher.py`、`test_bybit_mainnet_preflight.py`、`test_native_credential_protection.py` 和 `test_credential_store_interop.py` | 0。53 项通过，独立凭证存储场景按环境跳过。八项新回归覆盖两个入口的相同 Key、不同 Key、错误环境及缺失参考记录。所有拒绝均在派生签名进程前，输出无 Key、Secret 和文件名。 |
| `BYBIT_QUANT_TEST_VAULT_BACKEND=file UV_OFFLINE=1 uv run --project python --locked --offline --no-sync pytest -q -rs --tb=short python/apps/quant-engine/tests/test_credential_store_interop.py` | 0。两项通过，包括 DSH 写入加密文件后由独立进程读取的测试。 |
| `uv run --project python --locked --offline --no-sync ruff check python/packages python/apps`、`ruff format --check python/packages python/apps`、`pyright python/packages python/apps` | 先 1，最终均为 0。修正类型错误和格式，并保留现有凭证保护测试调用的 `_credential_frame`。 |
| `uv build --project python --offline --package bybit-quant-engine --wheel --no-create-gitignore --out-dir <private temp>` | 0。构建引擎 0.5.3，wheel 内启动器与本机源码逐字节一致。SHA-256 为 `59841357f2c0b00554cfd3f40ad75249f027bcf32017f1694c1677ca4f04a123`。 |
| `UV_OFFLINE=1 uv run --project python --locked --offline --isolated --all-packages --no-editable --no-dev python -I -` | 0。独立安装的引擎与当前源码一致。合成 Key 命中旧记录时，启动器退出 2，执行器未被调用。 |
| 读取 Bybit Agent Connect 及 Create Sub UID API Key 官方页面 | 0。Agent Connect 明确描述 OAuth 访问令牌续期及单独获取子账户签名凭证。通用创建子 UID API Key 的 API 面向新创建的子 UID，并要求主账户密钥。本轮没有对账户或密钥发起修改。 [Agent Connect](https://www.bybit.com/en/learn/ai-subaccount/agent-connect) · [创建子 UID API Key](https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey) |

## 已批准的 Testnet OAuth 验收

用户批准使用选定的 Testnet OAuth 子账户验收一笔小额 IOC 开仓，并单独批准用只减仓操作清理该笔测试持仓。启动器核对本机 OAuth 来源、选定的子账户和签名权限。人工验收的开仓限定 `SOLUSDT`、`0.1 SOL`、最高 `10` 测试 USDT 名义额。原生引擎的账户划转、提现和借贷入口受执行白名单约束。 [执行边界](../features/DESIGN_DSH_BYBIT_AUTHORIZATION.md#用户批准的-testnet-oauth-验收)

| 命令或操作 | 退出码 | 结果 |
| --- | --- | --- |
| `uv sync --project python --locked --offline --all-packages --no-editable --no-dev` | 0 | 生成并正式安装独立引擎及执行 wheel。对比已安装模块和当前源文件。 |
| `quant-engine-bybit-owner preflight --environment testnet` | 1 / 0 | 默认拒绝该 OAuth 的固定附加权限。通过选中账户、原有 OAuth 来源和这次获准的启动参数重新预检，返回 `eligible_for_reconciliation` 和正可用保证金。只读预检的下单权限恒为关闭。 |
| 保护启动、Nautilus 客户端检查及签名对账 | 1 / 0 | 首次定位到固定 SDK 的签名钱包 GET 误用了主网默认地址并收到 401。显式固定 Testnet 后，公开行情、账户及订单三条 WebSocket 就绪。账户仍处于保护状态，签名对账完整。 |
| 签名风险参数读取与限时审批 | 1 / 0 | 串行风险参考返回 `risk_reference_deadline`。相同验证并行后在 18.49 秒内收集了身份、全仓模式、外围敞口、费率及 35 档风险参数。 |
| 原生 IOC 准入尝试与签名账户复查 | 1 | 数次尝试在风险参考、数据时效或证据取得的阶段被拦截。账本保持零订单和零成交。测试前的签名仓位和挂单均为空。 |
| 受保护的原生行情采样及 Testnet 订单 WebSocket 的只读认证 | 0 | 231 次缓存采样中，29 次满足原有报价、标记价和资金费率时效，202 次因数据缺失或过期被拒。测试网订单 WebSocket 返回认证和 `ping` 成功。 |
| 两次各自独立的正常 IOC 所有者启动 | 1 / 1 | 第一笔在本地 `handed_off` 后没有交易所订单记录。确认账户为空仓并签名核对第一笔的唯一标识后，第二次通过独立账本和私有诊断观察到 SDK 调用成功交送，约 593 ms 后收到 `OrderRejected` 回调。两次本地记录以 `reconciliation_required` 保留，累计成交为零。 |
| Bybit 官方签名 `POST /v5/order/pre-check` | 0 | 对同样的 Testnet 开仓参数进行保证金预检查。HTTP 请求成功，Bybit 业务码返回 `10024`。Bybit 将其定义为触发合规规则。接口未提供更具体的原因。 [保证金预检查](https://bybit-exchange.github.io/docs/v5/order/pre-check-order) · [错误定义](https://bybit-exchange.github.io/docs/v5/error#uta) |
| 签名查询两笔委托精确标识的实时订单、历史订单及成交 | 0 | 两次启动的状态端点均已清理。精确查询未发现任何交易所订单或成交。账户 USDT 永续持仓与挂单均为零。保留权限受限且通过 SQLite 完整性检查的原始账本副本。 |
| 精确重跑原生策略切换、退出、撤单、开仓冻结和本机权限套接字回归 | 0 | 51 项通过，3 项按 PostgreSQL 环境条件跳过。SQLite 沙箱对账继续执行毫秒时间顺序校验。 |
| 隔离 PostgreSQL 17，运行当前 CI 定义的全部 PostgreSQL 选择器 | 0 | 53 项通过，包含迁移、原生订单所有权、已填订单恢复、退出和策略状态恢复。测试容器已清理。 |
| 独立锁定环境中的 Qlib 与 VectorBT 研究测试 | 0 | 4 项通过，覆盖 Qlib 因子、模型与留出评估，以及 VectorBT 参数选择与 Nautilus 留出回放。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline` | 0 | npm 清单含 234 项、版本为 1.4.9。Python 清单含基础环境和 PostgreSQL、VectorBT、Qlib 可选环境共 252 项。锁定依赖一致。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 / 1 / 0 | 首轮复跑发现历史账本身份夹具、权限测试的 umask 和退出报价时钟问题。修正范围与运行参数后，第二轮还剩三个退出及策略切换回归。将最终行情读取绑定到准入时钟后，最终全仓门禁通过。Python 1,072 项通过、57 项按环境跳过。隔离 PostgreSQL 和研究可选用例另行通过。npm 与 Python 依赖审计无已知发现。 |
| 2026-11-30 00:12 UTC 签名复查与 `POST /v5/order/pre-check` | 0 | 核对既有 Testnet 子账户身份、正可用保证金、零 USDT 永续持仓和零挂单。预检查 `0.1 SOL`，限价名义额 `7.18` 测试 USDT，仍返回 HTTP `200` 和业务码 `10024`。交易所追踪号和客服草稿保存在用户的私有验收目录。 [Bybit 客服工单](https://www.bybit.com/en/help-center/article/How-to-Submit-a-Support-Ticket) |
| 针对已知凭证值的精确扫描 | 0 | 检查 1,470 个 Git 可见工作树文件、2,986 个本地引用可达的 Git 对象和已验证 1.4.9 归档中的 285 个文件。遗留凭证及当前测试凭证的明文精确匹配均为零。 |
| 2026-11-30 00:22:52 UTC 签名复查与 `POST /v5/order/pre-check` | 0 | 同一 Testnet 子账户的可用保证金为正，USDT 永续持仓和挂单均为零。Bybit 再次返回 HTTP `200` 和业务码 `10024`。本次仅调用预检查，OAuth 文件校验一致。 |

Bybit Testnet 账户读取、权限核验、签名账户对账和本地 IOC 交接已验证。当前交易所返回 `10024`，真实成交、只减仓平仓和成交后恢复验收待交易所放行。提交推送以这部分验收为前置条件。 [桌面 1.4.9 安装](BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md#2026-11-30-desktop-upgrade-to-149)

## 2026-11-30 固定 OAuth 权限与 Testnet 执行边界

用户确认当前 Bybit OAuth 权限由交易所固定授予。设置页说明这份授权可继续查询账户，并显示现有的 Testnet 下单条件。Testnet 公开行情和品种目录使用匿名连接。原生执行进程按签名 REST、私有账户流和订单流的白名单调用 SDK，拒绝划转、提现、借还款和账户设置操作。签名预检默认执行原需求 §14 的凭证范围检查。用户随后批准了本报告开头的 Testnet 验收例外。 [设计](../features/DESIGN_DSH_BYBIT_AUTHORIZATION.md#固定-oauth-权限下的-testnet-执行边界)

| 命令或操作 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked --offline --no-sync pytest -q -x --tb=short`，运行账户配置、签名预检和原生订单映射用例 | 0 | 49 项通过。使用实际 NautilusTrader SDK 构造节点，验证匿名行情、执行操作边界和无网络关闭。现有超范围权限继续被预检拒绝。 |
| 对改动的 Python 文件运行 Ruff 和 Pyright | 0 | lint、格式和严格类型检查通过。 |
| `node apps/dsh-plugin/test/client-settings.ts` | 0 | 设置页自动读取和 OAuth 用例通过。 |
| `uv build --project python --package bybit-quant-execution --wheel --offline`、`uv sync --project python --locked --offline --all-packages --no-editable --no-dev` 与 `cmp` | 0 | 独立环境从 wheel 正式安装，新执行工厂及两个接入模块与源码一致。 |
| 使用独立环境的 `python -I` 对已安装 wheel 执行 `test_bybit_account.py` | 0 | 6 项通过，并确认导入路径属于独立安装环境。 |
| 使用独立环境的 `python -I`，经已安装节点的匿名品种目录读取 Bybit Testnet `BTCUSDT` | 0 | 固定到 Testnet 的公开客户端均未继承环境凭证。真实品种读取返回一项。私有和订单连接均未启动。 |
| 候选执行 wheel 解包后运行 `gitleaks dir --redact --no-banner --ignore-gitleaks-allow` | 0 | 扫描约 304 KB，无命中。 |
| `pnpm --dir apps/dsh-plugin pack`、`bundle:check --archive` 与解包后 `gitleaks dir` | 0 | Archive 包含新的设置页提示，Host、Client 和 Bundle 元数据检查通过。约 4.64 MB 解包内容无扫描命中。SHA-256 为 `60448701aeb042622510b0cca35a631d8b0e9c4620330109f80ed872063ca5ef`。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH `0.2.2-rc.5` 在隔离 Profile 完成安装、升级、失败回滚、降级及卸载。用户数据和托管授权通过保留检查。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 构建、格式、类型、OpenAPI、SDK、依赖审计、凭证扫描和进程验收通过。Python 1057 项通过、57 项按测试配置跳过，输出有 941 项既有依赖弃用警告。 |
| `git diff --check` 与 `pnpm run security:secrets` | 0 | 差异和工作区凭证扫描通过。 |

新工厂使用本地测试和安装产物验收。相同 Client 随后通过 1.4.8 归档部署到正式桌面 Profile，并通过实际账户查询和行情检查。签名成交对账待完成。 [桌面部署](BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md#2026-11-30-desktop-upgrade-to-148)

## 2026-11-30 Testnet 接入简化

设置在首次打开和 OAuth 成功后自动核对 Testnet 余额及权限。界面突出是否有可用测试资金和需要处理的权限，IP 与技术权限详情可展开。共享签名预检恢复原始 §14 的可选 IP 白名单规则。无绑定的密钥仍需有明确有效期，并通过身份和精确权限范围验证。 [需求与设计](../features/DESIGN_DSH_BYBIT_AUTHORIZATION.md#testnet-接入简化)

| 命令或操作 | 退出码 | 结果 |
| --- | --- | --- |
| `node apps/dsh-plugin/test/client-settings.ts`、`node apps/dsh-plugin/test/oauth-managed.ts` | 0 | 覆盖自动 GET、重授权取消旧结果、复查、跨环境拒绝和已有的 OAuth 账户选择。第一次客户端断言仍期望旧的余额详情文案，调整后重跑通过。 |
| `uv run --project python --locked --offline pytest -q -x --tb=short`，运行 Testnet 预检、Mainnet 预检及所有者启动器用例 | 0 | 50 项通过，1 项跳过。无 IP 的合规密钥可通过签名预检和保护操作密钥检查。划转、提现和未知权限继续被拒绝。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 / 0 | 首次发现新 Python 测试的可空属性类型问题，改用已收窄的本地变量后重跑通过。全仓检查包含构建、类型、OpenAPI、依赖和凭证扫描、TypeScript 测试与引擎进程测试。Python 1056 项通过，57 项跳过。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH `0.2.2-rc.5` 在隔离 Profile 验证安装、升级、回滚和卸载，保留既有数据及托管授权。 |
| `pnpm --dir apps/dsh-plugin pack`、`bundle:check --archive` 与归档解包扫描 | 0 | 验证 `dsh.bundle`、Host/Client 入口及 Bundle patch。归档凭证扫描无发现。 |
| 当前受保护 Testnet 授权的签名只读预检 | 1 | 首次密钥读取发生传输错误。复跑六项 GET 均得到 Bybit 成功响应，确认有正可用资金。唯一拒绝原因是 `permissions_unknown_or_excessive`，凭证文件字节一致。 |
| `git diff --check` | 0 | 差异格式检查通过。 |

当时的签名读取显示 Testnet 密钥含资金划转权限。用户随后确认 OAuth 授权范围固定，按本报告上方的执行边界处理。真实 Testnet 下单、成交、签名对账及发布待验收。 [桌面版切换记录](BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md)

## 2026-11-29 验证

| 命令或操作 | 退出码 | 结果 |
| --- | ---: | --- |
| `node apps/dsh-plugin/test/oauth.ts` | 0 | 9 项兼容用例通过，含另一账号凭证拒绝、失败刷新保留原记录及 Mainnet 环境隔离。 |
| `node apps/dsh-plugin/test/oauth-managed.ts` 与 `node apps/dsh-plugin/test/client-settings.ts` | 0 | 校验回调、明确选择账户、Host 签名读取、取消和重载。设置页验证环境限制与 Host 重启后重试。 |
| `dsh plugin --profile web add <archive>`、`dsh --profile web --patch <fixture> --no-open --host 127.0.0.1 --port 0`、Chrome Headless 与官方卸载 | 1 / 0 | 首次带流式请求体的 GET 被实际 DSH Web 桥拒绝，返回 400。将无请求体的状态读取和有限流式操作注册为独立路由后，实际 Web Client 完成授权。匿名读取返回 401，错误 state 回调返回 403，正确回调返回 200。核对 Testnet 授权域、显式选择已有账号、已连接状态和公开回执。上游 Bybit 交互由合成数据模拟。临时 Profile 已卸载该 Bundle。 [DSH HTTP 桥](https://raw.githubusercontent.com/deepseek-ai/deepseek-harness/dsh-v0.2.2-rc.5/packages/client/connection/src/http-bridge.ts) |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH `0.2.2-rc.5` 在临时 Profile 中实际安装 1.4.6，升级到 1.4.7，拒绝无 Bundle 声明的 1.4.8 并恢复，降级并卸载。托管 OAuth 合成记录、既有凭证文件、策略、模拟交易历史及研究审计保留。 |
| `UV_OFFLINE=1 uv run --project python --locked --offline pytest -q -x --tb=short python/apps/quant-engine/tests/test_bybit_operator_launcher.py` | 0 | 15 项通过，新增选中账户标识必须与启动器的预期 UID 相符。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 / 0 | 首次 Ruff 检查发现一处测试排版差异，修正后复跑通过。Python 979 项通过，43 项 PostgreSQL 用例在默认运行中跳过。弃用警告见测试输出。此命令在最终 Web 路由修正前启动，修正后重跑 TypeScript 验收与实际 Bundle 组装、安装和生命周期。 |
| PostgreSQL 17.12 临时容器与 CI 的 35 个测试选择器 | 1 / 0 | 首次本机测试环境缺少 Psycopg。创建独立环境并使用锁定的 Psycopg 3.3.8 后，43 项全部通过，包含迁移、持久化和原生执行所有权恢复。测试容器已清理。 |
| `pnpm run verify` 与 `pnpm run typecheck:tests` | 0 | 最终 Web 路由变化通过构建、Bundle、格式检查和 lint、严格类型、SDK 与工作区测试。 |
| `pnpm exec nx show projects --json` 与 `pnpm exec nx graph --file=<temporary-directory>/graph.json` | 0 | Nx 发现九个项目。插件依赖 TS 契约和 SDK，引擎依赖数据、风控、执行、组合和策略项目。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache` 与 `uv lock --project python --check --offline` | 0 | 重建 234 项 npm 与 107 项 Python 的 CycloneDX 清单。Python 锁文件一致。 |
| `pnpm run security:deps`（全仓门禁的步骤） | 0 | npm 与 Python 未报告已知漏洞。Python 扫描按配置跳过六个 editable 工作区包。 |
| `pnpm run security:secrets`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts=--all` 与提取后的 Bundle Gitleaks 扫描 | 0 | 当前工作区、提交历史与用于 Web 验收的归档均无扫描发现。 |

## 交易所与发布验收

初次验收使用临时 Profile 和合成凭证。该阶段托管记录用于 DSH 内的签名读取，独立启动器沿用命令行 OAuth 的凭证文件。Electron Desktop Profile 配置为此前切换的版本归档。 [Desktop 部署验收](BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md) · [Testnet 启动器](../../docs/runbooks/testnet-reconciliation-owner.md#local-operator-launcher)

当前 macOS 登录会话已恢复既有只读行情服务。原 Compose 项目的 PostgreSQL 和 Prometheus 卷继续使用，健康检查返回 Testnet 就绪。 [恢复与指标验证](BUILD_REPORT_DESKTOP_PUBLIC_MARKET_CONNECTION.md#2026-11-29-recovery-after-host-restart)

已绑定的真实 Testnet 子账户此前通过签名身份读取，权限、IP 绑定和正可用资金未达到准入条件。真实订单和随后对账仍待验收。工作区变更尚未提交推送。 [真实签名读取证据](BUILD_REPORT_BYBIT_OWNER_LAUNCHER.md#bybit-testnet-oauth-selection--2026-11-29)

远端分支与本地基线均为 `5253775`，托管 CI 的成功记录属于这一基线。 [草稿 PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1) · [基线 CI](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/46172078886)

## 本机 Testnet 进程交接与真实 Testnet 预检

插件 Testnet 设置可以把 DSH 托管的 OAuth 授权交给本机原生启动器。交接验证双方挑战、一次性码及预期 UID，只创建新的 `0600` 权限记录。原生进程通过既有私有管道读取这份绑定，在 DSH 退出后仍可做签名预检。 [操作手册](../../docs/runbooks/testnet-reconciliation-owner.md#link-a-dsh-managed-bybit-account)

| 命令或操作 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv sync --project python --locked --offline --all-packages --no-editable --no-dev` 与正式安装的 `quant-engine-bybit-owner link-dsh` | 0 | 在隔离环境安装 wheel，通过真实终端验证控制台入口。 |
| `pnpm --dir apps/dsh-plugin pack`、`bundle:check --archive`、官方 DSH Web 安装及卸载 | 0 | 临时 Web Profile 使用 DSH 0.2.2-rc.5 与 Chrome，通过模拟 Bybit 回调选择同一 AI 子账户、提交真实启动器的一次性码并确认 UID 绑定。前两次探针分别修正测试脚本转义及模拟密钥长度，最后一次使用独立安装的 Python wheel。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked --offline pytest -q -x --tb=short`，选择 Bybit 预检、HTTP 适配器、启动器及原生 Testnet 和 Demo 订单用例 | 0 | 66 项通过，4 项 opt-in PostgreSQL 用例在此命令中跳过。真实 Python CLI 与编译 Host 互通，拒绝错误接收码、错误 UID、Mainnet 和重放。Host 退出后通过模拟的签名预检，带划转权限时仍拒绝。过期临时监听被清理。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` 与 `git diff --check` | 0 | 在时钟修正后的最终代码上通过。Python 988 项通过，43 项 PostgreSQL 用例单独验收。Bundle、类型、OpenAPI、生成的 SDK、依赖审计和凭证扫描通过。npm 与 Python 审计未报告已知漏洞。 |
| PostgreSQL 17.12 临时容器及 CI 的 PostgreSQL 验收 | 0 | 43 项隔离 PostgreSQL 测试通过。签名预检时钟修正后，再跑其中四项 Testnet 和 Demo 原生执行、故障恢复与所有权测试，全部通过。 |
| `node apps/dsh-plugin/test/smoke.ts` 与编译后的品种目录公开 Testnet 读取 | 0 | 八项本地检查通过，公开行情、K 线、盘口和资金费率可读。实际目录返回现货 783 项及 USDT 永续 827 项。分页去重及每类两个动态发现的可选标的校验通过。 |
| `node apps/dsh-plugin/test/sandbox.ts` 与固定镜像的容器清理复查 | 0 | 测试上下文使用固定 ARM64 OCI 镜像，验证 Docker 沙箱无法读取宿主机文件、连接外网或写根目录。执行超时与异常退出均回收容器。前后候选容器集合一致，专用 Colima 环境已停止。 |
| 正式安装的 `quant-engine-bybit-owner preflight`，使用已绑定的 Testnet OAuth 选择 | 1 / 1 | 第一次读出 IP 绑定缺失、权限范围不符及资料时效错误。用完结后的独立本机时刻复查，12.38 秒结束，时效误判消失。账户仍缺 IP 白名单，权限含划转范围，签名钱包证据未显示正的可用保证金。现有凭证文件通过前后内容校验。 |
| 官方 `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Owner 连接代码合入后再次通过安装、升级、失败回滚、降级与卸载。保留 DSH OAuth 授权及原有合成用户状态。 |
| 候选归档解包后运行 `gitleaks dir --redact --no-banner --ignore-gitleaks-allow` | 0 | 用于完整 Web 交接测试的候选归档没有扫描发现。SHA-256 为 `37d70b80f65db49f68f34179aeea1a51ba29f7587ec6e880d764be0e4109d5cc`。 |

当前实际 Desktop 仍配置此前的版本归档。本机交接的新 UI 使用临时 Profile 验收，未向真实原生进程写入新凭证。真实 Testnet 的订单和对账验收待合格账户。本轮没有下单或提交推送。

## 2026-11-29 OAuth 连接说明与签名复验

设置和中英文 README 现在说明，登录 Bybit 并选定已有子账户后即可检查 API 权限。可选的一次性交接让独立引擎沿用这份授权，`--profile-ref` 是交接记录的本机标签。本机确认既有兼容授权可供签名预检。 [需求](../features/DEFINE_DSH_BYBIT_AUTHORIZATION.md) · [操作手册](../../docs/runbooks/testnet-reconciliation-owner.md#local-operator-launcher)

| 命令或操作 | 退出码 | 结果 |
| --- | ---: | --- |
| `quant-engine-bybit-owner preflight --environment testnet --profile-ref testnet-oauth --symbol BTCUSDT --oauth-credentials-file <existing> --expected-uid <selected>` | 1 | 兼容 OAuth 文件沿用首次核验的子账户 UID，文件前后内容一致。实际签名检查用时 5.51 秒，返回 `ip_binding_missing` 和 `permissions_unknown_or_excessive`，可用资金未达到正值条件，订单提交关闭。 |
| `python -m quant_data.migrations <temporary SQLite>`、两次 `quant-engine-bybit-owner start --environment testnet ...` 只读观察启动和 SIGTERM | 1 → 0 / 0 / 0 | 迁移拒绝空文件，用初始化的临时 SQLite 重试通过。现有 OAuth 两次完成真实私有 WebSocket 认证与订阅，签名 REST 对账完整。会话保持保护，对账修订从 1 进到 2，世代从 1 进到 3。两次正常关闭并清理本机端点。临时账本已清理，OAuth 文件前后逐字节一致。 |
| `node apps/dsh-plugin/test/client-settings.ts` | 0 | 通过明确授权、选择现有子账户、只读检查和 Host 重启后重试。 |
| `pnpm --dir apps/dsh-plugin pack`、`node apps/dsh-plugin/scripts/check-bundle.ts --archive <archive>`、官方 Web Profile 安装、Chrome Headless 和官方卸载 | 0 / 0 / 0 / 1 → 0 / 0 | 模拟 Bybit 提供方，真实 Web Client 完成授权、选账和签名诊断。检查前后引擎交接都保持折叠。第一次探针以控件的布局矩形判断折叠状态，改为读取 `details.open` 后通过。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 隔离 Profile 官方安装、升级、失败回滚、降级和卸载通过。含 OAuth 的用户状态验收通过。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 构建、格式、lint、严格类型、OpenAPI、SDK、依赖审计和凭证扫描通过。Python 1,036 项通过，53 项按测试配置跳过，输出含既有依赖弃用警告。 |
| `pnpm run sbom`、隔离环境的 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 从当前锁定依赖重新生成 npm 和 Python CycloneDX 清单。 |
| `gitleaks git --redact=100 --no-banner --ignore-gitleaks-allow --log-opts=--all`、对解包目录的 `gitleaks dir` | 0 / 0 | 扫描 37 个提交和本轮归档均无命中。候选归档 SHA-256 为 `d3f2e63fe7154a8e2e4d32052d826df1b911ac4a42ccb8acbd9c45c2f0113d89`。 |

真实下单、成交后对账和发布等待 Bybit Testnet 上的 IP 绑定、权限范围与可用测试资金满足准入。新版设置在隔离 Profile 验收。 [Bybit AI 子账户权限](https://www.bybit.com/en/help-center/article/Introduction-to-the-AI-Subaccount) · [Testnet 测试币](https://www.bybit.com/en/help-center/article/How-to-Request-Test-Coins-on-Testnet)
