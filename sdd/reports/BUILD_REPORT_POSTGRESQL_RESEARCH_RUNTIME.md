# PostgreSQL 研究运行时验收

2026-11-25。定时复核、策略和模型的前向模拟试验可选择 PostgreSQL。Lab 可将完整证据和候选记录写入独立 PostgreSQL 结果库。沿用现有 Alembic 表和追加式记录。 [设计](../features/DESIGN_POSTGRESQL_RESEARCH_RUNTIME.md)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 BQ_SCHEMA_TEST_PYTHON=/tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-postgres-research-runtime.py` | 0 | PostgreSQL 17.12 和 SQLite 定向套件 21 项通过，覆盖研究 Lab、已构建 DSH Host、定时复核、策略和模型前向试验。 |
| 定时复核的数据库别名和故障恢复 | 0 | 第二个服务名无法抢占同一政策的锁。终止复核连接后，窗口和训练证据保持原样。接替进程完成同一窗口并能按 SHA-256 导出原输入。 |
| 前向试验的资金费、原回执和只追加保护 | 0 | Nautilus Sandbox 生成原生模拟成交，PostgreSQL 保留资金费收入。终止持锁连接后，已保留的成交和两次样本仍可查询，试验进入保护状态且未发布完成报告。模型试验以原训练和模型摘要关联成交证据。 |
| 研究结果库隔离与回读 | 0 | 实际 `quant-engine` CLI 拒绝市场库的同库服务别名。Lab 可写入因子和策略候选，重放返回原回执，进程重开后仍可查询。PostgreSQL 拒绝更新和删除历史证据。 |
| `ruff check`、`ruff format --check`、指定隔离环境解释器的 `pyright`、`uv lock --offline --check --project python` | 0 | 类型检查 0 个错误，锁文件一致。 |
| `pnpm run sbom` 与 `python python/packages/quant-data/scripts/sbom.py`，Python 使用隔离环境的 bin 路径 | 0 | npm 与 Python CycloneDX SBOM 均已重建。 |
| `node apps/dsh-plugin/test/smoke.ts`，另核对 `live orderbook + funding ok` | 0 | 8 个本地检查和真实未签名 Testnet 行情、K 线、合约规则、订单簿及资金费率读取通过。 |
| `pnpm security:secrets` 与 `gitleaks dir --redact=100 --no-banner --max-target-megabytes 4` | 0 | 工作区凭证检查通过，独立扫描约 24.86 MB，未发现泄漏。 |
| `pnpm exec nx show projects --json` 与 `pnpm exec nx graph --file=/tmp/bq-research-nx-graph.json` | 0 | 发现 9 个项目，验证 Python 引擎到数据、执行及风控的依赖，以及 DSH 插件到 TypeScript SDK 的依赖。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm check` | 1 | 构建、格式、静态、Bundle、OpenAPI、依赖和凭证检查通过。首次 Python 全量回归 811 项通过、32 项 opt-in 跳过，两项 Testnet 冷进程在默认 8 秒状态等待到期前未满足预期。 |
| `pytest -q --tb=short`，单独复验上述两个 Testnet 控制节点 | 0 | 2 项通过，包括预检期间冻结与恢复，以及运行中的停止、撤单和重启。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm test` | 0 | 全量复跑 813 项通过、32 项 opt-in PostgreSQL 跳过，首次未在等待窗口内完成的两项均通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | DEFINE 的 Verify Gate 通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 BQ_SCHEMA_TEST_PYTHON=/tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-postgres-all-research-tests.py` | 0 | 使用当前 CI 的 PostgreSQL 用例列表，启用实际构建的 DSH Host 探针，32 项通过。 |

生产数据库接入和恢复、真实 Bybit 账户验收和该工作树的托管 CI 仍待完成。本轮验证使用公开数据夹具和内部模拟撮合。 [运行手册](../../docs/runbooks/strategy-research-approval.md) · [结果库配置](../../docs/runbooks/engine-service.md#research-result-storage)

本机 `docker info` 无法连接 Colima，未在本轮重跑 Docker 算法隔离用例。固定镜像已有先前的容器验证记录。 [容器隔离记录](SANDBOX_DIGEST_PIN_2026-11-19.md)
