# 定期复核接入 Testnet 反馈

2026-11-29。定期复核现可通过 Testnet 所有者的私有观察套接字，读取同一标的的签名持仓和结算结果。报告将实际损益、资金费、手续费、入场滑点和抽样回撤，与冻结模型的预测误差一同保存。签名反馈按策略、版本、评审摘要和开仓市场状态分组。相邻窗口均达到覆盖和样本门槛时，以入场名义额归一化净损益后比较。 [需求](../features/DEFINE_TESTNET_SCHEDULED_FEEDBACK.md) · [实现设计](../features/DESIGN_TESTNET_SCHEDULED_FEEDBACK.md) · [运行说明](../../docs/runbooks/strategy-research-approval.md#include-signed-testnet-strategy-feedback)

持仓按平仓时间入窗。策略中心和默认复核向前读取最多 24 小时开仓证据。落在窗口外的平仓继续留在其对应窗口内，缺证平仓显示未归因。复核证据沿用现有数据库、授权与恢复入口。

隔离 CLI 试验使用实际私有能力握手和本机 Testnet HTTP 服务。构造的相邻两窗中，同组净损益率由 +30 bps 降至 −10 bps，报告记为退化并建议复核参数。首次数据源失败后，原窗口重新执行。备份后的报告保留完整的来源数据和对应摘要。另一条 Nautilus 签名夹具路径比较了跨窗前后对同一持仓的归因。

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q --tb=short` 执行定期复核、分组、签名持仓和持仓归因用例，SQLite 默认组 | 0 | 7 项通过。覆盖只读能力、会话错配、窗口缺证、相邻策略匹配、开仓跨窗、已存模型策略恢复，以及旧配置摘要。 |
| 从安装版 wheel 运行 `model-schedule`、`--status`、`model-evidence`，连接隔离 Testnet 观察服务 | 0 | 第一次模拟公共行情失败退出 1。重试写入第一窗，第二窗给出 −40 bps 的变化。状态和完整报告重读一致。 |
| `uv sync --project python --locked --offline --all-packages --all-groups --no-editable` 与启用 Host 探针的安装版测试 | 0 / 0 | 3 项通过，覆盖定期复核、临时账簿和复原，以及编译 DSH Host 对跨窗持仓的读取。关键模块从安装版 wheel 导入。 |
| PostgreSQL 17 隔离容器执行 CI 的 40 个选择器，启用编译 Host 探针 | 0 | 49 项通过。签名持仓、跨窗读取和定期复核报告均在 PostgreSQL 复验。 |
| 安装版在临时 SQLite 账簿读取 34,561 条构造快照 | 0 | 读取一天回溯和一天报告窗口。报告窗口完成 86,400,000 ms 的覆盖，本机用时 0.474 秒。 |
| `pnpm exec nx run quant-engine:openapi`、`pnpm sdk:generate`、`pnpm build` 和 `pnpm sdk:test` | 0 / 0 / 0 / 0 | 生成契约与 SDK 核验开仓时间边界、跨窗平仓及观察范围。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`、`pnpm --dir apps/dsh-plugin pack`、`check-bundle.ts --archive` | 0 / 0 / 0 | 官方管理器在隔离 Profile 验证安装、升级、拒绝无效 Bundle 后恢复、降级及卸载。归档 SHA-256 为 `557d11f41519baca1fe817d4513693e1f732046c64f1303ebb6fda0c3ade1829`。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline` | 0 / 0 / 0 | npm 和 Python CycloneDX 清单已生成并核对锁文件。 |
| `gitleaks dir --redact=100 --ignore-gitleaks-allow` 对工作区及解包后的候选运行 | 0 / 0 | 工作区扫描约 88.74 MB，解包后候选扫描约 4.41 MB，两次均无发现。 |
| 核对源码行数、测试路径和六份 OpenAPI，运行 `nx show projects` 及 `git diff --check` | 0 | 695 个产品源码与测试文件均在 500 行以内。Nx 发现 9 个项目。绩效查询和开仓回溯仅由 Testnet 观察契约声明。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 1,021 项默认 Python 测试通过。49 项 PostgreSQL 案例由独立套件完成。Bundle、OpenAPI、SDK、静态检查及两套依赖审计通过。日志有 853 条第三方弃用警告。 |

签名复核结果可用于后续受限调整。组合分配实测显示，在归一化前压低单一标的候选权重会使其它标的目标上升，后续调整需要核验每个标的和既有授权边界。真实 Testnet 订单仍依赖所选 OAuth 子账户通过预检。 [受限调整设计](../features/DESIGN_TESTNET_BOUNDED_ADAPTATION.md) · [账户签名预检](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
