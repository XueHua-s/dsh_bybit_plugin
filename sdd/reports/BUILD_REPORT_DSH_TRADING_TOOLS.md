# DSH 交易账簿与停止控制验收

日期 2026-11-23。对应原始需求 §17 的组合、持仓、订单、启动模拟盘、停止和紧急停止。Mainnet 启用单独跟踪。

## 运行边界

- 账簿从固定的原生服务读取。Testnet 检查代际、对账版本和私有数据时效。模拟盘在行情无效或原生进程离线时返回持久化事实。金额、数量均为十进制字符串。
- 正常停止冻结 Testnet 新开仓。急停还交给同一原生所有者排空受跟踪订单，已成交仓位保留并单独核对。模拟盘停止会收尾并关闭原生进程。
- DSH 使用当前调用的真实 agent、callId 和 signal 请求单次审批。只在 `allowed-once` 时派发。Testnet 控制使用与观察、策略提案不同的本机 Socket。拒绝、缺少审批、作用域不符均不会派发。结果不确定时读取状态。
- 官方 Plugin Manager 验证使用临时 Profile。权限正反例使用模拟 DSH 答复、隔离 SQLite、模拟签名 Bybit 读取和原生 Nautilus 沙箱。实际账户与持久 Profile 维持原状。

## 验证记录

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | 最终 TS、Bundle、生成 SDK、工具与安全钩子测试通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run typecheck:tests --output-style=static` | 0 | Host 测试 TypeScript 检查通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 工作区的三份 API 契约与 Python 定义一致。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects --json` | 0 | 发现 9 个独立工作区项目。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx graph --file=/tmp/bybit-trading-nx-20261123.json` | 0 | 导出项目依赖图。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5。六个工具随安装、升级和回滚加载，卸载后移除。合成状态内容一致。 |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Ruff 和 Pyright 通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（第一轮） | 1 | 726 通过，原有 SIGKILL 用例的原生子进程启动超时。该用例随后单独复跑通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（最终轮） | 0 | 727 通过，依赖和上游时间 API 产生 331 条弃用警告。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_status_process.py` | 0 | 读取与控制能力隔离，Host 接受单次模拟批准并触发持久急停。 |
| `uv run --project python --locked pytest -q 'python/apps/quant-engine/tests/test_bybit_emergency_control.py::test_stop_drains_the_original_order_and_stays_frozen_across_restart[True]'` | 0 | 账簿返回原生沙箱挂单。急停按原订单标识取消，重启后仍冻结。 |
| `pnpm run security:deps` | 0 | 无已知第三方依赖漏洞，Python 扫描跳过 6 个可编辑工作区包。 |
| `pnpm run sbom` | 0 | 生成 npm CycloneDX 清单。 |
| `uv run --project python --locked cyclonedx-py environment --output-reproducible --output-file sbom.python.cdx.json` | 0 | 生成 Python CycloneDX 清单。 |
| `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` | 0 | 扫描 36 个提交，无告警。 |
| 工作区已跟踪及未忽略文本通过 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 无告警。 |
| `git diff --check` | 0 | 无空白错误。 |

早期 Testnet 测试在断续读取合成子进程标准输出时出现超时。测试现持续排空输出管道。一次构建与 Bundle 探针并行也遇到构建目录清理竞争，最终在构建结束后执行探针。较慢机器的进程启动仍受真实截止时间约束。

构建并行期间另有一次 Testnet 进程未在现有期限内到达预检。最终完整测试按单独流程运行，该预检用例通过。

## 待验收

生产 Profile 里的人工审批、真实 Testnet 账户的订单和 Mainnet 功能都需要各自的独立验收。本次未提交、未推送或更改操作员数据库。

[交易账簿与模拟盘设计](../features/DESIGN_DSH_TRADING_OBSERVATION_CONTROL.md) ·
[Testnet 停止设计](../features/DESIGN_DSH_TESTNET_STOP_APPROVAL.md) ·
[Mainnet 启用设计](../features/DESIGN_MAINNET_EXECUTION_AUTHORITY.md)
