# 工作区命令与 Lefthook 验收

2026-11-25（新加坡时间）。已补齐原始规格 §2 和 §22 的四个根命令。开发入口监听插件与 TypeScript 工作区包，通过 Nx 执行串行 Bundle 构建。完整检查复用静态门禁，包含 OpenAPI、依赖审计、工作区凭证扫描和独立进程测试。锁定的 Lefthook 2.2.2 在仓库钩子上执行暂存 lint、格式和类型检查。依赖安装和钩子执行均由工作区配置控制。 [设计](../features/DESIGN_WORKSPACE_COMMANDS_AND_HOOKS.md)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| `pnpm install --frozen-lockfile`、`pnpm exec lefthook version` | 0 | Lefthook 安装后的运行时版本为 2.2.2，当前仓库的 `core.hooksPath` 为已有的 `.githooks`。 |
| `pnpm dev`，一次性工作区实测 | 探针 0 | 初始化生成 Host、Client 和依赖产物。修改共享包后重建依赖与 Bundle，再修改 Client 后得到新浏览器产物。首次 Nx watch 方案的初次构建与监听登记之间漏掉依赖变更，改用先登记监听、再串行调用 Nx build 的入口。 |
| `pnpm graph --file=/tmp/bq-unified-project-graph.json` | 0 | 导出 9 个 Nx 项目，检查 DSH 到 SDK 及行情引擎到数据和执行包的项目依赖。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm check` | 0 | 通过实际的 `pnpm test` 入口执行 Bundle、TypeScript、SDK、工具、内部模拟盘进程及 Python 回归。Python 812 项通过，用时 617.16 秒，含 331 条既有弃用警告。静态、OpenAPI、依赖和凭证检查通过。 |
| `git commit`，一次性仓库，使用 `.githooks` | 1 / 1 / 0 | 实际 Git 调用 Lefthook，拒绝合成敏感路径及未格式化的暂存 TS，随后允许格式正确的测试提交。首次干净提交发现开发中断后的 Bundle 声明可能缺失，类型检查的 Nx 图因此加入自身 build 依赖。 |
| `pnpm run test:tooling` | 0 | 12 项隔离用例通过。覆盖实际扫描器拒绝未跟踪和部分暂存的合成凭证，忽略规则涵盖本地环境文件，并防止跟随外部符号链接。扫描器诊断不会出现在结果中。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify`、`pnpm security:secrets` | 0 | 验证最终源代码、Nx 类型检查依赖和钩子。历史、暂存区与工作区凭证检查通过。 |
| `pnpm run format:check`、`pnpm run typecheck:tooling`、`git diff --check` | 0 | 最终新增的开发入口和钩子脚本通过格式和严格类型检查。 |
| `pnpm run sbom`、Python SBOM 生成 | 0 | TS 清单记录 234 个 npm 组件。重建 Python SBOM。 |

CI 使用同一凭证检查入口。GitHub 托管工作流需验证本次变更。真实 Demo 与 Testnet 接口、生产 PostgreSQL 路径和发布仍是独立验收项。

## PostgreSQL 验收基线

使用 Maven Central 发布的 Zonky 17.12.0 ARM64 测试发行包。下载的 JAR 经 SHA-512 核对，POM 声明 Apache 2.0。PostgreSQL 17.12 在临时目录启动，禁用 TCP 并通过私有 Unix socket 使用 peer 认证，探针结束后停止服务。 [发行包](https://repo.maven.apache.org/maven2/io/zonky/test/postgres/embedded-postgres-binaries-darwin-arm64v8/17.12.0/) · [PostgreSQL 初始化文档](https://www.postgresql.org/docs/17/app-initdb.html)

以 SQLAlchemy 2.1.8、Alembic 1.20.1 和 Psycopg 3.3.8 对新库运行现有 `command.upgrade(config, "head")`。PostgreSQL 通过前五个 revision，在 `0006_ai_paper_decision_binding` 的 `ai_paper_cycle_receipts_no_update` 触发器返回 SQLSTATE `42601`。事务回滚后库中无业务表。探针退出 0 表示成功复现迁移失败。源码还确认运行时版本检查与 SQLite 文件备份使用 SQLite 专用接口。后续验收须通过 PostgreSQL 完整迁移、不可变约束、运行时存取与备份恢复。
