# Testnet 策略持仓绩效验收

2026-11-29。Testnet 观察服务和 DSH 策略中心提供按标的及 UTC 时间窗的已平仓策略损益。对账链保存签名现金流、资金费和交易费明细，后一轮对账回读确认明细后才进入归因。同一持仓的每次加仓须关联到同一策略版本和评审。独立决策或人工平仓的现金流仍归到该持仓的开仓策略。 [需求](../features/DEFINE_TESTNET_POSITION_OUTCOMES.md) · [设计](../features/DESIGN_TESTNET_POSITION_OUTCOMES.md) · [运行手册](../../docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-position-performance)

Nautilus 沙盒由 `sma_cross@0.1.0` 开仓，签名夹具报告资金费与人工平仓。SQLite 备份恢复后的毛损益为 1 USDT，资金费 −0.004 USDT，手续费 0.0081 USDT，净损益 0.9879 USDT。六个签名标记价样本对应 1.006 USDT 最大采样回撤。闭环保留策略评审摘要和两端对账版本。 [Bybit 流水字段](https://bybit-exchange.github.io/docs/v5/account/transaction-log)

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `pytest -q` 执行流水解析与持仓归因用例 | 0 | 11 项通过。覆盖余额链、旧合计、明细变更或缺失、同毫秒成交、混合策略、部分平仓、空头反向入场、返佣和回撤样本缺失。 |
| `uv sync --project python --locked --offline --all-packages --all-groups --no-editable` 后运行 SQLite 持仓绩效进程用例，启用 `BYBIT_QUANT_TESTNET_HOST_PROBE=1` | 0 / 0 | 从安装版 wheel 导入三个 Python 模块。Nautilus 沙盒经签名夹具完成端到端归因，编译 Host 通过只读能力读取结果，SQLite 备份恢复返回相同持仓。 |
| PostgreSQL 17 隔离容器按 CI 的 39 个选择器运行两组测试，启用编译 Host 探针 | 0 / 0 | 26 与 22 项通过。PostgreSQL 储存的签名模拟结果通过同一个 Host 查询。 |
| 安装版查询含 17,281 条人工构造对账记录的临时 SQLite | 0 | 一次查询覆盖 86,400,000 ms，本机用时 0.301 秒。该用例衡量日窗读取路径。 |
| 安装版回放 1,000 段固定种子的人工构造多空流水 | 0 | 每段净损益均与签名现金变动之和相同。无标记价样本时回撤为空。 |
| `pnpm exec nx run quant-engine:openapi`、`pnpm sdk:generate` 与 `pnpm build` | 0 / 0 / 0 | 六份规范核对通过。新增 GET 限于 Testnet，使用观察能力。SDK 校验会话、标的、窗口、覆盖和响应结构。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`、`pnpm --dir apps/dsh-plugin pack` 与 `check-bundle.ts --archive` | 0 / 0 / 0 | 官方 0.2.2-rc.5 管理器在一次性 Profile 验证安装、升级、无效 Bundle 回滚、降级及卸载。OAuth 与用户状态夹具摘要一致。候选包 SHA-256 为 `f405732b32cfabe255c23237f2301c79aa257c19d0704fcc58bba34a87d23f09`。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline` | 0 / 0 / 0 | npm 与 Python CycloneDX 清单分别包含 234 和 107 个组件。 |
| `gitleaks dir --redact=100 --ignore-gitleaks-allow`、`git diff --check`、Nx 项目与产品源码核对 | 0 / 0 / 0 | 工作区和候选归档的脱敏扫描均无发现。Nx 识别 9 个应用与包。692 个手写产品和测试源码文件均在 500 行以内。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 最终 Python 回归 1,019 项通过，48 项 PostgreSQL 实例由隔离套件执行。类型、Bundle、OpenAPI、SDK 与 DSH 测试通过。npm 和 Python 审计无已知漏洞发现。全仓日志含 841 条第三方弃用警告。 |

查询最多覆盖 24 小时。超出时间窗的持仓完整性、历史缺失的流水明细和无法归因的变化在界面上通过覆盖与归因状态体现。回撤以可验证的签名标记价和期末已实现值计算。缺失签名样本时回撤显示未知。

定期模型复核仍需读入这批原生结果，并共同评估预测误差与策略稳定性。已批准权重和参数的受限自动调节仍待验收。真实 Testnet 订单验收依赖当前选定 OAuth 子账户通过账户预检。 [模型复核](BUILD_REPORT_SCHEDULED_MODEL_EVOLUTION.md) · [账户签名预检](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
