# 策略回测持久化验收

Alembic `0027_strategy_backtest_results` 在独立研究结果库增加一张追加式回测表，支持 PostgreSQL 和 SQLite。每份记录保留精确归档、策略版本、实现摘要、成本和连续原生成交证据。引擎重启后，策略中心按原身份读取报告。归档、成本或实现变更后会保留旧报告，并为新组合生成独立记录。 [设计](../features/DESIGN_DURABLE_STRATEGY_BACKTESTS.md) · [运维手册](../../docs/runbooks/engine-service.md#research-result-storage)

本次按 SDD 默认模式顺序完成数据层、研究 API、迁移兼容性和验收。同一比较的新增结果使用一个数据库事务。并发相同记录只保留一份，冲突记录使整个事务回滚。摘要校验覆盖存储正文和原生连续轨迹。迁移在独立临时数据库运行，保留已有的研究记录，并拒绝对有结果的表执行降级。

| 命令或验收 | 退出码 | 观察结果 |
| --- | ---: | --- |
| `uv run --project python --locked quant-engine-openapi --output contracts/openapi/quant-engine.v1.json`、`pnpm run sdk:generate`、`pnpm run build` | 0 | 生成契约记录已配置结果库的迁移或读写失败状态。DSH 策略报告仍使用原有结构。 |
| `uv run --project python --locked pytest -q -x --tb=short`，选择持久化、回测、Lab、迁移、命令账簿和账户对账测试 | 0 | 83 项通过，6 项按配置跳过。覆盖 K 线和市场事件重开读取、同名归档成本变更、并发去重、整批回滚、拒绝覆盖和删除、拒绝降级、损坏摘要，以及恢复升级前备份。首次测试把 SQLite 迁移返回的 `head` 别名当作具体版本断言，已改用显式版本并读取数据库确认。 |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline`、安装临时 DSH Web Bundle、Chrome Headless、`python -m quant_data.sqlite_recovery` | 0 | 使用独立市场库和结果库从 `0026_candidate_validation` 升级，保留原有研究记录。浏览器提交市场事件回测后关闭引擎，校验 SQLite 备份并恢复到新库。替换引擎读取相同报告，浏览器发起零次回测 POST。原生轨迹 SHA-256 为 `391c5a63c44f32c560028df46b12fff2358bda235254ed56274bc4f14364bfb8`，恢复前后相同。临时 Bundle 已卸载。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 构建、Bundle、类型、OpenAPI、SDK、密钥扫描及依赖扫描通过。默认 Python 回归 942 项通过，41 项按配置跳过，559 条依赖弃用警告。依赖扫描跳过六个 editable 工作区包。 |
| `uv sync --project python --locked --all-packages --all-groups --extra postgres --no-editable --offline` 和 `python -m pytest -q -x --tb=short`，运行 CI 的 33 个 PostgreSQL 选择器 | 0 | 独立 PostgreSQL 17.12 上 41 项全部通过，覆盖默认测试跳过的用例，产生 137 条依赖弃用警告。新测试覆盖两类回测重开与保留冲突，容器已清理。首次探针仍断言前一版的 31 个选择器数量，核对当前 CI 后修正并重跑。 |
| `python -m quant_data.migrations` 确认目标后升级，以及 `pg_dump --format=custom`、`pg_restore --exit-on-error` | 0 | 在独立 PostgreSQL 17.12 中升级保留原研究记录。两份引擎生成的原生回测经 PostgreSQL 写入后，恢复至新库并由研究服务直接读回。记录身份、正文摘要和原生轨迹摘要逐条匹配。备份 SHA-256 为 `73b68c114c72de88ae50322c4b9b1add15007d22f8d8a6475525e3329d05dfb8`。独立数据层探针也核对了完整正文。早期探针在原生依赖的冷启动阶段超时，预加载依赖并放宽探针启动时限后通过。两个临时 PostgreSQL 容器已清理。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | 官方 DSH 0.2.2-rc.5 验证了临时 Profile 安装、升级、降级、无效 Bundle 拒绝、卸载及用户状态保留。 |
| `pnpm run sbom` 与 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 | 重新生成并验证 CycloneDX 清单，覆盖 234 个 npm 和 100 个 Python 组件，本机文件地址检查通过。 |
| `uv lock --project python --check --offline` | 0 | 校验了 102 个锁定包。 |

真实账户签名 Testnet 验收、托管 CI 和发布仍待完成。
