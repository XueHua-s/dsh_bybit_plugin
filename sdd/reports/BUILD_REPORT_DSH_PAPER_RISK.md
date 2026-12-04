# DSH 内部模拟盘风控验收

2026-11-24（新加坡时间）。原始 §18 的 Demo 风控页现已连接内部模拟所有者。订单准入和观察侧共用保守估值，汇总多空敞口、订单预留及日亏损和回撤。过期报价不提供当前敞口，历史权益参考和风险记录仍可查阅。账户无需交易所凭证。 [设计](../features/DESIGN_DSH_PAPER_RISK.md)

`0021_paper_equity` 在独立 SQLite 中升级，并通过查询确认新表和拒绝历史索引。此版本为新会话原子初始化基准。已存在的会话保留仓位、现金和历史记录，缺少基准时保持无值。已有保护事件以会话序号显示。升级前的备份通过业务恢复函数恢复到另一文件后查询，验证旧版本、现金和保护事件。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | TypeScript 构建、契约、静态检查及面板测试通过。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` | 0 | Python lint、格式和类型检查通过。 |
| `uv run --project python --locked pytest -q python/packages/quant-data/tests/test_paper_equity.py python/apps/quant-engine/tests/test_paper_risk_read.py python/packages/quant-execution/tests/test_bybit_runtime.py` | 0 | 8 项通过，30.40 秒。包含 UTC 跨日、重启保护、迁移备份恢复、只读权限、持仓、预留、过期报价和风险否决。 |
| `uv run --project python --locked pytest -q` 对 `test_admission.py`、`test_paper_risk_read.py`、`test_paper_process.py`、`test_paper_equity.py`、`test_migrations.py`、`test_command_ledger.py`、`test_reconciliation_store.py` | 0 | 81 项通过，98.36 秒。涵盖真实合成进程、关闭和重启、SQLite 迁移恢复及已有账簿行为。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short` 对 `test_bybit_mainnet_control_process.py`、`test_paper_capability_process.py`、`test_bybit_runtime.py` | 0 | 12 项通过，28.09 秒。使用构建后的 Host、隔离账户夹具和模拟进程。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 PYTEST_ADDOPTS='-x --tb=short' pnpm run python:test` | 0 | 整仓 795 项全部通过，389.31 秒。含 331 条 Starlette 和 Pandas 弃用警告。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 四份已生成 OpenAPI 与实际 FastAPI 路由一致。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH `0.2.2-rc.5` 官方临时 Profile 安装、升级、失败恢复、降级、卸载及合成历史与配置保留通过。 |
| `dsh plugin --profile web add <packed-bundle>`、临时 `dsh --profile web --patch <synthetic-overlay> --no-open --host 127.0.0.1 --port 0`、Chrome Headless、`dsh plugin --profile web remove @bybit-quant/dsh-plugin` | 0 | 浏览器观察到真实内部模拟进程的 50 USDT 持仓、UTC 基准和 `max_order_size` 拒绝原因。未登录请求返回 401，界面同时显示 AI 模拟限额。Prod Profile 未参与。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py`、`pnpm run security:deps` | 0 | 201 个 npm 与 93 个 Python 组件。依赖检查未发现已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'`、`gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 历史 36 个提交与约 8.26 MB 工作区文本通过检查。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx graph --file=/tmp/bybit-paper-risk-nx-graph.json` | 0 | 发现 9 个项目，验证了引擎到 Python 包、执行包到数据包、插件到 TypeScript SDK 和契约的依赖边。 |

首次迁移探针传入未初始化的临时文件，退出 1。改用显式初始化的 SQLite，并通过读取 Alembic 版本和索引列验证迁移。修正仅用于测试夹具，生产迁移继续拒绝空文件。

首轮 `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` 使用了仍在修正的数据库夹具，退出 1，790 项通过、5 项失败，用时 891.29 秒。两项失败来自未初始化的 SQLite 文件。其余三项分别是原生所有者响应超时、Mainnet 沙箱重启后等待状态超时，及模拟进程的启动失败路径超时。最终代码的 81 项定向回归覆盖了修正后的 SQLite 夹具，12 项进程复跑覆盖了三项超时，最终整仓复跑通过全部用例。

Testnet 已鉴权读取账户、钱包、持仓和挂单。交易所实单生命周期及远端发布仍待完成。 [Testnet 读取记录](BUILD_REPORT_TESTNET_READONLY_PREFLIGHT_2026-11-19.md)
