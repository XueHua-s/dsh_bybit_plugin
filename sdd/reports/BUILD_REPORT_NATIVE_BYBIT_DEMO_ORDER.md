# Bybit Demo 原生 IOC 下单与回执恢复验收

2026-11-25（新加坡时间）。Demo 所有者可通过独立的启动授权派发一笔 IOC 限价订单。下单前核对签名账户、精度、保证金、风险限制、当前对账与入口版本。凭证带资金划转权限时，启动器拒绝创建原生交易节点。Demo 的费率来源为授权中审核过的压力估算上限。 [设计](../features/DESIGN_NATIVE_BYBIT_DEMO.md) · [Demo 运行手册](../../docs/runbooks/demo-reconciliation-owner.md)

沙箱提交一笔 Demo 订单后，夹具暂缓交易所成交报告并模拟原生连接故障。旧能力撤销、新世代对账、原始命令和 Client Order ID 保留。恢复签名报告后，构建后的 DSH Host 经 `quant_get_demo_order` 读回同一笔成交。重放同一请求不再启动原生交易节点。另一用例记录风险否决及对应计数，账本无派发事件。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq --tb=short`，目标 Demo 读取、Demo 下单与 Demo 账户迁移测试 | 0 | 8 项通过。含跨环境授权、审核费率、资金划转权限拒绝、原生下单、风险否决、断线及回执恢复、DSH Host 鉴权与重放防护。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 PYTEST_ADDOPTS='-x --tb=short' pnpm run python:test` | 0 | 整仓 810 项通过，用时 444.64 秒，含 331 条既有弃用警告。最终 Demo 成交回执通过构建后的 DSH Host 读取。 |
| `uv run --project python --locked pytest -xq --tb=short`，目标 `test_migrations.py`、`test_native_strategy_phase.py`、`test_demo_account_scope.py` 和 `test_bybit_preflight.py` | 0 | 22 项通过，含 Alembic 元数据、隔离、保护和 Testnet 预检回归。 |
| `PYTHONPATH="$PWD/python/packages/quant-data/tests" python/.venv/bin/python` 迁移探针 | 0 | 用 Demo 模拟账本测试 `0024_demo_order_metrics` 降级与升级，复核恢复备份的原始账本，并证实拒单和风控计数可重建。 |
| `PYTHONPATH="$PWD/python/apps/quant-engine/tests" python/.venv/bin/python` 原生配置探针 | 0 | Nautilus 1.231.0 的 Demo 节点完成无连接构建。Demo 健康判定检查行情流和私有流，排除交易 WebSocket。 [Nautilus Demo 限制](https://github.com/nautechsystems/nautilus_trader/issues/3742) |
| `uv run --project python --locked quant-engine-demo --help`、`uv lock --check --project python` | 0 | 已安装入口识别独立订单授权管道和合约参数，Python 锁文件一致。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm --dir apps/dsh-plugin run typecheck:tests` 与 `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | TS 工程门禁、Bundle、生成 SDK 和五份 OpenAPI 通过。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH `0.2.2-rc.5` 在临时 Profile 内通过安装、升级、无效升级拒绝、降级、卸载与合成状态保留。交易所请求为零。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` | 0 | 317 个文件通过 Ruff，Pyright 零错误。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py`、`pnpm run security:deps` | 0 | 重建两份清单，依赖扫描无已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'`、`gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 空白检查和凭证扫描通过，扫描了 36 个历史提交和未忽略的工作区文本。 |

最初的隔离下单探针发现共享订单构造、对账世代和行情检查仍只接受 Testnet 或 Mainnet。将 Demo 环境显式传递到这些边界后重跑通过，Mainnet 保留独立授权校验。已更新中英文 README。

真实 Demo 私有接口和有单账户仍待验证。独立 Demo 撤单、已安装 Web Profile 的 Demo 面板、真实 Testnet 订单验收、Oxfmt 门禁和托管 CI 仍在整体目标内。本阶段使用临时 SQLite、合成凭证与 Nautilus 沙箱，发布留待整体验收。
