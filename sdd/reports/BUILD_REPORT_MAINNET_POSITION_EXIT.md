# Mainnet 只减仓与平仓验收

2026-11-24（新加坡时间）。对应原始要求 §12 的 Nautilus 执行、§13 的保护和风险隔离、§14 的独立实盘授权。 [设计](../features/DESIGN_MAINNET_EXECUTION_AUTHORITY.md) · [操作手册](../../docs/runbooks/mainnet-reconciliation-owner.md)

## 交付

- `quant_reduce_mainnet_position` 由 DSH 为具体工具调用请求一次性审批。提示显示签名持仓和请求的 IOC 数量、限价及审批期限。所有者根据一向持仓确定方向，并在同一写事务中撤销开仓和保留批准。
- Alembic 0020 保留不可变预览、独立批准和唯一订单关联。签名仓位变动后恢复、证据中断、跨操作重复证明和新一代会话均要求重新审批。单次许可最多 120 秒并受启动器截止时间约束。
- 所有者在持仓、费用、精度、行情和原生缓存检查后，对同一请求身份持久派发一次。状态接口关联批准和原订单回执。原生传输异常进入待对账，原身份用于之后的确认。
- 主网 Profile 的只读状态卡显示开仓保护、对账、原生队列、急停和最近减仓。读取沿用认证的 Host 查询，响应设置 `Cache-Control: no-store`，显示最多保留 15 秒并尊重批准截止时间。

## 验证记录

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -xq python/packages/quant-data/tests/test_mainnet_position_exit.py` | 0 | 8 项通过。覆盖撤销、证据恢复、期限、单用审批跨操作防重放、同时派发、结果不明、等待期间的保护和历史保留。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq`，目标 `test_bybit_mainnet_exit_process.py`、`test_bybit_mainnet_emergency_process.py`、`test_bybit_mainnet_control_process.py`、`test_bybit_operator_exit.py` | 0 | 9 项通过。构建后的 DSH Host 和 Nautilus 沙盒验证部分减仓、全量平仓、急停、审批拒绝和撤销。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_mainnet_exit_process.py` | 0 | 后续 3 项通过。新增场景在最终派发时压低模拟盘口，产生部分成交。签名夹具随后报告剩余部分取消，所有者用原订单身份更新成交量并保留剩余持仓。 |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Ruff 通过，Pyright 无诊断。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript 构建、单测、Bundle、SDK 和工具链通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` 与 `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 四份 OpenAPI 契约与实现一致，Host 测试类型通过。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 在临时 Profile 注册新工具，验证升级、降级、错误包恢复及卸载，保留合成用户状态，交易所请求数为零。 |
| `uv build --project python --all-packages --wheel --out-dir <temporary>`、`uv pip install --target <temporary> --no-deps <wheels>` 与安装路径验证 | 0 | 六个 wheel 生成并安装。已安装包导出 Mainnet 路由，将临时 SQLite 从 0019 升到 0020，验证校验和，恢复至独立 0019 副本。两份数据库均通过完整性检查并保留合成记录。 |
| `pnpm run security:deps` | 0 | 未发现已知漏洞，Python 扫描跳过六个可编辑工作区包。 |
| `pnpm run sbom` 与 `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --output-style=static` | 0 | 分别记录 201 个 TypeScript 与 93 个 Python 组件，清单未包含本机文件路径。 |
| `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` | 0 | Git 历史未发现检测结果。 |
| `git ls-files -z --cached --others --exclude-standard` 枚举文本后送入 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 工作区文本未发现检测结果。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects` 与 `pnpm exec nx graph --file=<temporary>` | 0 | 识别 9 个项目。DSH 依赖 SDK 与协议包，Python engine 依赖五个 Python 工作区包，execution 依赖 data。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run-many -t build --graph=<temporary>` 与 `pnpm exec nx run-many -t typecheck --graph=<temporary>` | 0 | 读取任务依赖，核对 DSH 构建依赖 SDK 与协议包，以及 engine 与 execution 的 Python 类型检查依赖。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（首次） | 1 | 784 项通过。既有 Testnet 断线恢复测试的替换进程在 8 秒内未报告已连接。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_owner_process.py` | 0 | 替换进程沿用现有 20 秒冷启动预算，9 项通过，恢复断言保持原样。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（重跑） | 0 | 786 项通过，耗时 487 秒，现有依赖产生 331 条弃用告警。 |
| `node apps/dsh-plugin/test/client-paper.ts` 与 `node apps/dsh-plugin/test/client-mainnet.ts` | 0 | 共用观察夹具。验证了主网卡片的同源只读请求、急停和部分成交回执、过期、无效响应、超时与取消，既有模拟盘观察通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_mainnet_owner.py python/apps/quant-engine/tests/test_bybit_mainnet_exit_process.py` | 0 | 新构建 Host 的桥接无缓存响应、隔离账簿和三种减仓场景，6 项通过。 |
| `git diff --check` | 0 | 无空白错误。 |

开发轮修正了测试夹具输入。私有事件改用实际支持的订单事件类型。wheel 验证使用解析后的临时路径和已初始化的 SQLite 文件，并明确比较 0020 版本。部分成交夹具先用 Nautilus 撮合生成实际成交，再以签名报告提供 IOC 剩余量的终态。

## 剩余验收

真实交易所成交、真实 DSH 人机界面操作、外部挂单的独立处置权限和 §18 剩余界面仍待验收。测试使用模拟账户、组件渲染、Host 进程和 Nautilus 沙盒。BTCUSDT 前瞻模拟盘已记录 36/45 个样本和一次资金费结算，仍在运行。本轮未提交或推送。
