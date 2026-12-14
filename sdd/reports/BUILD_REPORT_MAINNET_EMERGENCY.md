# Mainnet 急停和撤单验收

2026-11-24（新加坡时间）。对应原始要求 §12 的 Nautilus 执行、§13 的紧急停止和风控隔离、§14 的实盘授权，以及 §17 的 `quant_emergency_stop`。[设计和范围](../features/DESIGN_MAINNET_EXECUTION_AUTHORITY.md) · [操作员手册](../../docs/runbooks/mainnet-reconciliation-owner.md)

## 已实现

- DSH 使用真实工具调用身份请求单次确认。操作员控制能力在同一账户写事务中持久撤销开仓，并在 Alembic 0019 钩住同一笔撤销对应的限时撤单权限。旧审批复用及旧世代恢复均保持保护。
- 所有者在当前签名对账与已验证的 Nautilus 缓存上核对每笔原订单。在最终调用前写入一次领用记录。随后按原订单身份确认签名终态。等待期与进程重启均保留原领用记录。
- 对账可记录具备独立交易所身份的外部订单。外部挂单持久作废原开仓许可，并阻止重新启用。急停只撤销可验证归属的系统订单。只减仓和平仓需要独立授权路径。

## 验证

| 命令 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_mainnet_emergency_process.py` | 0 | 构建后的 Host 验证拒绝与批准。带手动挂单时，签名夹具与 Nautilus 沙箱通过原订单撤销、确认前禁止重启交易、确认终态、重放幂等和冷启动审计检查。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` | 0 | 全量 775 项通过，耗时 479 秒，现有依赖产生 331 条弃用告警。此轮在零保证金补充前启动。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_mainnet_preflight.py python/apps/quant-engine/tests/test_bybit_mainnet_emergency_process.py` | 0 | 零可用保证金调整后 18 项通过，覆盖预检、拒绝开仓、锁定系统订单撤销与只读恢复。 |
| `pnpm run python:lint && pnpm run python:typecheck` | 0 | Ruff 通过，Pyright 无诊断。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` | 0 | TypeScript 构建、单测、Bundle、SDK 和工具链验证通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | 四个 OpenAPI 契约与实现一致。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 临时 Profile 验证安装、升级、降级、错误包恢复和卸载。原合成状态保留，交易所请求数为零。 |
| `uv build --project python --all-packages --wheel --out-dir <temporary>` 与 `uv pip install --target <temporary> --no-deps <wheels>` | 0 | 六个安装包生成。最终安装位置导出急停 API，验证签名夹具的零保证金开仓拒绝与保护动作，升级临时 SQLite 至 0019，并从哈希验证的 0018 备份恢复至独立文件。两份数据库均通过 SQLite 完整性检查。 |
| `pnpm run security:deps` | 0 | 未发现已知依赖漏洞。Python 忽略六个可编辑工作区包。 |
| `pnpm run sbom` 与 `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --output-style=static` | 0 | 生成 201 个 TS 与 93 个 Python 组件清单。两个 SBOM 均无本机文件地址。 |
| `gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` | 0 | 36 个提交无检测结果。 |
| `git ls-files -z --cached --others --exclude-standard` 枚举文本并送入 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 约 7.63 MB 工作区文本无检测结果。 |
| `git diff --check` | 0 | 无空白错误。 |

开发轮定位到 SQLite 会在拒绝历史降级前先回退空的较新版本。迁移测试恢复至当前版本后再次验证原审批历史。沙箱回归定位到原先把外部订单一律当作未知身份，这会阻塞本系统的撤单。调整后的对账继续阻止带外部挂单的开仓，保留可验证系统订单的撤销和终态核对。Testnet 对账语义沿用既有契约。既有 Testnet 夹具的冷启动和同步等待预算按两次全量超时记录调整。业务断言未变。

## 剩余验收

Mainnet 平仓、外部订单独立处置、面板、正式 DSH 人工审批窗口和真实交易所验收仍待完成。数据库迁移、官方 Plugin Manager 操作和撮合均使用隔离夹具。没有使用账户资金，也没有提交或推送。
