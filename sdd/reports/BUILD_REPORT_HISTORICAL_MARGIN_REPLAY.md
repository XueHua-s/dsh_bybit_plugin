# 历史杠杆与强平回放验收

2026-11-29。`quant-engine-margin-replay capture` 从 Bybit Testnet 公开接口取得逐小时标记价格和当前风险档位，绑定归档摘要。`replay` 使用同一行情、策略、费率和样本划分比较 1 倍与指定杠杆。标记价格检查单一 USDT 合约的维持保证金和估算平仓手续费。触发后经 Nautilus 发出仅减仓 IOC，按有限盘口成交，保留部分成交、余量和原生手续费。 [设计](../features/DESIGN_HISTORICAL_MARGIN_REPLAY.md) · [操作手册](../../docs/runbooks/strategy-research-approval.md#replay-a-leveraged-margin-scenario)

真实 BTCUSDT 公共 Testnet 证据覆盖归档的 386 根 K 线和 35 档当前限额。SMA 的连续窗口含 257 个标记价格观测，1 倍模拟成交 120 笔，5 倍 213 笔。该连续窗口两个场景都没有触发强平。相同输入重跑的完整报告 SHA-256 为 `eb83de0ef053269f387a4c3667a830910691c70522374bf3aeb5d54aa7925508`。此结果为历史研究证据。

| 命令或操作 | 退出码 | 验收结果 |
| --- | ---: | --- |
| `UV_OFFLINE=1 uv run --project python --locked quant-engine-margin-replay capture --input <小时归档> --output <风险证据>` | 0 | 只读调取公开标记价格及风险档位，保存完整对齐的样本及原归档摘要。 |
| `uv run --project python --locked quant-engine-margin-replay replay --input <小时归档> --margin-evidence <风险证据> --strategy-id sma_cross --leverage 5` 两次及 `cmp` | 0 | 五个时间窗在两个杠杆倍数之间保持一致。两次完整报告逐字节相等。 |
| `uv run --project python --locked pytest -q --tb=short python/apps/quant-engine/tests/test_research_margin.py python/packages/quant-execution/tests/test_historical_replay.py python/apps/quant-engine/tests/test_research_history.py` | 0 | 14 项通过，1 项可选 PostgreSQL 测试由隔离门验收。覆盖多页归档、档位校验、合成多空、缺少深度、部分成交、遗留仓位、无触发和历史回放回归。 |
| `pnpm run python:lint`、`pnpm run python:typecheck` 与 `uv lock --project python --check --offline` | 0 / 0 / 0 | 格式、静态检查和 Python 锁定文件校验通过。 |
| `uv sync --project python --locked --all-packages --no-editable --no-dev --offline` 与安装版回放 | 0 / 0 | wheel 在独立 macOS 环境的正常运行结果与基准一致。额外的 macOS 进程沙箱确认了网络和工作区读取被拒绝，但回放在该规则下未完成。 |
| `uv export --locked --offline --no-emit-workspace`、`uv build --all-packages --wheel`、固定摘要 Linux 镜像和 `docker run --network none --read-only` | 0 | 锁定依赖按哈希安装。非 root 容器仅包含公开输入，安装版回放与宿主报告逐字节一致。前两次容器运行分别遇到 Colima 未共享的临时目录和输入目录缺少遍历权限，改用镜像内只读归档和正确目录权限后通过。 |
| 一次性 PostgreSQL 17 容器运行 CI 的 37 个测试选择器及编译 Host 探针 | 0 | 46 项通过。迁移、策略激活、原生恢复和持久研究结果回归通过。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 最终工作树的 Python 1003 项通过，46 项 PostgreSQL 用例已在隔离 PostgreSQL 中跑过。TypeScript、SDK、OpenAPI、Bundle、凭据扫描、依赖审计和 Native Host 进程用例通过。 |

当前风险档位快照和已观测的小时标记价格定义本回放场景。原生模拟支持按观测深度逐步减仓。Bybit 真实交易验收需要合格账户和独立授权。 [Bybit 风险限额](https://bybit-exchange.github.io/docs/v5/market/risk-limit) · [Bybit 强平规则](https://www.bybit.com/en/help-center/article/UTA-Trading-Rules-Liquidation-Process)
