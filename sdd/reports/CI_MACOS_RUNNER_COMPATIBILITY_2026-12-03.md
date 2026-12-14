# macOS Keychain CI 跑手兼容性修正

## 已证失败与 drift

1.7.0 的 GitHub 运行 `47008041899`、作业 `143918325378` 实际镜像为 `macos-15-arm64`。失败发生在完整锁定依赖的 `uv sync --project python --locked --all-groups`：构建 `nautilus-trader==1.231.0` 源包时，Cargo 工作区引用的 `<uv-sdist>/src/examples/tutorials/Cargo.toml` 缺失。该运行没有到达真实隔离 Keychain 步骤，不能记为钥匙串互操作失败或通过。原始详细日志仅保留在协调者的临时证据目录，本文不复制它。

锁定版本的 CPython 3.12 ARM64 macOS wheel 标签为 `macosx_26_0_arm64`（macOS 26.0+），macOS 15 无法使用它。[PyPI 固定版本文件列表](https://pypi.org/project/nautilus-trader/1.231.0/#files) 支持该平台要求；[GitHub 官方跑手列表](https://github.com/actions/runner-images#available-images) 将标准 `macos-26` 列为 ARM64。这里修正的是 CI 环境与锁定 wheel 的不匹配，不修改依赖来绕过验证。

## 最小设计与实施

只在 `$REPO` 的 `.github/workflows/ci.yml` 中，将现有 `macos-keychain.runs-on` 从 `macos-15` 改为 `macos-26`，附两行说明。job 名称、CPython 3.12、完整 uv 锁同步、真实 runner 隔离 Keychain 的创建/恢复/清理与互操作测试、25 分钟时限及所有其他作业/门原字节保留。无打包文件、包版本、依赖、锁文件、旧证据或正式归档变更。

## 定点静态验证

- 保存修改前 workflow 后，Python 精确替换比较确认：全文唯一差异是上述 runner 值与两行注释，其他 workflow 字节完全相同；同时断言完整 `--locked --all-groups`、`hosted-keychain`、真实 pytest 入口、`trap restore_keychains EXIT` 与 25 分钟时限仍存在。实际 exit 0。
- 对插件 package、pnpm lock、uv lock、engine pyproject 和已封存 1.7.1 tgz 作修改前后 SHA256 比较，全部相同。机器静态回执保留在 `$EVIDENCE/ci-runner-review/static-receipt.json`，不包含原始失败日志。
- `git diff --check`：exit 0。未提交、推送或触发远端运行。

本地静态通过只证明定点修改和原门保留。新 PR head 的 GitHub `macos-26` 作业仍待真实运行，须核对同一 head 的依赖同步、真实 Keychain 互操作结果和清理后才能更新 CI 验收状态；不把本修正预写为远端通过。
