# DSH 交易所历史验收

2026-11-24（新加坡时间）。完成 §18「账户与交易」的交易所历史入口。选择最多七天的 UTC 日期范围，查询 USDT 永续已关闭订单或成交。Testnet 与 Mainnet 的独立所有者为每页重新核对配置账户，使用该次核对的凭证签署交易所查询。 [设计](../features/DESIGN_DSH_VENUE_HISTORY.md)

分页句柄保存在所有者进程内，并绑定原查询类型和窗口。重复记录只在首次出现的页显示，重复游标使查询失败。每页 25 条，达到 200 页后可缩短日期范围。句柄有 15 分钟时限，原生进程重启后须重新查询。交易所 API 的结果可能延迟，取消或拒绝的订单有更短的覆盖时间。 [Bybit 订单历史](https://bybit-exchange.github.io/docs/v5/order/order-list)

校对 Bybit 官方 SDK 后，修复已编码游标在签名时可能被再次转义的问题。隔离签名夹具检查第二页的字符编码和签名字节。浏览器重测通过。仓库的数据库结构及交易授权没有随该查询变化。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short`，目标 `test_venue_history.py`、`test_bybit_status_process.py` 与 `test_mainnet_owner_exposes_only_capability_scoped_observation` | 0 | 4 项通过。涵盖 Testnet 构建后 Host 路径的读回、Mainnet 签名 Mock、跨账户与窗口隔离、重复游标、已关闭订单、成交手续费及取消后读取限流。 |
| DSH `plugin --profile web add`、临时 `dsh --profile web --patch <isolated-overlay> --no-open --host 127.0.0.1 --port 0`、Chrome Headless、`plugin --profile web remove` | 0 | DSH 0.2.2-rc.5。未登录路由返回 401。实际安装的 Web Client 打开历史区域时未发请求。显式查询后显示签名 Mock 的订单，第二页沿用原窗口并去重。切换到成交后发出新查询并显示手续费。首次探针误用了进程未发布的就绪字段，退出 1，改用真实对账状态后通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm --dir apps/dsh-plugin run typecheck:tests`、`node apps/dsh-plugin/test/client-venue-history.ts` | 0 | TypeScript 构建、契约、单测及 Bundle 检查通过。面板测试覆盖显式读取、分页固定窗口、切换或关闭时取消。 |
| `pnpm run python:lint`、`pnpm run python:typecheck`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Python 静态检查与两份原生契约一致。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方临时 Profile 的安装、升级、失败恢复、降级、卸载及测试数据保留通过。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py`、`pnpm run security:deps` | 0 | 201 个 npm、93 个 Python 组件，SBOM 无机器本地文件引用。依赖扫描未发现已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'`、`gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 差异格式、36 个提交的历史及约 8.20 MB 工作区文本通过检查。 |

第一轮 `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` 为修复游标编码主动中断，退出 2，已完成 394 项。修复后首轮整仓运行退出 1，785 项通过。6 项失败均在 `test_paper_runtime.py`，涉及子进程响应超时或未按时生成子进程 PID。用 `uv run --project python --locked pytest -q --tb=short` 单独复跑上述 6 项，全部通过，用时 10.61 秒。

下一轮整仓退出 1，790 项通过，全部模拟盘用例通过。失败用例在数据库提交新对账修订时读取主网状态。进程沿用了原有的保护状态，夹具却要求状态立即完整。Host 探针现在验证每次响应均保留交易保护，并在两秒内等待完整状态。探针也加入了构建后 Host 的主网成交历史读回。修正后同一主网观察用例连续 3 次退出 0。

最终 `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` 退出 0，791 项全部通过，用时 363.02 秒，含 331 条 Starlette 和 Pandas 弃用警告。真实 Testnet 账户授权及交易所验收仍待完成。
