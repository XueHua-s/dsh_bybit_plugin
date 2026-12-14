# DSH 1.8.5 授权码验收

2026-12-13，基线 594cdd3。[设计与偏差](../features/DESIGN_DSH_MANUAL_PKCE_2026-12-13.md)。

## Build

本机授权面板增加独立的授权码表单和写入专用动作。回调或手动码两者先到先处理，
在当前会话中以 S256 对应的校验值兑换。保留旧访问令牌入口。列表和兑换异常仅返回
固定步骤标记。保持账户选择、凭证写入、交易权限和默认开关不变。配套引擎 0.5.5
仅修改用于生成 DSH 契约的模型及版本号。本次未执行数据库迁移。

## Verify Gate

| 命令 | 退出 | 观察 |
| --- | --- | --- |
| 在插件目录运行新增用例的 `node test/oauth-managed.ts`，使用旧版构建 | 1 | 旧版无法识别新动作，在旧路由校验处收到 422，预期 403 |
| `uv lock --project python --offline`、`uv run --project python --locked quant-engine-openapi --dsh --output contracts/openapi/quant-dsh.v1.json`、`pnpm run sdk:generate` | 0 | 锁文件只改本地引擎版本，重新生成请求和失败状态 |
| `node test/client-settings.ts`、`node test/oauth-managed.ts`、`node test/oauth.ts` | 0 | 掩码与清空、请求来源、错误尝试、重复提交、回调互斥、同次 PKCE、拒绝后不查询、旧授权保留和显式选择。外部传输均模拟 |
| 首轮 `pnpm run verify` | 1 | 同时启动的打包任务强制重建 dist，运行中测试短暂无法找到 cli/credentials.js。归档和构建目录均已复核该文件存在 |
| 结束打包后依次运行 `pnpm run verify`、`pnpm run typecheck:tests`、`pnpm run openapi:check`、`pnpm run python:lint`、`pnpm run python:typecheck` | 0 | 未跳过失败用例。Python 静态分析无报错和警告 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom`、`pnpm run security:deps`、`pnpm run security:secrets`、`git diff --check` | 0 | 两份 SBOM 已更新，依赖扫描无已知漏洞，敏感信息检查通过 |
| `UV_OFFLINE=1 node scripts/ci-artifacts.ts --output "$CANDIDATE/artifacts"`、`shasum -a 256 --check SHA256SUMS`、`zip -q -X`、`unzip -qt` | 0 | 本地候选含 10 个载荷及清单和摘要，构建时工作区尚未提交 |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive "$DSH_BUNDLE_ARCHIVE"`、`pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.3.0-rc.1 临时 Profile 安装、模拟升级、降级和移除。状态和模拟 OAuth 保留，交易所请求 0 次 |

## Release 与 Handoff

本机候选归档 SHA-256 为 `8b526e00b142b16c3abce8c26ee25520f3462c5cdf136ac81e1c9ba65cc8532c`。
在隔离的 DSH_HOME 中用 `dsh plugin --profile sdk add` 依次安装实际 1.8.4 和 1.8.5，均退出 0。
退出桌面后创建仅用户可访问的回退备份，保留原归档。用官方
`dsh plugin --profile desktop add "$DSH_BUNDLE_ARCHIVE"` 升级，退出 0。重启后插件页显示
1.8.5，面板显示主网需独立授权、对话触发和连接入口。逐项比较 11 份用户文件、受管配置及
其他依赖均相同，216 个 JS 文件与本地构建一致。`dsh plugin --profile desktop peers check`
升级前后均退出 1，已有其他插件的依赖问题，未涉及本插件。未更改这些插件或放宽版本限制。

分支与远端基线对齐，目标为原草稿 PR 的来源分支，不合并 main。推送检查由 Git 钩子执行。
旧授权未重试。新授权需要用户在官方页面确认。真实 UID、签名预检及实盘交易尚未验收。
回退按[升级和回退手册](../../docs/runbooks/dsh-bundle-upgrade.md)使用原 1.8.4 归档。
