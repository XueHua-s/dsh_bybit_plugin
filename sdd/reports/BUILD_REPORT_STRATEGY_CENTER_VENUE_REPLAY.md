# 策略中心市场事件回放验收

引擎可用 `--venue-dataset ARCHIVE SPEC` 加载录制归档和成本设定。策略中心按已安装的策略版本过滤兼容归档，并在用户点击后运行 Nautilus 回测。`quant_compare_strategies` 复用同一归档和设定。引擎验证精确版本并统一发布成功的比较结果。市场事件报告展示 UTC 秒级时间窗、成交订单和每次观测的尾部风险。报告在当前引擎会话中可查询，CLI 仍可导出完整记录。 [设计](../features/DESIGN_STRATEGY_CENTER_VENUE_REPLAY.md) · [运行手册](../../docs/runbooks/strategy-research-approval.md#replay-recorded-market-events)

本次按 SDD 默认模式顺序完成引擎、SDK、Host 和界面的改动。复用已存在的原生运行锁及研究访问能力。首次 Web 验收发现 DSH 把浏览器请求转换为内部 URL，插件误用该 URL 检查来源。修复后按桥接提供的实际请求头校验，接收无请求体的提交。浏览器测试中误写的固定时刻已改为从返回记录生成。 [官方 HTTP 桥接源码](https://github.com/deepseek-ai/deepseek-harness/blob/master/packages/client/connection/src/http-bridge.ts)

真实公开行情验收从 2026-11-26 19:53:01.004 UTC 录到 19:53:25.018 UTC。BTCUSDT 归档含 17 个观测点，SHA-256 为 `bcf752f72a49be6a2e88327a5e35a8e1e973ce8aa24cd81bd298473376a46a12`。用同一归档重启引擎后，已安装的 DSH Web Profile 通过策略中心运行资金费率基差策略，显示七个窗口和 16 个连续回放样本，其中四个订单部分成交。这是使用实际行情的模拟执行。归档、报告和 Profile 都位于临时验收目录，验收后已清理。

| 命令或验收 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked quant-engine-openapi --output contracts/openapi/quant-engine.v1.json`、`pnpm run sdk:generate`、`pnpm run build` | 0 | 生成了同时支持 K 线和市场事件归档的 API、SDK 和 Bundle。 |
| `node apps/dsh-plugin/test/client-strategy-center.ts` | 0 | 验证归档筛选、显式启动、重复点击、运行冲突、市场事件时间和尾损显示，以及切换版本后清除旧报告。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q -x --tb=short`，选择 `test_research_history.py`、`test_research_venue_replay.py` 和 `test_venue_strategy_evidence.py` | 0 | 17 项通过。使用编译后的 Host、真实本地 Unix 能力套接字及 Nautilus。验证匿名、跨来源和带任意输入的提交通路拒绝，并检查中途失败的比较不会留下部分报告。首次命令漏写文件扩展名，退出 4，随后已纠正。 |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline`、`dsh plugin --profile web add`、隔离 Web Profile 与 Chrome Headless、`dsh plugin --profile web remove` | 0 | 在安装的 Bundle 中使用合成市场归档及真正的引擎启动参数完成回测。匿名读取为 401。按钮返回 200，显示五个窗口、12 个连续回放样本、秒级时间与尾损。原生连续回放包含 10 个部分成交订单。切换到无兼容归档的 K 线策略时报告清除。临时 Profile 完成卸载。 |
| 通过已安装的 `quant-engine-research venue-capture --symbol BTCUSDT --dataset-version btc-public-web --samples 17 --interval-ms 1500` 录制，再用 `quant-engine --venue-dataset ARCHIVE SPEC` 和官方临时 Web Profile 回放 | 0 | 实测归档及界面结果见上文。首次探针等候采集进程的套接字后退出 1，未能取到当次启动错误。重跑启动正常并完成录制、报告显示、切换和卸载。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 通过密钥和依赖扫描、构建、OpenAPI、TypeScript 及默认 Python 回归。Python 939 项通过，39 项 PostgreSQL 用例按配置跳过，519 条弃用警告。桥接修正后另跑了 `pnpm run verify:source`、`pnpm run typecheck:tests`、`pnpm run test:workspace` 和 17 项 Host 回归。 |
| `uv sync --project python --locked --all-packages --all-groups --extra postgres --no-editable --offline` 及 `python -m pytest -q -x --tb=short` 的 31 个 PostgreSQL CI 选择器 | 0 | 重跑时 39 项全通过，97 条依赖弃用警告。首次运行与 Host 重建重叠，22 项通过后因临时缺少 `dist/index.js` 退出 1。等待构建完成后重跑，临时数据库容器已移除。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 | 再生成 234 个 npm 组件及 100 个 Python 组件的 CycloneDX 清单，核对其中没有本机文件地址。默认 Python 依赖扫描跳过六个 editable 工作区包。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:bundle:lifecycle --output-style=static` | 0 | 官方 DSH 0.2.2-rc.5 通过安装、升级、降级、拒绝无效 Bundle、卸载及工作区状态保留测试。 |

策略中心已支持当前引擎会话内的市场事件回测。数据库中的跨重启回测结果、签名 Testnet 验收、托管 CI 和发布仍待完成。
