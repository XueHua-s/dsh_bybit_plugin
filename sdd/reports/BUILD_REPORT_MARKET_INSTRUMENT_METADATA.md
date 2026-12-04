# 交易品种元数据持久化验收

`0028_market_instrument_metadata` 将已配置品种的 Testnet 现货和 USDT 永续规格接入市场数据库。`quant_get_instrument_metadata` 经 SDK 和本地能力套接字读取精确步长、订单限制、资金费周期、观测时间和摘要。按需刷新失败时，已有记录以过期状态返回。下单准入独立验证当前账户与交易所规则。 [设计](../features/DESIGN_MARKET_INSTRUMENT_METADATA.md) · [运行手册](../../docs/runbooks/engine-service.md#instrument-metadata-storage) · [Bybit 品种文档](https://bybit-exchange.github.io/docs/v5/market/instrument)

按 SDD 默认模式完成迁移、数据库、服务、SDK 和 DSH 工具。规格内容一致时推进观测时间，规格恢复原值时也创建一个有独立起始时间的历史区间。观察事务拒绝同一时刻互相矛盾的记录。历史记录拒绝覆盖、删除和对有数据的表降级。

## 实际公开 Testnet 观测

从编译后的 DSH Host 经安装版 Python 引擎取得如下规格。API 匿名调用返回 401。实际值按精确十进制字符串保存在已迁移的临时 SQLite 库。

| 品种 | 类别 | 价格步长 | 数量步长 | 资金费周期（分钟） |
| --- | --- | ---: | ---: | ---: |
| BTCUSDT | USDT 永续 | 0.1 | 0.001 | 480 |
| BTCUSDT | 现货 | 0.1 | 0.000001 | — |
| ETHUSDT | USDT 永续 | 0.01 | 0.01 | 120 |
| ETHUSDT | 现货 | 0.01 | 0.00001 | — |

将数据库备份校验后恢复到新文件并重新启动引擎。使用超过有效期的测试时钟和明确失败的品种 REST 传输，四份已持久化的数据均以 `stale` 状态返回，原观测时间、摘要和规格逐项一致。备份 SHA-256 为 `6f7f71719286f5060faf045b52769fa72cd0c984fbb6a5e2a2b8e43291b66766`。首轮仅凭沙箱假定刷新一定失败，返回的仍是新观测。随后切换到受控 REST 故障，并为恢复进程使用独立监听端口，完整验收通过。

## 验证命令

| 命令或验收 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q -x --tb=short`，选择品种元数据、市场存储、迁移、命令账簿和账户对账测试 | 0 | 73 项通过，1 项 PostgreSQL 套件用例按配置跳过。覆盖真实格式的精度处理、相同规格刷新、A→B→A 历史、拒绝跨品类或不合法的上游数据、限时重试、过期读取和原版本备份恢复。 |
| `uv run --project python --locked quant-engine-openapi --output contracts/openapi/quant-engine.v1.json`、`pnpm run sdk:generate`、`pnpm run build` 和 `node apps/dsh-plugin/test/engine.ts` | 0 | 新契约与生成 SDK 一致。编译 Host 保留过期标记与精确字符串，拒绝错误品类、任意路径和宣称拥有执行权限的结果。 |
| 安装锁定 Python wheels、运行 `quant-engine` 与编译后 DSH Host、用 `python -m quant_data.sqlite_recovery` 恢复，再运行独立引擎 | 0 | 实际公开市场数据和备份恢复结果见上。交易所请求使用公开市场接口。两个引擎退出后均清理本地能力套接字。 |
| 在迁移后的临时 SQLite 库对 `InstrumentMetadata.read` 发起并行读取并阻塞第一次刷新 | 0 | 并行读取立即返回上一次观测的过期版本，释放刷新后仅有一次 REST 请求和一条新版本提交。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | 官方 DSH 0.2.2-rc.5 验证安装、升级、降级、拒绝无效 Bundle、卸载和用户状态保留。新工具通过 Host 注册检查。 |
| `uv sync --project python --locked --all-packages --all-groups --extra postgres --no-editable --offline` 后运行 CI 中 34 个 PostgreSQL 选择器 | 0 | 临时 PostgreSQL 17.12 上 42 项通过，产生 137 条依赖弃用警告。覆盖默认测试跳过的用例及持久化规格变更。容器已清理。 |
| `python -m quant_data.migrations` 确认目标升级、`pg_dump --format=custom`、`pg_restore --exit-on-error` | 0 | 在业务隔离的 PostgreSQL 17.12 验收库升级。将两份已校验的公开 BTCUSDT 规格写入后恢复到独立数据库，逐条匹配摘要和正文，验证原行情快照仍可读。备份 SHA-256 为 `3d711736e8024ed3fe1162c0cbe15a435d71bf701f17b0bd30c869a0097f03ed`。首次采集探针误用了数据库子进程的精简环境，网络读取失败。采集与数据库连接各用其已验证的环境后通过。 |
| `pnpm run sbom` 和 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 | 重新生成 CycloneDX 清单，分别保留 234 个 npm 组件与 100 个 Python 组件，并核对便携性。 |
| `uv lock --project python --check --offline` | 0 | 校验 102 个锁定包。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 最终全量回归通过 944 项，42 项 PostgreSQL 用例按配置跳过，产生 559 条依赖弃用警告。以上独立运行覆盖全部跳过项。密钥和依赖扫描通过。依赖扫描跳过六个 editable 工作区包。早期执行分别发现测试导入顺序以及离线 API 测试未纳入新增路径，修正后全量重跑通过。 |

签名 Testnet 验收、托管 CI、正式发布及其余高级策略仍待完成。
