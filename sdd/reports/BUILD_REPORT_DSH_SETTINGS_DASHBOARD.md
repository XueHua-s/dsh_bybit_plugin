# DSH 设置页验收

2026-11-24（新加坡时间）。完成原始需求 §18 的设置摘要和显式 API 权限检查。 [设计](../features/DESIGN_DSH_SETTINGS_DASHBOARD.md)

设置面板显示当前 Profile 的环境、默认标的与市场、配置或已保存的候选列表、分析周期、回测费率、AI 模拟限额及自动化状态。版本参数和原生风控配置沿用其他面板的权威来源。账户、策略和调度的编辑仍由已有 DSH 及原生控制面承担。

只有点击「检查 API 权限」才检查当前环境的凭证。Host 调用 Bybit 的只读 API，并仅返回固定访问模式、受支持的权限枚举或受限错误状态。浏览器拒绝显示来自其他环境的结果。API Key、Secret、Key 后缀、身份、备注、IP 和原始响应均排除在投影之外。 [Bybit API Key 文档](https://bybit-exchange.github.io/docs/v5/user/apikey-info)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` 与 `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 构建、静态检查、类型、插件单测、Bundle、SDK 与工具验收通过。 |
| `node apps/dsh-plugin/test/bybit-read-tools.ts` 与 `node apps/dsh-plugin/test/client-settings.ts` | 0 | Mock 验证 Testnet 的签名 GET、初次打开无读取、秘密字段脱敏、无凭证、畸形响应、环境隔离及关闭页面取消请求。 |
| `dsh plugin --profile web add <packed-bundle>`、`dsh --profile web --patch <isolated-overlay> --no-open --host 127.0.0.1 --port 0`、Chrome Headless 与 `dsh plugin --profile web remove @bybit-quant/dsh-plugin` | 0 | 匿名设置页返回 401。已安装的 Web Client 显示 Testnet 配置。浏览器在打开设置时没有权限查询，按钮仅发起一次检查并显示缺少凭证。风险链接打开目标面板，紧急停止仍只准备未发送的草稿。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 DSH 0.2.2-rc.5 临时 Profile 完成安装、升级、失败恢复、降级与卸载。合成凭证、账户和交易状态保留检查通过，交易所请求数为 0。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx show projects`、`pnpm exec nx graph --file=<temporary-directory>/graph.json` | 0 | 发现 9 个项目。Host 指向 TypeScript SDK 和契约，Python 引擎指向数据、执行、组合、风控和策略包。 |
| `pnpm run sbom`、`uv run --project python --locked python python/packages/quant-data/scripts/sbom.py` 与 `pnpm run security:deps` | 0 | 201 个 npm 与 93 个 Python 组件。两份 SBOM 无本地文件引用，扫描未报告已知依赖漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` 与 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 提交历史及工作区文本通过脱敏扫描。 |

正向权限结果来自 Mock，已安装的 Web Client 验证的是无凭证分支。真实 Testnet 凭证与交易所验收、活动 DSH Profile 升级及正式发布仍待完成。 [风控及整仓测试状态](BUILD_REPORT_DSH_RISK_DASHBOARD.md)
