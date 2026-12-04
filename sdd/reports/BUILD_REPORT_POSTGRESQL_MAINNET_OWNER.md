# PostgreSQL Mainnet 执行验收

2026-11-25。Mainnet 已接入 `--postgres-service`，SQLite 启动仍可用。Mainnet 保持默认保护，原生开仓、应急撤单和减仓继续要求对应审批。现有 `0020_mainnet_position_exit` 已提供所需账簿结构。所有动作在隔离进程、签名夹具和 Nautilus Sandbox 中验证。 [设计](../features/DESIGN_POSTGRESQL_MAINNET_OWNER.md)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --offline --project python --locked --extra postgres python /tmp/bq-mainnet-matrix.py` | 1 | 初次 17 项通过，4 项失败。一个失败来自风控面板的 SQLite JSON 函数，三个失败来自测试以布尔值查询整数标志。已修正查询并通过组合复验。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --offline --project python --locked --extra postgres python /tmp/bq-postgres-all-venue-tests.py` | 0 | PostgreSQL 17.12 上与 CI 选择相同的 25 项通过，启用已构建 DSH Host 的真实进程探针。覆盖 Demo、Testnet、Mainnet、合成模拟盘、迁移和持久指标。 |
| Mainnet 所有权、减仓和应急撤单 | 0 | 别名竞争被拒绝。准备订单后失去数据库锁的命令被记录为未发送，接替进程可查原客户端订单 ID，旧审批不能恢复交易许可。独立审批验证减仓、全平、部分成交后取消及应急撤单恢复。 |
| `uv run --offline --project python --locked --extra postgres pyright python/packages python/apps` | 0 | `0 errors, 0 warnings, 0 informations`。 |
| `pnpm run sbom`、`uv run --offline --project python --locked --extra postgres python python/packages/quant-data/scripts/sbom.py`、`pnpm security:secrets` | 0 | 重建 npm 与 Python CycloneDX SBOM，通过凭证扫描。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm check` | 1 | Bundle、构建、格式、静态分析、OpenAPI、npm 和 Python 依赖审计通过。全量 pytest 中已有 `funding_credit` 用例的 `paper-evidence` 子进程触发 20 秒读取超时，812 项通过、25 项 opt-in 跳过。 |
| `python/.venv/bin/python -m pytest -q 'python/apps/quant-engine/tests/test_research_paper_trial.py::test_research_trial_seals_only_order_evidence_from_its_own_fresh_paper_session[funding_credit]'` | 0 | 单独复跑通过，验证资金费率收入和持久证据读取。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm test` | 0 | 工作区构建、TypeScript、真实本地进程和 Python 全量复跑。813 项通过，27 项 opt-in PostgreSQL 跳过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` 与 `pnpm run openapi:check` | 0 / 0 | DEFINE 的本地 Verify Gate 与生成的 OpenAPI 契约检查通过。 |

真实 Bybit 账户验收、部署环境数据库切换和当前工作树的托管 CI 仍待验证。未向真实交易所提交订单。 [操作说明](../../docs/runbooks/mainnet-reconciliation-owner.md#postgresql-storage)
