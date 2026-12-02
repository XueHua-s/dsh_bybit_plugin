# Testnet 策略成交反馈验收

2026-11-29。策略中心可按请求读取已经完整签名对账的终态成交。接口把成交关联到原始策略版本、评审摘要、市场状态和信号资金费率，并保留对账版本与摘要。手续费只合计明确以 USDT 报告的成交。滑点使用决策时的买一卖一中间价，按方向衡量实际成交均价的偏差。反向开仓使用自己的复核计划。 [需求](../features/DEFINE_TESTNET_STRATEGY_EXECUTION_EVIDENCE.md) · [设计](../features/DESIGN_TESTNET_STRATEGY_EXECUTION_EVIDENCE.md) · [使用说明](../../docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-execution-evidence)

模拟 Nautilus 订单的签名报告对应 `sma_cross@0.1.0`。买入 0.001 BTC，成交均价 10,000 USDT，手续费 0.006 USDT。决策中间价为 9,999.95 USDT，对应 0.05000025 bps 滑点。恢复 SQLite 备份并启动观察进程后，仍返回同一份证据。去掉旧版计划尚未保存的中价字段后，成交、手续费和对账摘要继续可读，滑点为未知。 [Bybit 成交字段](https://bybit-exchange.github.io/docs/v5/order/execution)

| 命令或操作 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked --no-sync pytest -q --tb=short`，选择 Bybit 对账、原生策略、反向计划和计划进程用例 | 0 | 32 项通过，1 项 PostgreSQL 实例单独验收。覆盖部分成交后取消、手续费返佣、缺少币种、费用冲突、跨账户、不完整快照、重启和反向双腿。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked --no-sync pytest -q --tb=short`，运行 SQLite 策略成交用例 | 0 | 编译 Host 经本机观察能力读取签名对账和成本。策略中心的渲染用例另行验证了展开时读取、未知值和取消请求。 |
| PostgreSQL 17 一次性容器运行 CI 的 38 个选择器，启用编译 Host 探针 | 0 | 47 项通过。原生策略成交及证据在 PostgreSQL 上经同一个 Host 路径读取。 |
| `uv sync --project python --locked --offline --all-packages --all-groups --no-editable` 后运行策略成交用例 | 0 | 三个变更的 Python 包从安装版 wheel 导入。SQLite、签名模拟回执和备份恢复通过。 |
| 读复原的临时账簿，移除内存中旧计划缺少的 `quote_mid_usdt` 再投影 | 0 | 保留成交及费用，决策中价与滑点为未知。只读复查原有账簿。 |
| 临时 SQLite 副本加入 50,000 条较晚的重复快照，再执行 50 次单请求读取和 `EXPLAIN QUERY PLAN` | 0 | 50,046 条合成快照仍找回最早的签名结算。确认使用会话与版本索引。本机读取中位耗时 0.70 ms，最慢 8.43 ms。 |
| `pnpm exec nx run quant-engine:openapi --skip-nx-cache`、`pnpm sdk:generate` 与 `pnpm build` | 0 / 0 / 0 | 新只读路由、运行时 Schema、SDK 和 Host 编译通过。 |
| 比对原始附件第 16 节和六份生成的 OpenAPI | 0 | 维持了 21 条原有方法与路径。新成交证据接口仅在 Testnet 契约中提供鉴权 GET。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`、`pnpm --dir apps/dsh-plugin pack` 与 `check-bundle.ts --archive` | 0 / 0 / 0 | 一次性 Profile 中官方管理器验证安装、升级、失败回滚、降级和卸载。归档保留声明、Host、Client 和 patch，SHA-256 为 `088d65b6dbc393c1b4ef00c816db9ba51935df52c4e80227fc793f72058169b3`。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache` 与 `uv lock --project python --check --offline` | 0 / 0 / 0 | CycloneDX 清单为 234 个 npm 与 107 个 Python 组件。Python 锁文件一致。 |
| `gitleaks dir --redact=100 --ignore-gitleaks-allow`，`git diff --check`，项目发现和源码行数检查 | 0 / 0 / 0 / 0 | 工作区及候选归档均无凭据发现。Nx 发现 9 个项目。683 个手写源码与测试文件均至多 500 行。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 最终 Python 回归 1015 项通过，47 项 PostgreSQL 实例由隔离套件运行。构建、类型、OpenAPI、SDK、DSH Host 和依赖审计通过。测试日志含 841 条第三方弃用警告。 |

策略持仓的资金费实收、损益及回撤仍需要逐仓归因。定期模型复核已有预测和离线执行证据，读取这批原生反馈并用于下一轮验证仍待实现。真实 Testnet 订单继续依赖已选账户通过签名预检。 [已有定期复核](BUILD_REPORT_SCHEDULED_MODEL_EVOLUTION.md) · [账户签名预检](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
