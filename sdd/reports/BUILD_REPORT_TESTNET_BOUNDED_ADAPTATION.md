# Testnet 策略受限调整验收

2026-11-29。原生 Testnet 所有者可以用定期复核中的签名反馈限制已批准策略的计划增仓。可信启动器在现有执行授权中明列标的、策略、当前审批修订和评审摘要、反馈周期摘要及最大年龄。参数切换还需要指定同一策略实现和信号时序下的历史已批准配置。 [验收条件](../features/DEFINE_TESTNET_BOUNDED_ADAPTATION.md) · [执行设计](../features/DESIGN_TESTNET_BOUNDED_ADAPTATION.md) · [配置说明](../../docs/runbooks/testnet-reconciliation-owner.md#bounded-testnet-strategy-adjustments)

原生计划先按既有净值、总敞口和周转约束完成组合分配，再对指定标的的新敞口应用乘数。备用参数只能缩小同方向增仓或令该标的观望。试验中将 BTCUSDT 的已分配目标从 12% 限制到 6%，ETHUSDT 的目标仍为 8%。已持仓的减仓和反向平仓沿用原生流程。当前人工指定优先，缺失、过期或不匹配的反馈继续用已批准的基线。运行中的所有者持有既有审批锁。停止该进程后可完成审批回滚，新启动须引用回滚生成的新修订。

权重进程验收中，相邻复核的归一化已实现收益由 +30 bps 降到 −10 bps。即使报告中的研究建议被构造为继续观察，所有者也能用保留的数值证据独立重算 −40 bps。Nautilus 沙箱把 20% 的计划增仓限制到 10%，成交 0.001 BTC。重启后使用原交易请求和两份反馈摘要查回同一条记录。参数验收通过既有候选回放、前向模拟和审批链生成两个修订。备用配置给出相反信号时，计划转为观望且没有创建委托。回滚生成新审批后，使用旧基线的授权在启动时被拒绝。

| 命令或操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `UV_OFFLINE=1 uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_strategy_adjustment.py` | 0 | 7 项通过，覆盖其它标的、减仓、反转、有效及过期反馈、未来时间戳、反馈缺失和状态错配。首次用例使用了高于总敞口的单标的上限，调整测试数据后通过。 |
| `UV_OFFLINE=1 uv run --project python --locked pytest -q`，选择两份调整用例且排除 PostgreSQL | 0 | 9 项通过。首次备用参数夹具使用默认配置，按候选规则拒绝，改用不同配置后通过。额外探针发现 SQLite URL 字符串会误解路径中的 `#`、`?` 和 `%`。改用结构化 URL 后，在含中文和特殊字符的路径上读到报告并确认 DDL 被拒绝。 |
| `uv sync --project python --locked --offline --all-packages --all-groups --no-editable`，用独立环境运行调整相关测试 | 0 / 0 | 六个边界模块确认由安装版 wheel 导入，9 项通过。 |
| PostgreSQL 17 隔离容器执行 CI 的 42 个选择器并启用 DSH Host 探针 | 0 | 51 项通过，含权重和参数两条验收路径、审批回滚、原生订单及读库事务只读校验。 |
| `pnpm exec nx run quant-engine:openapi`、`pnpm sdk:generate` | 0 / 0 | 生成 Testnet 计划和历史响应契约。策略中心显示调整状态、增仓乘数及备用参数的审批修订。 |
| `UV_OFFLINE=1 uv run --project python --locked python` 调用真实沙箱进程与 `node --input-type=module` 的编译 Host 探针 | 0 | Host 通过私有套接字读到 0.001 BTC 模拟成交对应的原始计划、20% 基线、10% 目标、−40 bps 变化和两份反馈摘要。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`、`pnpm --dir apps/dsh-plugin pack`、`check-bundle.ts --archive` | 0 / 0 / 0 | DSH 0.2.2-rc.5 官方管理器在隔离 Profile 验证安装、升级、无效包失败恢复、降级和卸载。合成用户状态和 OAuth 引用校验一致。候选归档 SHA-256 为 `86eb27169e83a52240bb13dcfbeb53f595ad3301ef840ed3dc2e54bd7bcd83f7`。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline` | 0 / 0 / 0 | 生成 234 个 npm 组件和 107 个 Python 组件的 CycloneDX 清单。锁定 Python 工作区含 109 个包。 |
| `gitleaks git --redact=100 --no-banner --ignore-gitleaks-allow`，对工作区和解包候选用 `gitleaks dir` 同样扫描 | 0 / 0 / 0 | 三次均无发现。工作区扫描约 89.07 MB，解包扫描约 4.43 MB。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects --json`、`pnpm exec nx graph --file=…`，核对产品源码行数 | 0 / 0 / 0 | Nx 发现 9 个项目和 9 条依赖边。699 个手写产品源码及测试最长 500 行。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 本地 1,030 项默认 Python 测试通过，51 项 PostgreSQL 用例由独立容器覆盖。Bundle、SDK、OpenAPI、编译 Host、静态检查及依赖审计通过。`pip-audit --skip-editable` 跳过 6 个本仓自己的 editable 包，Python 测试输出 893 条弃用警告。 |
| 最后的兼容性复验执行 `pnpm run python:lint`、`pnpm run python:typecheck`、`pnpm openapi:check`、`pnpm sdk:check`、`git diff --check` 和计划、历史、调整领域及进程相关的 `pytest -q` | 0 / 0 / 0 / 0 / 0 / 0 | 无调整记录时省略对应字段，保持旧 SDK 接受的响应结构。SQLite 及领域回归 20 项通过，隔离 PostgreSQL 进程回归 3 项通过。安装版 wheel 和编译 Host 同步复验。 |

本轮启用调整的运行均使用隔离 Testnet 沙箱与模拟签名账户。现有 Desktop Profile 指向此前的已装归档，候选只在隔离 Profile 安装。已选 Bybit OAuth 子账户需要通过 IP 白名单、权限及可用保证金预检，才能完成实际 Testnet 下单和签名对账。 [账户交接与预检](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
