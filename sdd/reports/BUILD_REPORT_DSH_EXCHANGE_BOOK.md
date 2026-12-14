# DSH 交易所账簿验收

2026-11-24（新加坡时间）。本增量推进原始需求 §18 Overview / Trading 和 AT-016、AT-028、AT-032。 [设计](../features/DESIGN_DSH_EXCHANGE_BOOK.md)

通过 DSH 的认证同源 GET，Browser Client 读取当前 Testnet 或主网 Profile 对应的独立原生所有者。显示签名账户 USD 总权益、USDT 余额及盈亏、止盈止损价格、未成交订单和已对账成交。持久查询冻结在当前账簿的对账版本，读取近一天最多 25 笔填单，按交易所订单和成交 ID 去重。缺失值保持为空，界面最长展示 15 秒，且受对账时效约束。只读取现有 SQLite 证据，无新迁移。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `uv run --project python --locked pytest -xq`，目标 `test_reconciliation_store.py`、`test_bybit_report_reader.py`、`test_bybit_equity_logs.py`、`test_bybit_reconciliation.py` | 0 | 50 项通过。签名分币种投影、止盈止损价格、历史去重、重启、保留版本与账户边界通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` 与 `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 构建后的 Client 在 Testnet 与主网 Profile 挂载，Demo 不挂载。组件检查了缺失值、精确金额、刷新和过期。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq`，目标 `test_bybit_status_process.py`、`test_bybit_mainnet_owner.py`、`test_bybit_mainnet_exit_process.py` | 0 | 7 项通过。构建后的 Host 经 Testnet 与 Mainnet 沙盒访问新的签名账户字段。核对 Mainnet 三种原生成交的历史回执。 |
| 临时 `dsh plugin --profile web add`、`dsh --profile web --patch <overlay> --no-open --host 127.0.0.1 --port 0` 与 `dsh plugin --profile web remove` | 0 | 安装成品包，使用隔离的 Chrome 登录 DSH，打开侧栏实际面板并刷新。识别签名夹具的 USD 总权益和负 USDT 已实现盈亏，显示一笔 Nautilus 沙盒成交。验证只读响应禁止缓存和拒绝跨 Profile 参数覆写，卸载临时包。 |
| `pnpm run python:lint`、`pnpm run python:typecheck`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi-check --output-style=static` | 0 | Python 代码格式与类型通过，四个 OpenAPI 契约与生成 SDK 一致。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 临时 Profile 验证安装、升级、降级、失败恢复和卸载，合成状态保留。 |
| `uv build --project python --all-packages --wheel --out-dir <temporary>`、`uv pip install --target <temporary> --no-deps <wheels>` | 0 | 安装位置验证新 OpenAPI、精确钱包字段及读取 0020 临时数据库的历史成交。 |
| `pnpm run sbom`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --output-style=static`、`pnpm run security:deps` | 0 | 201 个 TypeScript 和 93 个 Python 组件，清单不含本机文件地址。依赖扫描未发现已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` 与工作区文本 Gitleaks stdin 扫描 | 0 | 空白、36 个提交的历史扫描和 7.82 MB 工作区文本扫描通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` | 2 | 在多项进程失败后中止。481 项通过，15 项失败，多项冷启动、子进程和 HTTP 查询超时，另有 Mainnet 状态就绪断言失败。此轮全量验收未通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -xq python/apps/quant-engine/tests/test_bybit_emergency_control.py` | 0 | 4 项通过，含全量中失败的两个用例。 |

## 剩余验收

当前全量回归仍须重跑。停止该轮时，宿主一分钟负载为 130.97，失败集中于依赖进程启动和本地连接的用例。安装后浏览器首次验收已通过，额外截图重验未在测试时限内取得原生夹具的成交状态。真实交易所账户验收、完整交易所历史，以及 §18 的其他页面和配置操作仍待完成。现有正式 Profile 和账户资金未用于此次验收。BTCUSDT 前瞻模拟盘已记录 39/45 个样本，仍在运行。本轮未提交或推送。
