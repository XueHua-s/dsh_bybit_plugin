# DSH AI 研究团队面板验收

2026-11-24（新加坡时间）。原始需求 §18 AI Research Team 与 AT-028 的研究面板接入现有八角色工作流。 [设计](../features/DESIGN_DSH_RESEARCH_TEAM_PANEL.md)

在 Testnet Profile 展开「AI 研究团队」，可以跟踪最近任务或输入已有任务 ID。角色状态来自活跃票据及已完成回执，页面展示市场、多空和策略报告、组合经理的理由、模型来源与建议到期时间。未封存记录或过期建议按证据状态显示。Host 通过同源认证 GET 返回限定字段，外部原文和内部票据留在原记录。新增任务写入原子最近索引，其 UUID 指向现有不可变回执。更新前的报告仍可按原 ID 打开。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `./apps/dsh-plugin/node_modules/.bin/tsdown -c apps/dsh-plugin/tsdown.config.ts --out-dir <temporary>/bundle/dist` | 0 | 同一构建配置产出 Host 与 Client。使用隔离产物让已开始的 Python 进程回归继续读取其原有 Bundle。 |
| 读取 `apps/dsh-plugin/package.json` 内 `test:unit` 并在临时 Bundle 目录逐条执行 `node test/<file>.ts` | 0 | 27 个脚本通过。真实 React SSR、客户端中断和旧请求抑制、八个受限测试角色、部分回执进度、历史和损坏索引、更新模型名称及环境边界均通过。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run lint`、`pnpm run typecheck`、`pnpm run sdk:check`、`pnpm run sdk:test`，以及 `pnpm --dir apps/dsh-plugin run typecheck:tests`、`pnpm run typecheck:tooling`、`pnpm run test:tooling` | 0 | 静态检查、类型检查、生成 SDK 契约和工具测试通过。 |
| `node <temporary>/bundle/scripts/check-bundle.ts` 与 `node <temporary>/bundle/scripts/plugin-manager-smoke.ts` | 0 | 验证元数据、Host/Client 入口及隔离包导入，官方 DSH 0.2.2-rc.5 安装、升级、失败回滚、降级和卸载均通过。最近索引及交易和凭证合成状态哈希不变。 |
| 临时 `dsh plugin --profile web add`、`dsh --profile web --no-open --host 127.0.0.1 --port 0`、Chrome Headless 与 `dsh plugin --profile web remove` | 0 | 未登录 GET 返回 401。浏览器安装后的实际面板读取八个角色和测试报告，标记建议过期，将 HTML 样式内容作为纯文本，按 ID 读取未封存任务，并可切回最近任务。重启后重新读取两份回执，随后卸载。 |
| `pnpm run sbom`、`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-data:sbom --output-style=static` 与 `pnpm run security:deps` | 0 | 201 个 npm 和 93 个 Python 组件，无本机文件地址。依赖扫描未发现已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` 与 `gitleaks stdin --no-banner --redact --ignore-gitleaks-allow` | 0 | 36 个提交的历史及约 7.90 MB 的工作区文本扫描通过。 |

## 剩余验收

本轮研究运行及模型使用通过确定性角色和记录夹具验证。真实模型的研究质量、其余 §18 管理页面及正式发布仍待完成。`BYBIT_QUANT_TESTNET_HOST_PROBE=1 pnpm run python:test` 在 pid 92932 继续运行，已有进程夹具失败，整仓验收尚未通过。BTCUSDT 前瞻模拟进程 pid 95511 仍在运行，已记录 43/45 个样本和一笔资金费结算。本轮未提交或推送。
