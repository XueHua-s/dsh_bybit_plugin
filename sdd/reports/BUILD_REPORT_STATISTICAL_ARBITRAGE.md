# 统计套利双腿回放验收

研究 CLI 新增 `pair-capture` 和 `pair-replay`。归档绑定两个 USDT 永续合约的顺序，保存共同 UTC 小时范围、独立合约规格、独立资金费记录及费用设置。拟合只访问当前窗口允许的较早收盘价。程序以 ADF 检查各腿的对数价格与差分，并用 Statsmodels 0.15.0 的增广 Engle–Granger 检验判定配对资格。初始拟合用于开发、样本外及连续回放。滚动窗口按各自截止时点重新拟合。 [设计](../features/DESIGN_STATISTICAL_ARBITRAGE.md) · [CLI 操作](../../docs/runbooks/strategy-research-approval.md#replay-a-statistical-arbitrage-pair) · [Statsmodels 检验](https://www.statsmodels.org/stable/generated/statsmodels.tsa.stattools.coint.html)

两腿在同一个 Nautilus 回放账户中使用原生 IOC。委托按实际合约步长、名义金额下限和包含手续费的共享预算定量。报告保留组号、逐腿成交、逐腿资金费、净值、峰值残余敞口及持续时长。零成交腿或超过手数容差的偏差触发恢复，后续报价只用于减仓，直到实际残余收敛或回放结束。终点保留原有持仓和恢复状态。

## 安装版模拟验收

安装锁定 wheels，使用固定随机种子生成的合成 BTCUSDT 与 ETHUSDT，运行五个回放窗口。连续段有 28 笔模拟成交订单，两腿期末均为零，手续费合计 0.42108318 USDT。两次 CLI 报告字节一致。连续段轨迹 SHA-256 为 `d3083d2d2f3cca26f2b9ff73b21670edce21b0ffb6c71f78fad497a9ff378ddd`。定向原生 fixture 独立验证对冲腿零成交、部分成交与期末无法平掉的残余数量。

## 验证命令

| 命令或验收 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q -x --tb=short`，选择双腿、旧历史回放、挂单撮合及策略中心 | 0 | 18 项通过，1 项独立 Host 进程验收按配置跳过。覆盖零成交、部分成交、禁止重复同一入场信号、逐腿资金费、终点残余、明确错位拒绝、样本外变动不影响先前模型，以及双市场归档一次性发布。 |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline` 后运行两种 Schema 命令和 `quant-engine-research pair-replay` | 0 | 安装版合成配对验证如上。首次离线安装时 Nautilus wheel 缓存缺失，按锁文件联网恢复后可离线安装。 |
| 安装版 `quant-engine-research pair-capture` 请求 Bybit Testnet 公共品种、K 线和资金费 | 1 | 当前环境的 Python HTTPS GET 出现 TLS EOF。保持证书校验的 curl 只读复验及固定截止时点重试也遇到 TLS 中断，未生成可验收的本轮公开归档。先前 400 小时的配对对齐探针保留在设计记录中。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | 官方 DSH 0.2.2-rc.5 在临时 Profile 完成安装、升级、降级、无效 Bundle 拒绝及卸载。用户状态保留，探针无交易所请求。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline` | 0 | 更新 CycloneDX 清单，包含 234 个 npm 和 107 个 Python 组件。Python 锁文件解析 109 个包。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 全量通过 969 项，42 项 PostgreSQL 用例按配置跳过，产生 671 条依赖弃用警告。构建、类型、OpenAPI、SDK、Bundle、密钥及依赖扫描均通过。依赖扫描跳过六个 editable 工作区包。 |
| `uv sync --project python --locked --all-packages --all-groups --extra postgres --no-editable` 后运行 CI 中 34 个 PostgreSQL 测试选择器 | 0 | 在独立 PostgreSQL 17.12 容器上通过 42 项，产生 137 条依赖弃用警告。临时环境加载了经 SHA-256 校验的 Psycopg 二进制轮包内容。第一次运行时，探针设置导致 Python 为 resource tracker 加了 `-s`，使测试拒绝识别它。修正探针环境并验证虚拟环境仍禁用用户包后，完整重跑通过。临时测试容器已清理。 |
| `gitleaks git --redact=100 --no-banner --log-level error` | 0 | 已提交历史密钥扫描通过。 |

## 双合约策略中心与公开行情验收

用 `--pair-dataset` 加载归档。DSH 的策略中心与回测工具使用同一归档和同一 Nautilus 回放实现。策略中心显示双腿、逐窗资格和拟合时段、峰值残余敞口以及期末失衡。研究库绑定两腿的独立规格与成本、归档哈希、拟合参数、策略版本和引擎实现。重启或从备份恢复时按该身份查回原报告。

安装版从 Bybit 公共 Testnet 重新采集了 BTCUSDT 与 ETHUSDT 各 400 根对齐小时 K 线，覆盖 2026-11-10 06:00 至 2026-11-26 22:00 UTC，末端不含 22:00。两腿分别保留 50 和 200 次资金费结算。预设显著性水平为 0.05，七个窗口均未通过协整检验。冻结模型的 p 值为 0.246485，四个滚动窗口的 p 值介于 0.149342 与 0.276113。所有窗口成交数为零，两腿全部以零持仓结束。

| 公共证据 | SHA-256 |
| --- | --- |
| 采集归档 | `25eeb97af20843d9db397e21802e5229ee5a4d8195b0640baddbacc99fbac064` |
| 两次字节一致的 CLI 报告 | `3a383b6c0c87861d42ad69fddb289e9a2643589ea4017b60b4793db81a9ab6d6` |
| 270 小时连续原生轨迹 | `d2326688be0f7f7e1429c8ea29af37455be2567143748ee42553f730962681ab` |

| 命令或验收 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline`，安装版 `quant-engine-research pair-capture`，两次 `pair-replay` 和 `cmp` | 0 | 锁定 wheel 安装成功。先前 TLS 障碍消失后，固定截止时间采集成功并复现全段原生轨迹。 |
| 安装版 `quant-engine` 搭配编译后的 DSH Host 临时探针 | 0 | 匿名引擎请求得到 401，无动作头的 DSH 请求得到 403。同源面板提交、DSH 工具与只读查询返回一致报告。合成归档连续段有 28 笔模拟成交，峰值残余敞口约 1.02746 USDT，期末双腿平仓。初次进程探针未在八秒内启动，改用独立数据库和较长启动窗口后通过。 |
| `sqlite3.Connection.backup`、`quant_data.sqlite_recovery.restore_sqlite`、重启安装版引擎后通过 DSH 读取 | 0 | 在恢复库重现公开行情及合成报告，逐份核对连续原生轨迹哈希。两次引擎进程退出均记录完整关停，套接字均已移除。 |
| `pnpm test:workspace && pnpm typecheck:tests` | 0 | SDK 拒绝相同双腿、跨入验证窗口的拟合以及缺失的完整样本。面板测试覆盖双腿、逐窗资格、拟合区间及期末失衡。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | 本轮通过官方安装、升级、降级、无效归档拒绝及卸载。探针记录用户状态保留。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline`、`gitleaks git --redact=100 --no-banner --log-level error` | 0 | 刷新并验证依赖清单、锁文件与 Git 历史密钥扫描。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 双合约策略中心首次全量验证，970 项通过，42 项 PostgreSQL 用例按配置跳过。 |
| 安装 17.12 PostgreSQL 临时容器并执行 CI 中 35 项 PostgreSQL 测试选择器 | 0 | 43 项通过，包含新增的双合约报告持久化、重读与变更假设隔离用例。测试容器已清理。 |
| 安装版 `PairDataset.compare`、SQLite 持久化及重读边界探针 | 0 | 4096 根合成 K 线的全段产生 796 笔成交。单份记录约 1.47 MB。回放、写入和重读共耗时 1.86 秒。 |

签名 Testnet 下单验收、本轮变更的托管 CI 与推送仍待完成。上一已推送提交 `5253775` 的托管 CI 已通过。[GitHub Actions](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/46172078886)
