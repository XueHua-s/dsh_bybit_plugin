# P1：首次 macOS Keychain 写入的 Node stdin 编码修正

状态：改产品前先记录 drift/设计，并先写失败回归。仅 W 新工树，仍为 1.7.2 候选 C；不改版本、wheel、权限或其他行为，不提交/推送。

托管 macOS 26 / Node 22.20.0 作业 `143968834263` 在 `snapshot_valid` 后、第一次含字符串 input 的 spawnSync 前失败。独立 `/usr/bin/true` 无敏感输入实测 `{encoding:'buffer',input:string}` 抛 `ERR_UNKNOWN_ENCODING`；Buffer input 或无 input 成功。本实现者用同一本地 Node 22.20.0 与无害 true 再现相同三条件，没有调用 security。产品 `credential-key-store.ts::systemCommand` 与 hosted fixture 的 `security` 都有此组合；原 Mock 完全替换 spawnSync，绕过了 Node 选项解析，未覆盖本缺陷。

最小修正：删除这两个调用的 encoding 字段，使用 spawnSync 默认二进制 stdout/stderr 与字符串 stdin 的 UTF-8 管道输入。固定 `/usr/bin/security`、参数、过滤环境、超时、maxBuffer、无 -U/-A、并发首次读回唯一 winner 和安全失败策略均不变。fixture 无 input 的 pytest 调用无需变动。[Node 22.20.0 spawnSync 文档](https://nodejs.org/download/release/v22.20.0/docs/api/child_process.html#child_processspawnsynccommand-args-options) 与本地真实子进程共同验证默认行为；不能只对 CSS/选项字符串作存在断言。

回归在原 `test/credential-keychain.ts` 内扩展：每次产品 system-call 选项先原样通过真实 Node spawnSync 到无害 Node 子进程，验证 stdin 已完整经 pipe 读到且 stdout 为原始非 UTF-8 Buffer，才执行测试私有原子存储替身。保持四真实进程并发、缺失 master 不初始化、同 winner、只读/无效 mount 不替换断言。未知二进制必须拒绝，实际 security 调用数为零。

同一测试再通过测试 hook 驱动 hosted fixture 的正常 main：替代所有 security 为临时内存/文件状态，真实 Node 解析每一调用的选项；uv 替身仅产生六个有限合成阶段及一条不得转发的额外输出。核对完整创建/验证/恢复/清理、六阶段严格覆盖、独立 setup service 已删除且没有预设生产 master，未调用真实 Keychain 或用 file backend 冒充。该测试只证明 fixture/Node 边界，不声称真实 hosted 系统已通过。

File Manifest：运行源码 `apps/dsh-plugin/src/lib/credential-key-store.ts`；测试/夹具 `apps/dsh-plugin/test/credential-keychain.ts`、`apps/dsh-plugin/test/fixtures/hosted-keychain.ts`；本设计、对应 Build 报告/有界证据。均保持单文件 ≤500 行，无新增依赖。产品源码会影响 Bundle 的加密提供者运行 JS/源图及使用它的编译入口；两个 test 文件不在 files 发布列表，不进入 tgz。Python/wheel、schema、UI、模型和交易逻辑不变。

门：先在原有编译产品上跑新正常入口回归，保留稳定 red；最小修正后 fresh build 再 green；应用/测试 types、定点 lint/format 和既有 credential regressions。仅记录退出码、有限条件/计数、源码与日志 SHA，绝不回显 stdin、master/其摘要、原始子进程 stdout/stderr、账户或凭据。原 hosted 六条件及真实跨语言首次两进程仍由协调者的隔离 GitHub runner 另验，不改其断言。
