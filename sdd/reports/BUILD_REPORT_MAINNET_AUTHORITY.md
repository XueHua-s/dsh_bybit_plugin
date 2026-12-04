# Mainnet 持久授权验收

日期 2026-11-23。对应 §12 的实盘准备、§13 的风控与停止、§14 的独立授权及 §19 的持久审计。在 `codex/bybit-ai-quant-sdd` 工作分支实施，签名、凭证和批准回调数据均来自合成夹具。数据库只在临时目录中迁移。 [实现设计](../features/DESIGN_MAINNET_EXECUTION_AUTHORITY.md)

## 行为

- 授权预览由当前 Mainnet 会话生成。它绑定账户和世代、对账事实、品种、风控配置、最低可用保证金、单笔与总名义额和有效期限。两分钟的审批窗口到期后必须重新预览。健康轮询写入新版本时，账户事实与私有事件进度保持一致的预览仍可确认，回执保存预览及确认时的两个版本。
- 授权账簿只追加。同一批准只可消费一次，提交重试返回原回执。撤销和确认共享同一个账户事务。资金或订单变化会使预览失效，即使后续恢复原值。对账失效、保护、重启及世代推进会关闭现有许可。账簿只保存请求和批准标识的散列。
- Alembic 0017 保留现有订单、对账和账号范围。在存在授权历史的数据库上，降级会拒绝清除审计记录。旧数据库中的 Mainnet 账簿仍可读取，授权需要新对账。内置 Mainnet 观察接口仍为只读。

## 验证

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -q python/packages/quant-data/tests/test_mainnet_authorization.py python/packages/quant-data/tests/test_reconciliation_store.py python/packages/quant-data/tests/test_migrations.py`（第一轮） | 1 | 新增授权用例通过。旧迁移测试的完整表名断言缺少两张 0017 表，更新断言后复跑。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q python/packages/quant-data/tests/test_mainnet_authorization.py python/packages/quant-data/tests/test_reconciliation_store.py python/packages/quant-data/tests/test_migrations.py python/apps/quant-engine/tests/test_bybit_mainnet_owner.py python/apps/quant-engine/tests/test_bybit_mainnet_preflight.py` | 0 | 66 项通过。独立 Mainnet 进程通过健康轮询续审、私有事件失效、断线和重启、历史回执重放与零订单验证。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（第一轮） | 1 | 761 项通过。Testnet DSH 状态进程里的 Host 观察探针失败。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_status_process.py`（隔离复跑） | 0 | 原用例单独通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q python/packages/quant-data/tests/test_reconciliation_store.py::test_account_observation_pairs_the_exact_revision_in_its_own_generation python/apps/quant-engine/tests/test_bybit_status_process.py python/apps/quant-engine/tests/test_bybit_strategy_execution_process.py` | 0 | 同一查询的世代边界、Testnet DSH 观察和策略执行、恢复用例通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（最终轮） | 0 | 763 项通过，包含原生进程、Mainnet 持久授权审计及 Testnet DSH Host 观察。现有依赖产生 331 条弃用警告。 |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Ruff 和 Pyright 通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | 根 Verify Gate 包含 TypeScript、Host、SDK、Bundle 结构和工具链。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 四份 OpenAPI 契约通过。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 的临时 Profile 通过安装、升级、降级、失败回滚和卸载；合成状态保留，交易所请求数为 0。 |
| `uv build --project <package-root> --wheel --out-dir <temporary> <package-root>` 和 `uv pip install --target <temporary> --no-deps <data-wheel> <engine-wheel>` | 0 | 从 wheel 安装位置加载 Mainnet 引擎及迁移。首次探针把升级回执的请求目标 `head` 当成实际修订。修正探针后通过直接查询临时库和校验备份确认 0017。 |
| `pnpm run security:deps` | 0 | 未发现已知依赖漏洞。Python 审计跳过 6 个可编辑工作区包。 |
| `pnpm run sbom` 与 `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | TypeScript 与 Python CycloneDX 清单重新生成。 |
| `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` | 0 | 检查 36 个提交，无检测结果。 |
| `git ls-files -z --cached --others --exclude-standard` 枚举文本并送入 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 检查约 7.42 MB 工作区文本，无检测结果。 |
| `git diff --check` | 0 | 无空白错误。 |

已按照软件设计哲学自查。八项诊断通过七项（8.75/10）。Mainnet 账簿集中持久授权、有效性与重放，投影模块统一解释观察事实。原生派发的调用边界尚未形成，完成后应从同一事务读取有效授权和风控关联，避免执行方重写授权判定。

Testnet 观察原先跨三次查询组合会话和对账证据，异步快照提交可能导致同一响应读取到多个版本。观察和策略读取现在共同消费同一 SQL 查询返回的账户与对账版本。实际订单仍沿用既有的最新风险与派发校验。

## 剩余验收

本阶段保留持久许可，实际主网下单仍处于保护状态。Nautilus 派发、最终提交栅栏和 DSH `quant_enable_live_trading` 尚待接入。真实 Mainnet 和操作员数据库未使用。本阶段未提交或推送。

独立 BTCUSDT 模拟盘仍在记录，已取得 20/45 个观察点。

[Mainnet 所有者运行手册](../../docs/runbooks/mainnet-reconciliation-owner.md) ·
[Bybit V5 订单更新字段](https://bybit-exchange.github.io/docs/v5/order/open-order)
