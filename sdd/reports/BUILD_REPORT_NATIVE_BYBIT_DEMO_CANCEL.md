# Bybit Demo 独立撤单验收

2026-11-25（新加坡时间）。原始 §12 要求 Demo 下单、撤单、回执和恢复。已有 Demo IOC 下单具备原始命令回执，但撤单所需的启动授权、Demo 对账范围和回执 API 尚未接入。此次复用原生撤单执行器与紧急事件账本，增加独立的 `--approved-cancel-fd` 入口、Demo 签名权限复验和只读回执。复验须同时取得未终结的已管理订单、当前签名报告和匹配的 Nautilus 缓存。撤单全程保持账户保护，无需新数据库迁移。 [设计](../features/DESIGN_NATIVE_BYBIT_DEMO.md) · [运行手册](../../docs/runbooks/demo-reconciliation-owner.md)

沙箱将一笔合成的已管理订单保持在未终结态，收到一次撤单后暂缓终结回报。断线后的新能力仍读到原订单未终结。发布签名终结回报后，原命令和 Client Order ID 对账为 `cancelled`，构建后的 DSH Host 按撤单请求 ID 读到同一状态。重放原授权及将相同请求 ID 改绑另一笔订单均未启动另一个原生节点。Testnet 授权和未管理订单被拒绝，无权读取返回 `401`，未声明的请求返回 `404`。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -xq --tb=short`，目标 `test_bybit_demo_cancel_process.py` 和 `test_bybit_operator_cancel.py` | 0 | Demo 和 Testnet 撤单共 4 项通过。首次夹具准备使用了默认 Testnet 报告，因环境不匹配退出 1，改用显式 Demo 报告后重跑。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq --tb=short`，目标 Demo 撤单、下单、观察及账户迁移和 Testnet 撤单 | 0 | 最终 12 项通过，用时 37.17 秒。包括构建后的 DSH Host 读取撤单回执和拒绝跨 Profile 访问。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 PYTEST_ADDOPTS='-x --tb=short' pnpm run python:test` | 0 | 整仓 812 项通过，用时 450.22 秒，含 331 条既有弃用警告。 |
| `PYTHONPATH="$PWD/python/apps/quant-engine/tests" python/.venv/bin/python`，锁定版 Nautilus 配置探针 | 0 | 生产 Demo 节点在未连接时导入一笔合成已接受 IOC 报告，保留客户端、交易所订单和策略所有权，使用生产运行时的关闭方法退出。初次探针直接关闭节点导致宿主循环退出 1，改用现有运行时关闭方法后通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm --dir apps/dsh-plugin run typecheck:tests` 和 `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Bundle、TypeScript、五份 OpenAPI 和生成 SDK 通过。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH `0.2.2-rc.5` 在临时 Profile 完成安装、升级、无效升级拒绝、降级及卸载。验证两个 Demo 回执工具的注册和移除，合成 Profile 状态保留，交易所调用为零。 |
| `pnpm run python:lint`、`pnpm run python:typecheck`、`uv lock --check --project python` | 0 | 318 个 Python 文件格式通过，Pyright 零错误，锁定依赖一致。 |
| `uv run --project python --locked quant-engine-demo --help` | 0 | 打包入口列出相互排斥的下单和撤单授权参数。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py`、`pnpm run security:deps` | 0 | 重建两份 SBOM，npm 和 Python 依赖扫描均报告无已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'`、基于 `git ls-files -co --exclude-standard` 的 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 36 个历史提交及未忽略的工作区文本通过凭证扫描。 |

实际 Demo 私有接口以及已经安装的 Web Profile 中的 Demo 浏览器交互仍待验收。Testnet 真实授权交易、Oxfmt 门禁和托管 CI 也留在整体发布门禁内。本阶段使用合成凭证、临时数据与沙箱。
