# BUILD REPORT：Keychain 首次写入 Node stdin 编码 P1

日期 2026-12-03，实现者 selection_study，仅 W `$REPO`，仍为 1.7.2 候选 C。设计为 `DESIGN_KEYCHAIN_STDIN_ENCODING_2026-12-03.md`；独立审查、最终封包与真实托管系统复验由协调者另行负责。未提交/推送、改版本或接触真实账户/钥匙串。

## Drift / 可复现根因

托管 macOS 26 / Node 22.20.0 作业 `143968834263` 到达 snapshot_valid 后，在首次含字符串 input 的 spawnSync 前失败。独立无害 `/usr/bin/true` 实验证明显式 `encoding:'buffer'` 与字符串 input 的组合抛 ERR_UNKNOWN_ENCODING；没有 input 或 input 为 bytes 则成功。本机同 Node 22.20.0 再现相同有限矩阵；去掉 encoding 后字符串输入也成功且 stdout/stderr 均为 Buffer。

产品 systemCommand 与 hosted fixture.security 均使用该组合。原 credential-keychain mock 完全替换 spawnSync，没走真实 Node 选项解析，因而原通过没有覆盖这一实装错误。这不是凭据值、ACL、加密格式或账户权限的失败。

## 最小修改与归档影响

- `apps/dsh-plugin/src/lib/credential-key-store.ts`：只删 `encoding:'buffer'` 一行。默认二进制输出、UTF-8 字符串管道输入经真实子进程验证；固定 security 路径、过滤环境、stdin、无 -U/-A、超时、maxBuffer、唯一 winner 读回和安全失败策略均保留。
- `apps/dsh-plugin/test/fixtures/hosted-keychain.ts`：相同删除一行。无字符串 input 的 pytest 调用保持原样，六条件和真实 Native 跨语言/两首次进程断言不变。
- `apps/dsh-plugin/test/credential-keychain.ts`：原正常入口的每一 system-call 选项先原样通过真实 spawnSync 到无害 Node 子进程，核对 stdin pipe 完整字节数和原始非 UTF-8 Buffer；再使用原私有模拟系统存储。保持四进程首次并发、零旧 master、无初始化只读、同 winner、读回/无效 mount 不替换等断言。敏感数据比较改为等价布尔断言，失败也不打印 master 或其比较摘要。
- 同一测试以严格替身运行 hosted fixture 正常 main，验证临时 setup、独立 service、恢复/清理和六有限阶段，逐项缺失/重复均拒绝，原 stdout/stderr 哨兵不转发；不预填生产 master、不执行真实 security，不用产品 file backend 冒充 OS 通过。

只有运行源码影响 Bundle：crypto provider 的运行 JS/源图及编译使用它的入口需重新封装。两个 test 文件不在插件 `files` 发布列表，不进入 tgz。Python 与 wheel、wire/AAD、schema、UI、模型、交易和仓库版本不变；全部手写文件 <500 行。

## 失败先验 → 修正后验证

完整原始本地定点日志位于 `W/keychain-encoding-fix/`；有限机器收据 `sdd/reports/evidence/keychain-stdin-encoding-2026-12-03.json`。

| 真实命令 / 条件 | Exit | 观察 |
|---|---:|---|
| 新正常 `node test/credential-keychain.ts` 对旧编译产品 | 1 | 四首次创建入口无法完成；真实 Node parser 被执行，原完整 mock 不能掩盖 |
| 仅修产品、fresh build 后同测试，fixture 仍旧 | 1 | 四创建已通过，继续在 hosted fixture 的字符串写入边界失败 |
| 产品和 fixture 两处均修后同正常测试 | 0 | 四真实进程、pipe/Buffer、原安全断言、hosted 恢复/六条件全部通过；真实 Keychain 调用 0 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:build --skip-nx-cache` | 0 | fresh 编译产品，无缓存 |
| `node test/credential-vault.ts` | 0 | 原 vault 回归 |
| `node test/credential-host.ts` | 0 | 原 Host 凭证读取回归 |
| `node test/credential-actions.ts` | 0 | 原凭证操作回归 |
| `node test/oauth-managed.ts` | 0 | 原托管 OAuth 回归 |
| `pnpm --dir apps/dsh-plugin run typecheck` / `typecheck:tests` | 各 0 | 未新增依赖或宽松类型 |
| 三文件定点 oxlint、正确 repo cwd 的 oxfmt --check、git diff --check | 各 0 | 无新增警告，行数合规 |

一次最后的格式命令误从 app cwd 传 repo 相对路径，虽然工具 exit 0 却报告无匹配文件；不计作验证，已从正确 repo cwd 对三文件复跑并保存 format-final.log。两个先验 red 都完整保留，未按资源问题掩盖、未改时限/重试。

测试只回显固定结论，不记录 stdin、master/其摘要、原始子进程 stdout/stderr 或账户。无害子进程只消费输入并发固定二进制标记；系统边界严格替代 security，未知二进制拒绝。模拟 hosted 的六阶段只是夹具/解析测试，不声称已经通过真实 hosted macOS Keychain。最终真实系统、Native 跨语言和同 head CI 仍由协调者执行，任何后续失败保持未通过。

## 当前状态

此 P1 的确定性 Node 编码错误已本地 red→green，产品/夹具已冻结，不再并行构建。候选 C 必须重新绑定运行包 SHA，旧封包不能冒称包含修复。没有新 wheel、资金、交易或权限操作。
