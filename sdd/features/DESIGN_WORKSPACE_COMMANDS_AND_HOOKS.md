# 工作区开发命令与 Git 门禁

原始规格 §2 和 §22 要求 Lefthook 和统一的 `pnpm dev`、`pnpm test`、`pnpm check`、`pnpm graph`。基线根清单缺少四个命令，Git 通过仓库钩子直接运行现有 Node 检查。已有的 `pnpm run verify` 聚合 TypeScript、SDK 与 Bundle 验证，Python 检查有单独入口。

`pnpm dev` 先注册 Bundle 与 TypeScript 包的文件监听，再通过已有 Nx build 图构建。重叠编辑合并到下一次构建，避免多个写入者争用产物。Nx 的直接 watch 方案会在初次构建后才注册监听，且多项目变更可能派发重叠构建，因此此处由工作区入口负责协调。交易进程通过各自的 CLI 启动。 `pnpm graph` 使用 Nx 项目图。 `pnpm test` 构建 Bundle 并执行单元、独立内部模拟盘进程及带已构建 Host 的 Python 回归。 `pnpm check` 复用 Verify Gate，再执行 OpenAPI 检查、Python 验证和依赖、凭证扫描。

仓库钩子由锁定版 Lefthook 调用现有的 Node 检查。Git 的 `core.hooksPath` 由开发者设置，依赖安装不写 Git 配置。暂存文件同工作区有重叠编辑时，钩子继续拒绝检查错位的内容。凭证检查覆盖 Git 历史、暂存区和 Git 未忽略的工作区文件，固定错误消息不转发扫描器输出。敏感文件名在读取内容前拒绝，扫描正文跳过符号链接及被替换为目录链接的路径。

验收包括在一次性工程中实际触发监视重建、导出 Nx 图检查项目边、通过真实 Git 调用 Lefthook，以及用合成输入证明未跟踪文件和部分暂存文件的凭证扫描会失败。整个项目执行本地检查，托管 CI、真实交易接口和正式发布分别记录。
