# Mainnet 只读预检验收

日期 2026-11-23。对应 §12 的实盘前置检查、§14 的环境与凭证隔离。此阶段实现操作员可调用的签名只读入口，为主网原生所有者对账准备数据。§17 的正式启用工具仍属于独立后续阶段。

在当前工作树直接实现。签名、凭证管道和 wheel 测试使用合成数据，Bundle 生命周期使用一次性 Profile。

## 通过的行为

- `quant-engine-mainnet-preflight` 绑定全球 Bybit Mainnet 的 USDT 线性永续范围。凭证从带环境和 Profile 引用的继承管道读取。旧 Testnet 所有者继续接收原有的私有管道格式。
- 签名传输固定 HTTPS 环境、GET 路径、时间窗口和响应字节上限。Mainnet 与 Testnet 不能接收对方的绑定。Mainnet 检查当前 Bybit V5 的 UTA 字段、API Key 回显、子账户身份、到期状态、提现与划转权限。
- 预检验证 UTA 2.0 全仓模式、USDT 可用保证金、允许品种与完整持仓和挂单分页。回执仅包含脱敏状态、规则、金额和数量。 `order_submission_allowed` 固定为 `false`。

## 验证

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-mainnet-preflight --help` | 0 | 已安装的本地 CLI 入口可发现。 |
| `uv build --project python/apps/quant-engine --wheel` 与 `uv build --project python/packages/quant-execution --wheel`，输出到临时目录 | 0 | 检查了两份 wheel 内的预检和传输模块、CLI 注册项。 |
| `uv pip install --target <temporary> --no-deps <engine-wheel> <execution-wheel>` 后运行签名管道夹具 | 0 | 子进程从 wheel 安装目录加载包，预检成功且派发权限保持关闭。 |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_mainnet_preflight.py` | 0 | 17 项。签名夹具检查端点、分页、权限、证据、管道隔离和脱敏。其中成功与拒绝用例运行于独立进程。 |
| `uv run --project python --locked pytest -q python/packages/quant-execution/tests/test_bybit_{http_provider,preflight,projection,risk_reference}.py` | 0 | 55 项原有 Testnet HTTP、预检、投影和风险参考测试通过。 |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Ruff 和 Pyright 通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript、Host、Bundle 结构、生成 SDK 和工具链通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests --output-style=static` | 0 | 更新后的 Testnet Host 进程夹具通过类型检查。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 三份 API 契约匹配。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 的临时 Profile 通过安装、升级、回滚与卸载；合成数据保留。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（第一轮） | 1 | 742 项通过。Testnet 策略进程的 Host 预览在一轮集成测试中返回非成功结果。 |
| 单独复跑 `test_strategy_request_reaches_native_fill_and_recovers_without_a_new_grant` | 0 | 原用例通过。随后将此前状态测试已有的子进程输出排空机制复用于长时间多步骤的策略用例。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（最终轮） | 0 | 744 项通过。Testnet Host 预览、执行和重启回归均通过。现有依赖产生 331 条弃用警告。 |
| `pnpm run security:deps` | 0 | 未发现已知依赖漏洞。Python 扫描跳过 6 个可编辑工作区包。 |
| `pnpm run sbom` | 0 | npm CycloneDX 清单重新生成。 |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Python CycloneDX 清单重新生成。 |
| `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` | 0 | 36 个提交无检测结果。 |
| 工作区跟踪及未忽略的文本通过 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 无检测结果。 |
| `git diff --check` | 0 | 无空白错误。 |

## 剩余验收

实盘原生会话、私有流对账、持久启用授权、DSH `quant_enable_live_trading` 与最终派发尚待接入。所有 Mainnet 验证使用签名响应夹具；真实账户未调用。本阶段未迁移操作员数据库、提交或推送。

独立 BTCUSDT 冻结模型模拟盘仍在记录，已取得 12/45 个采样点。

[Mainnet 授权设计](../features/DESIGN_MAINNET_EXECUTION_AUTHORITY.md) ·
[Bybit V5 密钥字段](https://bybit-exchange.github.io/docs/v5/user/apikey-info)
