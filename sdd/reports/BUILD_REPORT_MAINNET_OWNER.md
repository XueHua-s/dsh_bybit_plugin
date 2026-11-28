# Mainnet 持续账户对账验收

日期 2026-11-23。对应 §12 的实盘前置条件、§14 的环境隔离、§17 的账簿查询和 §20 的状态监控。此阶段完成 [Mainnet 授权设计](../features/DESIGN_MAINNET_EXECUTION_AUTHORITY.md) 中的账户所有者和观察阶段。签名凭证、交易所响应和私有事件均为合成夹具，迁移与 Bundle 生命周期在临时环境中验证。

## 行为

- `quant-engine-mainnet-owner` 绑定独立的凭证管道和全球 Bybit Mainnet。签名只读预检通过后，进程按同一用户及 Bybit UID 持有账户锁，独占其数据库，订阅私有订单与成交事件，持续核对余额、持仓与挂单。第二个进程即使使用另一个数据库也无法接管同一 UID。
- 断线推进世代。私有事件和签名快照写入持久账簿，重启保留历史，旧世代快照无法用于新世代。运行状态公开世代、对账版本、事件积压、重连次数、CPU、峰值 RSS 和对账延迟。SIGTERM 关闭观察端口和私有会话。
- Alembic 0016 增加 Mainnet UID 唯一约束。对账仓储固定绑定环境，Testnet 的原有证据摘要和激活路径保持兼容。配置好的 DSH live Profile 通过独立的本机只读能力查询 Mainnet 组合、持仓和订单。状态与账簿报告对账完整性，订单派发权限固定关闭。

## 验证

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -q python/packages/quant-data/tests/test_reconciliation_store.py python/packages/quant-data/tests/test_migrations.py` | 0 | 33 项。验证环境隔离、Mainnet UID 重复拒绝、旧 Testnet 审计证据保留及临时数据库升级和降级。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript、Host、生成 SDK 和 Bundle 构建验证通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests --output-style=static` | 0 | 全部 DSH 测试 TypeScript 编译通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 四份 OpenAPI 契约与实现一致。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects --json` | 0 | Nx 发现 9 个应用与包。 |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Ruff 检查与格式通过，Pyright 无错误或警告。 |
| `npm view @deepseek-ai/dsh dist-tags --json --registry=https://registry.npmjs.org/` | 0 | 官方 npm 的 `latest` 为本次运行的 0.2.2-rc.5，0.2.3-alpha.2 在单独的 `alpha` 标签。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 临时 Profile 验证安装、升级、降级、失败回滚和卸载，合成资料保留，交易所请求数 0。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（第一轮） | 1 | 745 通过，3 项 Paper 测试失败。Mainnet 两项进程测试均通过。 |
| `uv run --project python --locked pytest -xq python/packages/quant-execution/tests/test_paper_runtime.py::test_native_market_fill_and_fixture_precision_normalization python/apps/quant-engine/tests/test_research_paper_trial.py`（隔离复跑） | 0 | 7 项通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（最终轮） | 0 | 748 项通过。Mainnet 独立所有者、DSH 只读 Host 探针、Testnet 与 Paper 进程回归通过。现有依赖产生 331 条弃用警告。 |
| `uv build --project <package-root> --wheel --out-dir <temporary> <package-root>` | 0 | 引擎、执行与数据的 wheel 均构建成功。读取 wheel 验证所有者 CLI 注册、执行契约与 Alembic 0016 已打包。 |
| `uv pip install --target <temporary> --no-deps <engine-wheel> <execution-wheel> <data-wheel>`，从该安装路径加载包并调用所有者 `--help` | 0 | 三个包从 wheel 安装路径加载，CLI 显示账户、数据库和可选观察端口参数。 |
| `pnpm run security:deps` | 0 | 未发现已知依赖漏洞。Python 审计跳过 6 个可编辑工作区包。 |
| `pnpm run sbom` | 0 | 重新生成含 201 个 npm 组件的 CycloneDX 清单。 |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | 重新生成 Python CycloneDX 清单。 |
| `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` | 0 | 扫描 36 个提交，无检测结果。 |
| `git ls-files -z --cached --others --exclude-standard` 枚举文本并送入 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 扫描约 7.35 MB 工作区文本，无检测结果。 |
| `git diff --check` | 0 | 无空白错误。 |

首次 DSH 跨进程观察集成运行返回了一次账簿不可用，每轮对账开始时先清空了上一份已提交的证据。调整后，只有同一世代内仍有效的已提交证据能在下一轮查询期间继续提供。单独复跑时，Mainnet 状态与三个只读工具均通过。

全量 Python 第一轮中，两个 Paper 用例的原生进程没有在五秒内完成启动，另一个独立资金费测试在第一份证据写入前跨过了夹具的四秒结算窗口。原生进程改用独立的 15 秒默认启动期限，指令和清理期限仍按原配置。测试夹具将资金费窗口调整为 20 秒，仍验证实际派发、结算、现金和证据。

## 剩余验收

带世代的持久授权、Nautilus 实盘写入和 DSH `quant_enable_live_trading` 仍待接入。当前 Mainnet 观察面包括 CLI、DSH 账簿工具和状态路由。真实 Mainnet 未连接，操作员数据库未迁移，本阶段未提交或推送。

独立 BTCUSDT 模拟盘继续记录，已取得 17/45 个观察点。它沿用启动时的代码和数据库结构。

[操作手册](../../docs/runbooks/mainnet-reconciliation-owner.md) ·
[Bybit 私有 WebSocket](https://bybit-exchange.github.io/docs/v5/ws/connect)
