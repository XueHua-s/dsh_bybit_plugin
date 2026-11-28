# PostgreSQL 模型注册库验收

2026-11-25。模型登记、证据附加、冻结复核和查询支持 `--postgres-service`。研究 Lab 通过 `--research-model-postgres-service` 读取同一份 PostgreSQL 模型注册库，保留训练报告的原始证据摘要和只读边界。 [设计](../features/DESIGN_POSTGRESQL_MODEL_REGISTRY.md) · [操作说明](../../docs/runbooks/strategy-research-approval.md#retain-a-trained-model-version)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 BQ_SCHEMA_TEST_PYTHON=/tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-postgres-research-registry.py` | 0 | 研究 Lab 5 项通过，包含真实注册 CLI、两个并发登记请求、按原摘要读取训练报告、Lab 只读查询及已有 DSH Host 集成。 |
| PostgreSQL 只读来源 | 0 | 经第二个服务别名写入源账簿得到 SQLSTATE `25006`。库中保留一份模型版本和一份原证据。Lab 返回摘要，部署资格保持关闭。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 BQ_SCHEMA_TEST_PYTHON=/tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-venue-venv.7w4VoX/bin/python /tmp/bq-postgres-all-runtime-tests.py` | 0 | 最终 PostgreSQL CI 用例组合 27 项通过，包含执行所有权、迁移、只读模型注册库和已构建 DSH Host 探针。 |

PostgreSQL CI 已加入该用例。定时复核、前向纸面研究和研究结果附件的启动入口继续使用各自的 SQLite 路径。托管 CI 与部署环境配置待验收。
