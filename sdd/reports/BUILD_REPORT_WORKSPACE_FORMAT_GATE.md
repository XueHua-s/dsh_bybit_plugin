# 工作区 Oxfmt 与 CI 验收

2026-11-25（新加坡时间）。原始规格 §2、§21、§22 要求 Oxfmt 及 `pnpm format:check`。已将 Oxfmt 0.80.0 锁定为工作区开发依赖，加入 `pnpm run verify`。GitHub Actions 调用同一入口，并增加实际变更基线的 Nx affected build 和隔离 Demo Host 进程。 [设计](../features/DESIGN_WORKSPACE_FORMAT_GATE.md) · [Oxfmt 官方 CLI](https://oxc.rs/docs/guide/usage/formatter/quickstart.html)

首次检查发现 189 个受管源码中 175 个需要格式化。仅作机械格式化时，规范化后的 TypeScript 语法树与 189 个原文件一致。12 个文件的格式化结果超过 500 行，因此按页面展示、快照轮询、授权决策、传输和测试夹具等职责拆分。另将已有 505 行 Python 账本中的命令解码移入同一套命令规范化契约，保留原入口及旧命令兼容性。最终检查覆盖 205 个手写 JS/TS 文件，受管 TypeScript 与 Python 文件均不超过 500 行。SDK 生成目录由 OpenAPI 漂移检查覆盖。

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `pnpm run format:check`（基线、安装后、首轮格式化、最终） | 1 / 1 / 1 / 0 | 起初脚本缺失。安装后的基线发现 175 个漂移文件。首轮格式化后单个测试文件需要再次运行格式化，随后稳定通过。最终检查覆盖 205 个源码。 |
| `pnpm install --frozen-lockfile` | 0 | 锁定安装验证 Oxfmt 0.80.0 及平台依赖。 |
| 存放在工作区的未格式化合成文件执行 `pnpm run format:check` | 1 | 门禁检出意图写坏的源文件。另一隔离目录验证格式器修复源文件，生成目录中的故意无效文件按原字节保留。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | TypeScript 构建、格式、lint、类型、单元、工具和生成 SDK 检查通过。拆分后首次 lint 的未用导入及严格类型检查发现的夹具引用已修复。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx affected -t build --base=HEAD --output-style=static` | 0 | 按当前工作区变更构建 7 个配置了 build 的项目。另解析工作流并验证无基线时回退到全项目 build。 |
| `pnpm run python:lint`、`pnpm run python:typecheck`、`pnpm exec nx run quant-engine:openapi-check` | 0 | 318 个 Python 文件通过 Ruff，Pyright 零错误，五份 OpenAPI 一致。 |
| `BYBIT_QUANT_TESTNET_HOST_PROBE=1 PYTEST_ADDOPTS='-x --tb=short' pnpm run python:test` | 0 | 812 项通过，用时 691.33 秒，含 331 条既有弃用警告。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | 官方 Plugin Manager 验证 DSH 0.2.2-rc.5 的安装、升级、无效升级拒绝、降级、卸载以及隔离 Profile 状态保留。交易所请求为零。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:test:paper-process --skip-nx-cache`（组合任务中的独立目标） | 0 | 重构后的进程夹具完成 4 笔内部模拟请求，其中 3 笔成交、1 笔风险否决。验证断线回执、进程和 socket 清理、Host 独立寿命及重启保护。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:test:demo-process --skip-nx-cache --output-style=static` | 0 | 9 项通过，用时 45.52 秒。并行首轮中一次 Demo 回放进程触发 8 秒冷启动等待上限。测试夹具复用现有 20 秒冷启动上限。 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:test:testnet-status-process --skip-nx-cache --output-style=static` | 0 | 串行复验 23 项通过，用时 63.65 秒，含 69 条既有弃用警告。首次与整仓测试并行执行时有两项 Testnet 夹具等待超时，整仓运行和单目标复验均通过。 |
| `pnpm run sbom`、Python SBOM 生成、`pnpm run security:deps` | 0 | TS 清单从 201 更新为 222 个 npm 组件。两份 SBOM 已生成，两套审计无已知漏洞。 |
| `git diff --check`、`gitleaks git --no-banner --redact --ignore-gitleaks-allow --log-opts='--all'` 和未忽略工作区的 `gitleaks stdin` | 0 | 空白与凭证扫描通过。 |

GitHub 已确认仓库为公开，最近的托管 CI 成功记录属于已提交的基线 `5fd3b08`。当前工作区仍需托管 CI 和真实交易所验收。 [GitHub CI](https://github.com/XueHua-s/dsh_bybit_plugin/actions/workflows/ci.yml)

## Installed Web Profile smoke

用官方 DSH `plugin --profile web add <archive>` 安装工作区构建产物，退出 0。通过 `dsh --profile web --patch <fixture> --host 127.0.0.1 --port 0 --no-open` 运行一次性 Profile，使用独立的 Demo 对账夹具。配置覆盖经附加 patch 提供。系统沙箱对 Web Host 阻断外部网络；同一策略的探针确认允许 loopback 并拒绝非 loopback 连接。

通过 Playwright 驱动 Chrome，关闭 DSH 预览和登录引导后打开 Bybit 侧栏，点击「刷新账簿」。面板桥接返回 `200` 与 `Cache-Control: no-store`，回执标明 `demo_reconciliation`。浏览器渲染出合成的 100 USD 权益、一笔 BTCUSDT 持仓及其止盈止损、一笔未成交挂单，探针退出 0。初次点击被一次性引导遮挡，随后通过界面提供的关闭按钮继续验收。停止浏览器和 Host 后，以官方 CLI 移除 Bundle 并确认它从临时 Web Profile 的合成配置消失，退出 0。真实 Demo 和 Testnet 交易接口仍待独立验收。
