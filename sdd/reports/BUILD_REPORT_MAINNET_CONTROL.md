# Mainnet 所有者控制与 DSH 审批验收

2026-11-23 至 2026-11-24（新加坡时间）。对应原始需求 §12 原生执行和原始订单身份、§13 独立风控、§14 Mainnet 授权，以及 §17 的启用、观察和停止工具。[控制设计](../features/DESIGN_MAINNET_EXECUTION_AUTHORITY.md) · [运行手册](../../docs/runbooks/mainnet-reconciliation-owner.md)

Mainnet 默认保护。操作员通过独立继承管道提供限时策略，绑定账户、会话、标的及风控。观察、授权管理和下单各有本机能力。DSH 预览对账及额度，使用真实调用 ID 请求单次审批，再向所有者确认原摘要。撤销阻断新订单，关闭原生节点后继续私有对账。状态返回原生连接、行情和成交事件队列及订单接受延迟。

操作员订单由拥有当前授权的 Nautilus 节点执行 IOC 限价开仓。独立只读请求记录通过原请求编号返回原生订单身份和累计成交数量。启动、过期、撤销和新世代依赖持久授权闸门。所有者显式恢复被 Nautilus 构造替换的线程池与信号处理，保证主进程继续完成对账和优雅关闭。

## 验证

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_mainnet_control_process.py`（开发轮） | 1 | Host 夹具补齐官方注入形状后，端到端检查定位到原生节点退休后共享线程池已关闭。使用所有者自己的事件循环执行器和信号处理解决。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_mainnet_control_process.py python/apps/quant-engine/tests/test_bybit_mainnet_owner.py` | 0 | 4 项通过，覆盖批准、拒绝、沙箱成交、撤销、重放、重启和默认保护。此轮尚未加入只读订单查询。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_mainnet_control_process.py python/apps/quant-engine/tests/test_bybit_mainnet_owner.py python/packages/quant-data/tests/test_mainnet_authorization.py` | 0 | 17 项通过。通过只读查询核对沙箱累计成交量和原始订单号。早一轮在 TypeScript 构建清空产物时缺失入口，另一轮读状态遇到对账版本切换。最终轮在构建后顺序执行，由夹具等待完整对账。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（第一轮） | 1 | 770 项通过。两个既有 Testnet 子进程测试超出五秒冷启动等待期限。 |
| `uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_owner_process.py`（单独复跑） | 0 | 9 项通过，包含两项超时测试。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test`（第二轮） | 1 | 771 项通过。一项 Testnet 急停止竞态夹具等待六秒仍未进入预检，子进程仍在运行。 |
| `uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_emergency_control.py`（单独复跑） | 0 | 4 项通过，含第二轮超时的竞态测试。 |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Ruff 校验、格式、Pyright 通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript 构建、单测、Bundle 结构、生成 SDK 及工具链校验通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 四份 API 契约与实现一致。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 临时 Profile 验证安装、升级、降级、错误包恢复和卸载。两项 Mainnet 工具随生命周期注册和卸载，合成状态保留，交易所请求数为 0。 |
| `uv build --project python --all-packages --wheel --out-dir <temporary>` 与 `uv pip install --target <temporary> --no-deps <wheels>` | 0 | 构建并安装六个 wheel。安装位置导出启用与只读订单查询契约，并在临时数据库完成 0018 迁移和 SQLite 完整性验证。首轮手写探针引用了错误的入口名，复跑调用注册的 `export_openapi`。 |
| `pnpm run security:deps` | 0 | 未发现已知依赖漏洞。Python 扫描跳过六个可编辑工作区包。 |
| `pnpm run sbom` 与 `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --output-style=static` | 0 | 重新生成 TypeScript 与 Python CycloneDX SBOM，分别包含 201 和 93 个组件。Python 生成器删除本机文件 URL，保留六个工作区包及其依赖记录。 |
| `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` | 0 | 36 个提交无检测结果。 |
| `git ls-files -z --cached --others --exclude-standard` 枚举文本并送入 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 扫描约 7.56 MB 工作区文本，无检测结果。 |
| `git diff --check` | 0 | 无空白错误。 |

## 剩余验收

审批测试使用构建后的 DSH Host、同进程审批适配器、签名交易所夹具和真实 Nautilus 沙箱撮合。真实 DSH 人工批准窗口、真实 Mainnet 交易所、只减仓路径及 Mainnet 面板待完工或验收。后续急停与全量回归见[急停验收](BUILD_REPORT_MAINNET_EMERGENCY.md)。本阶段的数据库迁移均在临时夹具执行。无账户资金使用、提交或推送。

独立 BTCUSDT 模拟盘保持记录状态。通过 `quant-engine-research paper-status` 只读检查，已记录 29/45 个观察点。
