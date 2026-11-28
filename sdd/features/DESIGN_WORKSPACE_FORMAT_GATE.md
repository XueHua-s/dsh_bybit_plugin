# TypeScript 工作区格式门禁

原始规格 §2、§21 和 §22 要求 Oxfmt，并将 `pnpm format:check` 列入统一命令。当前基线只有 Oxlint，`pnpm run format:check` 退出 1，GitHub Actions 调用的 `pnpm run verify` 因此缺少格式检查。这是验收 AT-031 的一项缺口。

## 范围和约定

使用根 `.oxfmtrc.json` 和锁定的开发依赖。门禁覆盖 `apps/`、`packages/ts/` 与 `scripts/` 的手写 JavaScript 和 TypeScript，包括测试、脚本和 Bundle 入口。SDK 生成目录继续由现有 OpenAPI/SDK 漂移门禁检验。仓库根目录的两份未跟踪 DSH 参考源码不属于 Nx 项目。保留已有的单引号、两空格缩进及无行末分号惯例，不启用导入排序和模板内容格式化。

把 `pnpm run format:check` 纳入 `pnpm run verify`，由现有 CI Verify 步骤执行。`pnpm run format` 使用相同的文件集合。基线格式化若扩大文件超过 500 行，将按既有职责拆分，保留正常入口、工具注册、测试覆盖和公共导出。

浏览器入口保留 DSH 注册，图表、AI 状态展示和快照轮询维持各自的 React 生命周期。Python 模拟盘决策写入、后台 Agent 时间上限和 Bybit GET 回执解析分别移出原宿主模块，原有注册和调用入口继续使用同一规则。大型测试将启动、数据和关闭逻辑留在合成夹具，场景继续从原执行入口运行。Python 命令解码与规范化共同由命令契约持有，账本保留原函数名和持久兼容性。

CI 同时执行真实变更基线上的 Nx affected build，并通过隔离的 Demo 进程覆盖构建后的 DSH Host。GitHub 未提供有效基线时执行所有配置过 build 的项目。

## 验收

冻结安装可重装格式器。所有受管源码可通过格式门禁，且改坏的临时源码会使门禁失败。格式迁移需通过严格类型检查、单元测试、生成 SDK 检查、Bundle 打包及官方安装生命周期。核对源码行数上限，更新两份 README 和 SBOM，记录安全扫描及托管 CI 的实际状态。
