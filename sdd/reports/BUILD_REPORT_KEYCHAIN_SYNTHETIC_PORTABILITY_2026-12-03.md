# Build：Keychain 合成边界的 Linux 临时目录

日期 2026-12-03；基线 `777ddb3c5ac2c59cca846b95566cbefe9a4fbb26`。仅修改 `apps/dsh-plugin/test/credential-keychain.ts` 和本 SDD 记录/有限证据；不改产品、真实 hosted fixture、CI、版本、封包或 wheel，不提交/推送。独立审查由协调者另行安排。

## Drift 与失败先验

协调者报告 CI `47030126630` 的 macOS 26 真钥匙串六阶段与 cleanup 已通过，但 Ubuntu 工程在合成 hosted 替身处失败。本地以 Node 22.20.0、UID 1000、只读 root/source、network none、独立 `/tmp` 实际运行旧正常测试：exit 1。外部只记录有限分类的诊断 preload 再跑也 exit 1，精确捕获原 `mkdtemp('/private/tmp/bybit-keychain-ci-')` 的 `ENOENT/missing_parent`。运行前后 `/private/tmp` 都不存在。

旧测试把平台模拟成 darwin，但只替代了 security/uv 边界，真实 hosted fixture 的 macOS 物理临时根尚未适配。四个产品首次并发创建在该断言之前已通过。此为测试替身平台假设，不能据此改产品、真实托管 setup 或扩大权限。

首次 Docker bind 因 daemon 看不到宿主临时目录而 exit 125，未进入测试，另存基础设施失败；随后将公开测试、fixture 与原编译文件复制入独立镜像，正常测试无需宿主挂载。缓存镜像为仓库既有固定摘要的 Linux ARM64 Alpine/Node 22.20.0；Node 与 CI 一致，不能冒称完整 Ubuntu 24.04 x64 runner。

## 可检验设计 / 最小边界

只在该测试生成的 hosted preload 中，严格断言完整前缀 `/private/tmp/bybit-keychain-ci-`，映射到测试自有、已 realpath 的私有物理目录；不创建系统 `/private/tmp`，不改真实 fixture 的 macOS 路径。临时 keychain 的创建/删除断言改为精确生成目录下的固定文件，替代宽泛平台前缀检查，并验证退出后该目录已移除。未知前缀拒绝。

保留真实 Node stdin/binary 选项解析、四进程首次创建与同 winner、只读不初始化/不替换旧 master、无效显式 mount 失败、0700/0600、setup 独立 service、零生产 master 预填、过滤原始输出、恢复/cleanup、六阶段完整性及逐项缺失/重复拒绝。模拟不执行真实 security、uv、账户或 Native 系统存储。

## Verify Gate / 实际结果

| 真实命令 / 条件 | Exit | 有限结果 |
|---|---:|---|
| `python3 W/keychain-linux-portability/run_probe.py red` | 驱动 0；测试各 1 | 正常测试与有限诊断各运行一次；固定 mac 前缀的 missing_parent |
| `python3 W/keychain-linux-portability/run_probe.py green` | 驱动 0；测试各 0 | 与 red 相同的非 root、只读、离线 Linux 场景，正常与诊断均通过 |
| `node test/credential-keychain.ts`，app cwd，macOS / Node 22.20.0 | 0 | 原真实 Node 选项边界、并发与 hosted 合成断言全部通过；真实 Keychain 调用 0 |
| `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 | 测试严格类型检查 |
| `pnpm exec oxlint apps/dsh-plugin/test/credential-keychain.ts` | 0 | 无新增警告 |
| `pnpm exec oxfmt --check apps/dsh-plugin/test/credential-keychain.ts` | 0 | repo cwd，目标实际匹配 |
| `git diff --check` | 0 | 当前补丁格式有效 |

Linux 两次 red 与两次 green 的实际 UID 均为 1000，Node 为 v22.20.0；运行前后 `/private/tmp` 均不存在。镜像仅含公开测试/原 fixture/原编译文件，root/source 只读，测试文件由 root 所有，临时状态只在独立 tmpfs；容器 `--rm` 后移除。镜像构建不是项目产品构建，未操作 dist。

机器记录逐字比较产品 `credential-key-store.ts`、真实 `fixtures/hosted-keychain.ts` 与 CI 相对基线均相同；本任务唯一非 SDD 修改为 201 行的测试。它不在插件 `files` 发布列表，Bundle/wheel 字节无需变化。协调者另写的其他验收文档不属于本任务改动。

私有实际驱动、命令数组、镜像标识、基础设施失败及原日志位于 `W/keychain-linux-portability/`；有限机读摘要为 `sdd/reports/evidence/keychain-synthetic-portability-2026-12-03.json`，保留源文件与日志摘要，不含值、原始子进程输出或凭证。此定点修正已冻结，无需产品重构建；最终同 head GitHub 与独立复核由协调者执行。真实 macOS hosted CI 仅引用协调者报告，未用合成替身替代其证据。
