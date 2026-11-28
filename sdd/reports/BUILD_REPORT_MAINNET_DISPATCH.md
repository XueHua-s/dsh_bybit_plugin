# Mainnet 原生开仓派发验收

日期 2026-11-23。对应 §12 的 Nautilus 原生订单身份与对账、§13 的独立风控，以及 §14 的 Mainnet 单独授权。使用现有工作分支和独立子进程的合成凭证、签名响应、私有流及 Nautilus sandbox。所有数据库操作只在临时夹具内执行。 [实现设计](../features/DESIGN_MAINNET_EXECUTION_AUTHORITY.md)

## 实现

- 为 Mainnet 提供显式固定线性永续配置和原生 IOC 限价开仓映射。通用命令和 Testnet 路径无法领取 Mainnet 订单。Mainnet 专用评估复用完整的确定性风控，并应用授权里的单笔、总名义额和最低保证金。
- Alembic 0018 记录每笔主网订单使用的原授予。准备阶段持久化风控决定和预留，映射后提交一次派发领取，在最终入队时重新核对授权、期限、对账世代、风险决定和连接。撤销共享账户写锁。世代推进时取消可证明未派发的准备项，保留已领取或可能已发送的原始订单标识。
- 沙箱以真实 Nautilus 策略与撮合程序验证一次提交产生的成交。提交方收到不确定结果后保留同一个订单身份，可以在新世代对账，且重复请求不会再次送入原生节点。

## 验证

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_mainnet_execution.py`（中间轮） | 0 | 6 项通过，包括未授权、风险拒绝、过期、撤销、成交与不确定回执。 |
| 针对 Mainnet 执行、原生映射、命令账本、授权、对账和迁移的联合 pytest | 1 | 103 项通过。一个世代测试发现映射前就登记可能已派发，导致明确未发送的订单仍处于待对账状态。调整准备、领取与提交顺序后复跑。 |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_mainnet_execution.py -k 'generation or uncertain'` | 0 | 两项恢复用例通过。领取前世代变化安全释放，领取后不确定订单在新世代按原标识对账。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（第一轮） | 1 | 769 项通过。既有 Testnet 反转夹具的两项失败分别来自所有者启动与研究 CLI 冷启动的八秒期限。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_strategy_transitions_process.py`（隔离复跑） | 0 | 四种 Testnet 仓位转换用例均通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（第二轮） | 1 | 769 项通过，包括上轮失败的 Testnet 反转及全部七项 Mainnet 派发。两个模型模拟盘用例分别在调用 `paper-evidence` 与 `model-study` 的二十秒研究 CLI 期限超时。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_mainnet_execution.py python/packages/quant-execution/tests/test_bybit_order_mapper.py python/packages/quant-data/tests/test_command_ledger.py python/packages/quant-data/tests/test_mainnet_authorization.py python/packages/quant-data/tests/test_migrations.py python/packages/quant-data/tests/test_reconciliation_store.py python/apps/quant-engine/tests/test_research_model_paper.py` | 0 | 108 项通过，覆盖两项此前超时的模型模拟盘用例。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（最终轮） | 0 | 771 项通过，覆盖原生 Mainnet 沙箱、Testnet Host 与反转用例、模型模拟盘及资金费。现有依赖产生 331 条弃用警告。 |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Ruff 校验与 Pyright 通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript、生成 SDK、Bundle 结构和工具链验证通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 四份 API 契约与实现一致。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 临时 Profile 通过安装、升级、降级、失败回滚和卸载。合成资料保留，交易所请求数为 0。 |
| `uv build --project <package-root> --wheel --out-dir <temporary> <package-root>` 与 `uv pip install --target <temporary> --no-deps <wheels>` | 0 | 四个 Python 包在 wheel 安装位置加载。用包内迁移创建临时 0018 数据库，核对备份散列及 SQLite 完整性。 |
| `uv run --project python --locked python -` 运行已验证授权的原生工厂探针 | 0 | 无授予时拒绝构造。合成签名与单次授予通过后构造固定 Mainnet 的 Nautilus 节点，套接字保持关闭。 |
| `pnpm run security:deps` | 0 | 未发现已知依赖漏洞。Python 审计跳过 6 个可编辑工作区包。 |
| `pnpm run sbom` 与 `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | TypeScript 和 Python CycloneDX 清单重新生成。 |
| `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` | 0 | 扫描 36 个提交，无检测结果。 |
| `git ls-files -z --cached --others --exclude-standard` 枚举文本并送入 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 扫描约 7.48 MB 工作区文本，无检测结果。 |
| `git diff --check` | 0 | 无空白错误。 |

软件设计自查为 8.75/10。订单身份、风险记录和预留使用共用实现，环境与有效授权留在各自所有者边界内。尚缺实际 Launcher、原生节点生命周期与 DSH 的控制接线，完成后需让外部控制使用同一个验收过的派发入口。

Testnet 反转夹具允许冷启动等待至二十秒，原先的交易流程、HTTP 操作、原生订单和审计断言保持原样。

## 剩余验收

面向用户的 Mainnet CLI 和 DSH 仍只读。下一阶段接入操作员授权、官方 DSH 启用工具、原生会话启动与退休，以及 Mainnet 的停止和已确认订单取消。此阶段未连接真实 Mainnet、未动用资金、未迁移操作员数据库，也未提交或推送。

独立 BTCUSDT 模拟盘仍在记录，已取得 26/45 个观察点。

[Bybit V5 下单、IOC 和客户端订单标识](https://bybit-exchange.github.io/docs/v5/order/create-order)
