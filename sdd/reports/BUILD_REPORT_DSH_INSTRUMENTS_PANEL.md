# DSH 品种与观察列表验收

2026-11-24（新加坡时间）。完成原始需求 §18 Instruments 所列的目录发现、搜索、分类、多选、交易规则和观察列表操作，覆盖 AT-028 的品种部分及 AT-032、AT-033 的展示隔离。 [设计](../features/DESIGN_DSH_INSTRUMENTS_PANEL.md)

DSH Bybit 面板从当前环境的公开行情读取现货和 USDT 永续。线性目录跟随全部有效游标，搜索覆盖整个目录，界面每页 24 项。真实 Testnet 线性目录混有带到期日后缀的合约，解析器按合约类型接受这些代码，随后筛选出 USDT 永续。表格保留价格步进、数量步进、最小数量及名义额的原始十进制表示。

跨页和跨类别最多可添加 24 个品种，页面显式保存。观察列表存放在 Host 状态文件旁的环境专属文件中，支持原子写入、同一内容安全重试和旧版本冲突提示。保存请求绑定环境和版本。图表快照失败时可独立打开目录。观察列表与 `quant_watchlist` 候选约束、交易状态和日记分开。此增量无需数据库迁移。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` 与 `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 构建、静态检查、严格类型、插件单测、Bundle 契约、生成 SDK 及工具检查通过。测试覆盖跨页搜索、旧版本和跨环境保存冲突、符号链接拒绝及 AI 和交易状态隔离。 |
| 临时 `dsh plugin --profile web add`、`dsh --profile web --no-open --host 127.0.0.1 --port 0` 与 `dsh plugin --profile web remove` | 0 | 实际公开 Testnet 现货和永续目录可搜索。Web 认证、外部 Origin 拒绝、混合列表保存、Host 重启恢复及卸载通过。 |
| 临时 DSH Web Profile 和 Chrome Headless | 0 | 图表端点返回受控的 503 时，页面仍能打开品种目录。加载首批 24 项并翻页，按 `BTC/USDT` 和 `ETHUSDT` 分别查询两个类别，渲染交易规则，选中并保存混合列表。重启临时 Host 后读回两项。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 临时 Profile 验证安装、升级、失败恢复、降级和卸载，交易、凭证及显示偏好合成文件的哈希一致。 |
| `pnpm run sbom`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --output-style=static` 与 `pnpm run security:deps` | 0 | CycloneDX 清单包含 201 个 npm 和 93 个 Python 组件，组件地址不含本机路径。依赖扫描未发现已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` 及工作区文本 Gitleaks stdin 扫描 | 0 | 空白检查、36 个提交的历史和约 7.87 MB 工作区文本扫描通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` | 2 | 重跑收集 787 项。已完成 416 项通过，7 项失败，随后中止。失败涉及模拟进程启动、IPC、Testnet 控制进程和状态等待超时。宿主采样负载约 76。整仓 Python 回归仍未通过。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest -q --tb=short`，选取上一步 7 个失败用例 | 0 | 7 项全部通过，耗时 127.28 秒。覆盖 `test_paper_runtime.py` 的停止事件保留用例、`test_admission_failures.py` 的三项故障保护用例与 `test_bybit_emergency_control.py` 的三个控制用例。 |

## 剩余验收

浏览器首次验证用受控图表错误发现了挂载依赖，已修正并通过原场景复验。整仓 Python 回归仍需完成。其他 §18 页面、真实交易所订单生命周期和正式发布仍待完成。验收使用临时 DSH Profile、公开 Testnet 和合成数据，未提交或推送。BTCUSDT 前瞻模拟已记录 42/45 个样本和一笔资金费结算，进程仍在运行。
