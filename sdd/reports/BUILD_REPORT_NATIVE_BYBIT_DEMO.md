# Bybit Demo 账户对账与 DSH 只读视图验收

2026-11-25（新加坡时间）。独立的 `quant-engine-demo` 经 Demo 私有凭证和签名 UID 校验启动，订阅 Demo 专用私有流，将对账写入独立会话。构建后的 DSH Host 使用生成 SDK 和同用户能力读取 Demo 状态、账户、持仓和挂单。账户视图在签名失败、断线或缺少当前世代证据时关闭。 [设计](../features/DESIGN_NATIVE_BYBIT_DEMO.md) · [运行手册](../../docs/runbooks/demo-reconciliation-owner.md)

迁移 `0023_demo_account_scope` 增加 Demo UID 的唯一约束。临时 SQLite 上使用保护升级工具制作备份，再按 SHA-256 恢复到独立文件。迁移前后的 Testnet 和 Mainnet 账户记录逐行相同。Demo 使用自己的 UID 锁、数据库锁以及带环境标记的凭证帧。 [Bybit Demo 官方接口](https://bybit-exchange.github.io/docs/v5/demo)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked quant-engine-demo --help`、`uv lock --check --project python` | 0 | 运行时 CLI 入口已安装到工作区环境，现有 Python 锁定清单可用。 |
| `uv run --project python --locked pytest -xq --tb=short`，目标 `test_bybit_demo_owner_process.py`、`test_demo_account_scope.py`、`test_runtime_order_metrics.py`、`test_migrations.py` | 0 | 17 项通过，涵盖签名私有流、本机能力、重连、失效封锁、备份恢复和 Alembic 元数据一致性。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 PYTEST_ADDOPTS='-x --tb=short' pnpm run python:test` | 0 | 整仓 806 项通过，用时 400.54 秒，含 331 条既有弃用警告。启动整仓命令时，Demo 夹具还未接入下行所列的 Host 探针，最终夹具单独执行。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq --tb=short python/apps/quant-engine/tests/test_bybit_demo_owner_process.py python/packages/quant-data/tests/test_demo_account_scope.py` | 0 | 最终 4 项通过。Demo 所有者进程经受控签名 REST 和私有流返回钱包、持仓及交易所挂单。真实构建的 Host 通过同用户能力读取，并拒绝 Testnet Profile 访问 Demo。OTLP 和进程输出不包含合成密钥、能力或会话标识。 |
| `uv run --project python --locked quant-engine-openapi --demo --output contracts/openapi/quant-demo.v1.json`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 生成 Demo 只读契约，现有四份和 Demo 契约均通过一致性检查。 |
| `pnpm --dir packages/ts/quant-api-client run generate`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 生成 SDK 的 Demo 类型及验证模式。TypeScript build、lint、单元、Bundle、SDK 和类型门禁通过。Demo Client 组件能读取本机视图并显示签名数据。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH `0.2.2-rc.5` 在临时 Profile 安装、升级、降级、拒绝无效升级及卸载。保留测试状态，交易所请求为零。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` | 0 | 315 个 Python 文件通过 Ruff 格式检查，Pyright 零错误。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py`、`pnpm run security:deps` | 0 | 双语 README 已更新。重新生成 201 个 npm 和 98 个 Python 组件的 SBOM。双依赖扫描均无已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'`、`gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 空白、36 个历史提交和未忽略的工作区文本检查通过。 |

首次进程测试的关停预期少计了一次私有流关闭时的世代围栏，退出 1。实测世代从启动时的 1 变为重连后的 2，关停后持久化为 3 且保持保护。调整测试以验证原有围栏。首次 TypeScript 测试类型检查也发现夹具的 CLI 参数在函数声明里失去类型收窄，改用断言后的闭包后通过。

当前阶段验证了 Demo 对账和只读 DSH 访问。真实 Demo 账户、原生下单撤单、订单恢复和已安装 Web Profile 的 Demo 面板仍待验收。Testnet 独立的账户归属及可用保证金证据仍待确认。整体目标尚未到提交和推送阶段。
