# 策略中心挂单对比与持久化验收

策略中心识别 `passive_tape`，展示 `grid@0.1.0` 和 `market_making@0.1.0`。从同一份归档运行开发样本、样本外、各滚动窗口及原生全段。各独立窗口用当时可见的盘口重建订单簿，并重新初始化模拟资金、持仓和队列。全段按原始顺序连续持有头寸。窗口期间与样本数通过生成 SDK 的运行时校验。 [设计](../features/DESIGN_PASSIVE_ORDER_REPLAY.md#strategy-center-contract) · [配置说明](../../docs/runbooks/strategy-research-approval.md#compare-both-strategies-in-dsh)

开发、样本外和滚动窗口对固定策略设置进行观测，无参数拟合。挂单策略发布为研究目录项。小时线接口拒绝用缺少盘口和逐笔成交的输入运行这两种策略。编译 Host 的面板 POST 带同源防护。引擎路由要求本地能力认证。比较结果经现有 Alembic schema 的不可变结果存储原子写入，包含所有窗口指标与摘要、连续回放原生订单轨迹，以及归档和费用假设身份。

## 实际公开行情与恢复

安装锁定的非 editable 轮包。2026-11-26 22:21:28 至 22:22:16 UTC 采集 48 秒公开 ETHUSDT Testnet 行情，记录 22 次盘口观察和 18 条逐笔成交。归档的 SHA-256 为 `1f250750bcf7eda6aae53952988e47fc6eeec3a6a19d1f1c64e59ecea160572b`。五个窗口的盘口样本分别为 7、5、5、5、22。使用公开合约规格及 3,000 USDT 模拟初始资金。

| 策略 | 连续段获得模拟成交的订单 | 连续段轨迹 SHA-256 |
| --- | ---: | --- |
| 网格 | 0 | `b27b5d00d50be0a7942e96e09a6a423f71adb90231eab3d9e879ea9ac805bb45` |
| 做市 | 4 | `025de9b22e9bc51da3354dcbcf0a88e370be741c7a4a7322201ab2203699c2a1` |

编译后的 DSH 面板对比入口与 `quant_compare_strategies` 返回逐项相同的报告。跨站面板 POST 被拒绝，匿名引擎请求返回 401。研究 SQLite 中有两份带原生委托生命周期的报告。离线备份摘要为 `e675b0e8e91991741a27bd1732b85f9f9290bcbeb80a678dc6d3a190f7f3ade4`。将备份校验并恢复到独立数据库后，新引擎只执行查询，两份报告的归档标识、窗口、指标和摘要均匹配。两个受测进程完成应用关闭并移除套接字。采集只读公开 Testnet，成交均由 Nautilus 离线模拟。

## 验证命令

| 命令或验收 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q -x --tb=short`，选择策略注册、盘口归档、策略中心、旧 K 线与采样数据回放、结果存储和证据 API | 0 | 72 项通过，3 项按配置跳过。验证了五窗口覆盖、跨窗口库存隔离、兼容性拒绝、同一结果重复读取，以及数据库中原生买卖轨迹。首次探针的 SQL 表名单复数不符，修正后通过。 |
| `uv run --project python --locked quant-engine-openapi --output contracts/openapi/quant-engine.v1.json`、`pnpm run sdk:generate`、`pnpm run sdk:test`、`pnpm run typecheck`、`pnpm run typecheck:tests` 和 `node apps/dsh-plugin/test/client-strategy-center.ts` | 0 | 生成契约、SDK 和面板通过。SDK 接受非等距合法窗口，拒绝错位边界、错误计数和重复策略兼容列表。面板交互测试显示双报表、毫秒窗口和部分成交列。 |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline` 后运行 `passive-capture`、`quant-engine --passive-dataset … --research-artifacts …`、编译 Host 和 `python -m quant_data.sqlite_recovery` | 0 | 使用实际公开归档及独立引擎进程完成上表的对比、查询、备份、恢复及再次查询。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | 官方 DSH 0.2.2-rc.5 在临时 Profile 安装、升级、降级、拒绝无效 Bundle 并卸载，保留用户状态。 |
| `uv sync --project python --locked --all-packages --all-groups --extra postgres --no-editable --offline` 后运行 CI 中 34 个 PostgreSQL 测试选择器 | 0 | 独立 PostgreSQL 17.12 上 42 项通过，产生 137 条依赖弃用警告，容器已清理。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache` 和 `uv lock --project python --check --offline` | 0 | 重新生成 CycloneDX 清单，核对了 234 个 npm 与 100 个 Python 组件的便携性。Python 锁文件解析 102 个包。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 默认回归 962 项通过，42 项 PostgreSQL 测试按配置跳过并由独立套件覆盖。产生 631 条依赖弃用警告。Bundle、OpenAPI、生成 SDK、构建、类型、密钥与依赖扫描均通过。依赖扫描跳过六个 editable 工作区包。 |
| `gitleaks git --redact=100 --no-banner --log-level error` | 0 | Git 历史密钥扫描通过。 |

真实账户签名 Testnet 验收、其余高级策略、托管 CI 和提交推送仍待完成。
