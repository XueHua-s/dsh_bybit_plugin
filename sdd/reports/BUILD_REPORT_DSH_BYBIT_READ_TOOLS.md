# DSH Bybit read tools build report

2026-11-23. This increment implements the six named Bybit reads in §17 and their part of AT-027. [Design](../features/DESIGN_DSH_BYBIT_READ_TOOLS.md)

Public calls use a fixed market origin without resolving credentials. Signed calls use the configured Host credential source and account origin. Each operation is a GET. The new tools declare closed success and error schemas and return scoped facts, exact decimal strings and page continuation where available. Both README files document the named entry points and environment routing.

## Verify Gate

| Command | Exit | Result |
| --- | --- | --- |
| `node apps/dsh-plugin/test/bybit-read-tools.ts` | 0 | Host fixture tested all six entry points and each market data variant, response schemas, routing, missing credentials, cancellation, invalid input, malformed venue replies and pagination. An initial run exited 1 because it assumed credential variable names absent from the fixture configuration. The fixture config now declares independent mock names for each environment. |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` and `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests` | 0 | Workspace build, lint, source and test typechecks, mocked tests, Bundle and SDK verification, and Git tooling checks passed. |
| `env -i PATH="$PATH" LANG=C.UTF-8 node --input-type=module` with a temporary Host, a Testnet-only fetch guard, and registered public tools | 0 | Eight real Testnet cases passed. They covered server time, linear and filtered spot catalogues, and all five data kinds for BTCUSDT. The guard required unsigned HTTPS GET to the Testnet origin. |
| `env -i PATH="$PATH" HOME="$HOME" LANG=C.UTF-8 pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | Official DSH 0.2.2-rc.5 installed 1.4.5, hot-upgraded to synthetic 1.4.6, restored it after rejecting the broken 1.4.7, and uninstalled. All six named reads registered and stopped with the Host. The installed read tool rejected unsupported input. CLI downgrade and removal worked. User-state fixture hashes were preserved. No exchange requests occurred. |
| `pnpm run security:deps`, `pnpm run sbom`, `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | Both SBOMs regenerated. No known dependency vulnerabilities reported. Python skipped six editable workspace distributions. |
| `git diff --check` and `gitleaks git --no-banner --redact --log-opts='--all'` | 0 | No whitespace errors or detected history leaks. A separate `gitleaks stdin --no-banner --redact` scan on tracked and non-ignored untracked text also exited 0. |

## Open acceptance

Signed account, position and order cases use Mock credentials and responses. Authenticated exchange reads with a provisioned Testnet account remain unverified in this increment. See the [market analysis increment](BUILD_REPORT_DSH_MARKET_ANALYSIS_TOOLS.md) for the next group. Strategy, research and trading tools require their own acceptance. The active Profile and remote release were untouched. The independent BTCUSDT paper retry was still recording at the time of this check.

## 2026-11-29 兼容账户工具与错误隔离

旧入口 `bybit_account` 的四个视图现使用校验后的签名账户字段和封闭的输出 Schema。`key` 视图保留账户类型、访问模式、IP 绑定状态、受支持的权限以及到期证据。传输边界仅返回固定错误及可用的整数业务代码。备注、账户标识、IP 地址、密钥材料及上游错误原文都排除在 Agent 响应之外。 [安全设计](../features/DESIGN_DSH_BYBIT_READ_TOOLS.md#兼容账户工具和签名错误边界)

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `node apps/dsh-plugin/test/bybit-account-boundary.ts` | 0 | 检查闭合响应、旧余额回退、数值兼容格式、无可用余额的 `null`、仓位与订单的品种范围。分别验证异常签名响应、连接异常、读取响应体异常与畸形信封。合成凭证、地址与备注均不出现在工具结果及底层异常投影中。 |
| `node apps/dsh-plugin/test/bybit-read-tools.ts`、`node apps/dsh-plugin/test/trade-cutover.ts`、`pnpm typecheck:tests` | 0 / 0 / 0 | 原有签名和公开读取回归、98 项交易入口兼容检查及严格测试类型检查通过。 |
| `pnpm --dir apps/dsh-plugin pack`、`check-bundle.ts --archive`、工作区与解包 Gitleaks 扫描 | 0 | 测试候选 Bundle SHA-256 为 `ee371a1f4e11ee5c8acfeb7d225da04b2e36974279735e27c6bb3846548a71ec`。包内 70 个 JavaScript 文件与编译产物逐字节一致。工作区和解包扫描均无凭据命中。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方管理器通过安装、升级、失败恢复、降级和卸载。安装版 `bybit_account` 使用合成托管 OAuth 授权验证成功字段及签名失败响应，状态保留检查通过。 |
| `dsh plugin --profile sdk add <archive>`、`dsh --profile sdk --patch <overlay>`、官方卸载 | 0 | 在安装版调用正常 `bybit_account`。沿用现有 OAuth 选定的 Testnet 授权执行四笔签名 GET，核对密钥、余额、BTCUSDT 仓位和挂单。受限报告显示密钥可写、IP 未绑定、统一账户可用余额未见正值，BTCUSDT 无仓位和挂单。SDK 确认退出，授权文件前后校验一致。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 | 首轮通过 Bundle、TypeScript、Python 静态检查、OpenAPI 和依赖扫描。Python 1,033 项通过、53 项跳过，三项本机模拟交易进程用例等待启动或 HTTP 响应超时。 |
| 下列三项原生测试复跑 | 1 / 0 | 原测试在高负载期间复现超时。修正后 3 项全部通过。三个测试复用现有冷启动时限，策略计划用例在验证 HTTP 请求期间持续读取进程输出，避免管道写满。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 测试修正后在最终工作树通过完整检查。Python 1,036 项通过、53 项跳过。依赖扫描未报告已知漏洞。 |
| `git diff --check`、`git ls-remote --exit-code --heads origin refs/heads/codex/bybit-ai-quant-sdd` | 0 / 0 | 差异空白检查通过。远端分支与本地基线均为 `52537755cbe50eedcc8c226d69497767134d6292`。 |

```sh
UV_OFFLINE=1 BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short \
  'python/apps/quant-engine/tests/test_bybit_strategy_adjustment_process.py::test_adjusted_weight_reaches_native_fill_and_recovers_the_authorized_plan[sqlite]' \
  'python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py::test_strategy_request_reaches_native_fill_and_recovers_without_a_new_grant[sqlite]' \
  'python/apps/quant-engine/tests/test_bybit_strategy_plan_process.py::test_strategy_plan_binds_operator_roster_public_closes_reconciliation_and_entry_latch'
```

实际签名验收覆盖所列读取和 BTCUSDT 的范围。上轮原生预检仍要求绑定 IP，收窄权限及具备正的可用测试保证金。账户的真实 Testnet 下单、对账和最终发布待准入。 [实际签名读取记录](evidence/dsh-bybit-account-boundary-2026-11-29.json) · [原生账户预检](BUILD_REPORT_DSH_SETTINGS_DASHBOARD.md#2026-11-29-真实-testnet-oauth-权限诊断)
