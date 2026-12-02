# Testnet 策略切换与 DSH 展示验收

2026-11-29。原生计划器使用同一 Testnet 会话的持久选择历史。Alembic `0030_strategy_selection` 从历次初始计划和反向复核计划重建每个品种的最近版本与切换时间。提交计划时，在同一事务中更新该品种。相同版本续用和放弃选择均保留起始时间。只读预览使用同一规则。候选先通过当前市场状态和置信度筛选，然后按已有 15 分钟冷却和 0.05 分数门槛判断是否切换。 [设计](../features/DESIGN_TESTNET_SELECTION_HISTORY.md)

策略中心显示当前指定版本、到期时间、最近已提交的计划及订单回执。页面通过原有观察能力获取数据。设置页说明本机 Testnet 引擎使用已授权的 Bybit 子账户。 [操作手册](../../docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-activation)

| 命令或操作 | 退出码 | 结果 |
| --- | ---: | --- |
| 运行策略选择、组合、原生 Testnet 进程和 SQLite 迁移的 92 个用例 | 1 | 90 项通过，1 项 PostgreSQL 用例在本地门跳过。原有 Node 恢复探针期待重新选型，实测恢复结果为延续同一版本。更新断言后复验。 |
| `pnpm run python:lint` 与 `pnpm run python:typecheck` | 0 / 0 | Ruff、格式和 Pyright 通过。 |
| `node apps/dsh-plugin/test/client-strategy-center.ts`、`node apps/dsh-plugin/test/client-settings.ts` 和 `node apps/dsh-plugin/test/bybit-read-tools.ts` | 0 | 刷新后显示指定版本和自动选择状态；拒绝跨代次展示；验证 OAuth 设置用词、工具和输出结构。 |
| 使用一次性 PostgreSQL 17 容器执行 CI 的 37 个选择器，启用 `BYBIT_QUANT_TESTNET_HOST_PROBE=1` | 0 | 46 项通过。由历史计划恢复版本与反向复核时间，通过降级重建同一状态。实际编译的 Host 从原生进程取得指定版本。 |
| `UV_OFFLINE=1 uv build --project python --all-packages --wheel` 与 `uv pip install --target … --offline --no-index --no-deps` | 0 / 0 | 六个 wheel 构建并隔离安装。六份 OpenAPI 仍一致。通过 wheel 将临时 SQLite 从 `0029` 升至 `0030`，验证备份生成。 |
| `DSH_BIN=… pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方管理器在临时 Profile 完成安装、升级、失败恢复、降级和卸载。合成用户状态与 OAuth 记录通过保留校验。 |
| `pnpm --dir apps/dsh-plugin pack`、`bundle:check --archive`、官方 Web Profile 安装与卸载、`gitleaks dir --redact` | 0 | 检查正式归档的声明、Host、Client 和 patch。已安装的 Web 进程拒绝未认证和跨源请求，经会话认证的策略中心、Agent 状态和决策接口通过。OAuth 返回官方 Testnet 授权链接，同一请求可重试并取消。归档扫描无凭据发现。 |
| `pnpm exec nx show projects --json`，`pnpm exec nx graph --file=…` 与 `dsh plugin --profile desktop list` | 0 | 发现九个工程和实际依赖边。桌面实际安装版本为 1.4.6。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache` 与 `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts=--all` | 0 | 重新生成 CycloneDX 清单，扫描 37 个 Git 提交未报告凭据。 |
| 对照 DSH 官方标签的源码字节、扫描工作区手写源码与测试、执行 `git diff --check` | 0 | 根目录两个未引用的副本与官方源码完全相同。移除副本并提取 Bybit 工具测试的结构断言后，673 个手写源码与测试文件均至多 500 行。 |
| `quant-engine-health --capability-socket <已安装监听端点>` | 0 | 当前桌面连接的公开 Testnet 行情进程返回 `ready`。 |
| 独立 SQLite 所有权复现与修复后复跑 | 1 / 0 | 切换代次后旧进程曾能保存该选择。修复后使用同一账户行锁核验代次与开仓控制，旧计划和选择投影均保持无写入。 |
| PostgreSQL 17 的选择投影、SDK 激活和丢失执行所有权三项定向校验 | 0 | 3 项通过。新代次与冻结分别拒绝旧计划写入，当前版本与原计划历史保留。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py::test_native_restart_reconciles_original_fill_without_rearming_execution` | 0 | 修正选择原因和 Host 恢复状态的映射后，原生重启、已提交回执和 Host 已保留策略的验收通过。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 / 1 / 0 | 修正 DSH 测试桩返回类型和选择原因映射后，最终全仓复验通过，Python 996 项通过，46 项 PostgreSQL 用例独立运行。依赖审计未报告已知漏洞。 |
| `pnpm nx affected -t build --base=HEAD` 与 `uv lock --project python --check --offline` | 0 / 0 | 受影响构建任务通过，Python 锁文件一致。 |

当前产品工作树仍在候选验收。真实 Testnet 下单与对账依赖合格的账户权限、IP 绑定及资金状态。 [真实账户预检](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
