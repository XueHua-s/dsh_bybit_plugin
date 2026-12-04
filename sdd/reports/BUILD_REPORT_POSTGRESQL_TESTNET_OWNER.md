# PostgreSQL Testnet 执行与控制验收

2026-11-25（新加坡时间）。Testnet 所有者、控制 CLI 和研究审批命令可使用同一个已迁移的 PostgreSQL 数据库。修订 `0025_testnet_account_scope` 将 Testnet UID 固定到原会话。所有执行测试使用临时 PostgreSQL、合成签名证据和 Nautilus Sandbox。 [设计](../features/DESIGN_POSTGRESQL_TESTNET_OWNER.md)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --offline --project python --locked --extra postgres python /tmp/bq-postgres-testnet-tests.py` | 0 | PostgreSQL 17.12 上 16 项通过，覆盖迁移、数据库约束、内部模拟盘和 Testnet 执行。用已构建的 DSH Host 通过私有本地能力提交 Testnet 策略请求，Nautilus Sandbox 生成成交，策略历史和原回执可查。 |
| PostgreSQL Testnet 进程和控制 CLI | 0 | 同库服务别名无法同时接管。直接通过 `pg_locks` 观察冻结命令等待控制窗口，释放后才提交冻结。隔离测试终止所有者连接，成功对账已成交订单，旧请求重放只读原回执。 |
| PostgreSQL Testnet 派发前故障注入 | 0 | Sandbox 准备好原生订单后终止持有连接。测试将原生发送设为失败哨兵，退出码和持久状态证明发送未被调用。原身份停在派发中，接替进程保留同一客户端订单 ID，并要求对账。 |
| PostgreSQL 撤单、减仓、平仓和策略入口 | 0 | 实际 Sandbox 流程保留外部状态投影、完成相应命令并验证重放。策略录入和审批走 CLI，运行中的所有者阻止修改审批。策略和成交历史兼容 PostgreSQL JSON 读取。 |
| `python/.venv/bin/python /tmp/bq-postgres-testnet-restore.py`，使用已核验的 PostgreSQL 17.12 客户端工具 | 0 | 独立源库的 0024 逻辑归档经 SHA-256 校验后恢复到不同集群，并在副本升到 0025。3 条订单、6 条审计事件和序列保留，候选库拒绝同 UID 的其他会话，源库保持原版本和记录。另有带重复 UID 的 0024 数据库拒绝直接升级并保留两条原记录的集成测试。 |
| `node apps/dsh-plugin/test/smoke.ts` | 0 | 8 项本地检查通过，随后实际读取了公开 Testnet ticker、50 根 K 线、合约规则、订单簿及资金费率。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm check` | 1 / 1 | 首次 PyPI 查询读取超时，复跑在 npm TLS 握手处失败。两个运行均完成相应的构建、格式、静态、OpenAPI 与凭证检查。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm test` | 0 | 完整构建、TypeScript 和进程回归。Python 813 项通过，16 项 opt-in PostgreSQL 用例在本命令中跳过，331 条既有弃用警告。 |
| `pnpm audit --audit-level high` 与 `uv run --offline --project python --locked --extra postgres pip-audit --skip-editable --vulnerability-service osv --timeout 35` | 0 / 0 | 独立 npm 和 Python OSV 审计均未报告已知漏洞。默认 PyPI 查询单独重试仍遇到 TLS 错误。 |
| `pnpm run sbom`、`uv run --project python --locked --extra postgres python python/packages/quant-data/scripts/sbom.py` | 0 | 重建 npm 与 Python CycloneDX SBOM。 |

首次进程冷测误以模块方式调用仅提供 console script 的控制入口，改用安装的 `quant-engine-testnet-control` 重验。首次监视锁竞争轮询短暂查询，改为由数据库执行有时间上限的等待，并验证 `pg_locks` 中未获准的锁。故障注入用例首轮使用了错误的回执字段名，换成公开字段 `client_order_id` 后通过。

已扩充 PostgreSQL 托管 CI 的测试选择。Demo 与 Mainnet 执行所有者的 PostgreSQL 启动入口、部署环境切换和交易所认证验收待完成。 [操作说明](../../docs/runbooks/testnet-reconciliation-owner.md#postgresql-storage)
