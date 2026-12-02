# DSH Agent 与 Testnet 策略控制验收

2026-11-29。六份 Python FastAPI 与 Pydantic 规范覆盖原目标第 16 节指定的 21 个方法与路径。DSH Web 提供经过会话认证的 OAuth 操作、运行状态和决策查询。Testnet 原生所有者提供策略选择与激活。激活把已通过评审的版本限制在当前操作员授权内，并将偏好写入 Alembic `0029_strategy_activation` 管理的追加式账簿。 [设计](../features/DESIGN_CONTROL_AND_AGENT_API.md) · [操作手册](../../docs/runbooks/testnet-reconciliation-owner.md#testnet-strategy-activation)

## 验收记录

| 命令或操作 | 退出码 | 结果 |
| --- | ---: | --- |
| 用 Python 读取原目标第 16 节和 `contracts/openapi/quant-*.v1.json` | 0 | 来自六份规范的 21 个必需方法与路径全部精确匹配。449 个手写生产源码中最多 497 行。 |
| `node test/agent-api.ts && node test/oauth-managed.ts && node test/client-settings.ts` | 0 | 运行编译后的 Host、SDK 和设置组件，检查决策范围、游标、托管 OAuth 请求重试及旧入口。 |
| `pnpm --dir apps/dsh-plugin pack`，官方 `dsh plugin --profile web add <archive>`，启动隔离 Web Profile | 0 | 实际 Web 鉴权匿名读取返回 401，跨源读取和缺少动作标头的 POST 返回 403。登录会话中的 Node SDK 读取状态与决策。Testnet OAuth URL、开始重试和取消经过已安装的服务验证。 |
| `uv run --project python --locked pytest` 针对原生 Testnet、策略、回放和迁移用例 | 1 / 0 | 首次识别了重复删除保留触发器和旧的预期表清单。修正后 76 项通过，1 项 PostgreSQL 用例由隔离 PostgreSQL 门执行。 |
| 按 CI 的 37 个选择器在一次性 PostgreSQL 17 容器运行 `python -m pytest -q`，启用编译 Node SDK 探针 | 0 | 45 项通过。覆盖 Testnet 激活、原生沙箱订单、单独的控制能力、幂等恢复、事件续读和实际 PostgreSQL 迁移。容器已清理。 |
| `DSH_BIN=… pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 在临时 Profile 安装 1.4.6、升级到 1.4.7、拒绝坏 1.4.8 并回滚、降级及卸载。用户状态与模拟 OAuth 记录通过校验。 |
| `UV_OFFLINE=1 uv build --project python --all-packages --wheel --out-dir …`，`uv pip install --target … --offline --no-index --no-deps`，`quant-engine-openapi --check` | 0 | 六个 Python 包独立安装后重新导出的六份合约与工作区一致，wheel 含 Alembic `0029`。 |
| `pnpm run sbom` 与 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 | npm 和 Python CycloneDX 清单重新生成。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 / 0 | 第一次 Ruff 发现断行差异。调整后全仓通过，Python 994 项通过，45 项在隔离 PostgreSQL 验证。OpenAPI、SDK、Bundle、SQLite 备份恢复、凭据扫描与依赖审计通过。 |

## 真实交易所验收

已安装 Web Profile 的这次 OAuth 测试到实际登录前为止。测试订单经 Nautilus 沙箱提交，真实 Testnet 子账户仍待通过签名准入。 [真实账户预检](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
