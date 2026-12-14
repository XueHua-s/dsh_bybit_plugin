# SEC14-01：Python 原生凭证加密实现回执

2026-12-03。工作树 `$WORKTREE`，基线 HEAD `87adb34a2c9c3162cdee7fb5046bbd1085179202`。按协调者授权实现；原1.6.0树/归档与真实用户文件不修改。需求drift与manifest先记录于 [设计](../features/DESIGN_NATIVE_SECRET_PERSISTENCE.md)，操作见 [双语存储runbook](../../docs/runbooks/credential-storage.md)。实现与独立审查、TS作者、发布协调分开。

## 问题与结果

configure/link-dsh原来通过同一persist函数把raw pair写成0600明文；权限不等于加密。现在新记录的完整payload在内存中用锁定的 `cryptography==50.0.2` AES-256-GCM加密，磁盘临时文件和最终文件都只有密文。configure/link-dsh保持create-only，存在目标仍拒绝；preflight/start、Testnet JS OAuth source和Mainnet本地source同时支持严格新密文与旧明文只读，不在加载/升级时自动重写。FD进入owner的原内存pair、UID/签名/权限/单次批准与交易逻辑未改变。

新增明确opt-in `quant-engine-bybit-owner protect --environment demo|testnet --profile-ref … [--credentials-file …]`：验证已有native记录、内存加密、解密逐字段一致、在同目标文件锁下核对指纹与字节未变，再原子替换。已密文重验后幂等，缺key/错scope/检测到并发变化拒绝，不生成明文备份。普通读取和configure不隐式迁移。锁覆盖所有本产品native写入口；外部编辑不参加建议锁，提交前另核对来源，未把它描述为任意外部写入的文件系统CAS。

## 共同协议与安全边界

TS与Python共同核定8字段：`format=bybit-quant-secret-v1`、purpose、environment、context、`key_id=local-master-v1`、nonce、ciphertext、tag。nonce12bytes/tag16bytes标准base64，随机nonce；AAD为UTF8紧凑JSON数组 `[format,purpose,environment,context,key_id]`。用途区分 bybit-credentials/bybit-oauth-token/bybit-oauth-init/bybit-oauth-callback/native-owner。native-owner context必须是预期Profile，其余为空；env只为demo/testnet/live，Mainnet的live只在原FIFO内映射mainnet。解密后仍执行原native/JS字段与身份校验。

macOS默认系统Keychain service `bybit-quant.local-vault`、account `local-master-v1`；lookup只读，创建用系统`security -i`的stdin交互命令，不带-U，以Keychain原子唯一性防止覆盖已有胜者，再readback。主密钥不放argv/JSON/旁车文件/日志；固定系统可执行路径、无shell、子进程输出仅内部捕获，过滤动态loader环境。解密从不初始化替代key。

协调者明确接受Linux/headless首版仅安全外部挂载，不引入有覆盖风险的secret-tool初始化。`BYBIT_QUANT_VAULT_KEY_FILE`只含路径，文件内容canonical标准base64解码恰32bytes，最多末尾一个LF，owner-only，且在凭证目录之外；明确挂载错误不退OS。无来源拒绝新写，旧读仍兼容。文件读取有界/regular/owner/mode，用户与文件symlink拒绝；仅Darwin精确root拥有的 `/var→/private/var`、`/tmp→/private/tmp`系统别名规范化以保持原CLI正常临时路径。

AESGCM参数与认证失败语义核对 [锁定50.0.2官方文档](https://cryptography.io/en/50.0.2/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM)；系统stdin命令及不-U语义核对本机 `man security`。没有真实用户Keychain/Secret Service验收。Linux无安全来源时不能宣称一键安全持久化已可用；常规macOS托管OAuth没有新增产品步骤。

## 文件 / 结构

- 新 `credential_encryption.py`（127行）只负责共同codec；`credential_key_store.py`（87行）只负责同步主密钥来源；`credential_files.py`（145行）负责有界读取、native锁、原子密文发布。
- 修改 `bybit_operator_launcher.py`（378行）的persist/read/JS source与protect子命令；Mainnet launcher仅替换本地source读取边界。未修改quant_execution、原FIFO合同、数据库或任何策略/风控数值。
- 新三份针对性测试：codec/key/files（238行）、native protection（163行）、共享vectors（52行）；原launcher测试扩展密文分支/安全挂载与link-dsh密文断言（462行）。没有手写文件超过500行。
- 新双语runbook并在Demo/Testnet/Mainnet原runbook链接。版本0.4.0、直接依赖、lock/SBOM由协调者处理，不是本实现者改动。

复杂度自查9/10：密码学、取钥、私有文件三个深模块各隐藏独立知识，交易层只在读写边界接线；未复制交易权限。真实OS后端可用性与建议锁的外部编辑边界明确，未由mock或设计评分代替实际验收。

## 实际命令与结果

均在上述新工作树根执行，以下最终命令exit0：

```sh
uv run --project python --locked pytest python/apps/quant-engine/tests/test_credential_encryption.py python/apps/quant-engine/tests/test_native_credential_protection.py python/apps/quant-engine/tests/test_credential_vectors.py -q
BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest python/apps/quant-engine/tests/test_bybit_operator_launcher.py python/apps/quant-engine/tests/test_bybit_mainnet_launcher.py -q
uv run --project python --locked ruff check python/apps/quant-engine
uv run --project python --locked ruff format --check python/apps/quant-engine
uv run --project python --locked pyright python/apps/quant-engine
git diff --check
```

第一组 **36 passed / 0.28s**，第二组 **27 passed / 16.02s**。后者实际运行built Host→link-dsh，不把条件skip当通过，并把Demo native-owner、Testnet native-owner、Testnet JS OAuth三条旧明文/新密文源分别传入原本地Nautilus Sandbox进程。Mainnet仅mock/FIFO读侧；无真实请求。Ruff通过，288文件已格式一致，Pyright0 errors/warnings。

覆盖：完整payload无raw pair；nonce变化；合法编码的ciphertext/tag bitflip、改头且重绑定预期env/Profile仍因AEAD拒绝；严格字段/重复JSON/非法base64；显式key错误不fallback；目录/文件symlink/权限/同目录挂载拒绝；mock Keychain并发读同一胜者、无secret argv与loader注入；旧明文读不查key不写文件；protect正常/幂等/并发/缺key/错scope/来源改变；无明文备份与临时残留。

共享公开向量 `apps/dsh-plugin/test/fixtures/credential-envelope-v1.json` 由TS实现者提供，key_bytes为0..31、nonce_bytes为0..11，仅测试。两例（Testnet普通credentials、Demo native-owner）Python能解TS密文，Python按同固定nonce重新seal的密文/tag及全部字段逐字节相同。普通跨语言CLI的独立复核由另一审查者运行，结果另列，不由本回执自认独审。

## 失败 / 调整保留

| 首次命令/现象 | 原因与处理 | 最终状态 |
|---|---|---|
| 手动直接调用venv的pyright，不指定项目/解释器，报旧Python语法与missing imports | 工具选中系统环境；指定python项目/venv验证，再运行正常uv工程命令，无放宽规则 | 最终正常门0 |
| 新旧launcher首轮3 failed / 24 passed，三个新增密文子进程exit2 | fixture显式env未转发非秘密FILE路径，产品按设计无来源拒绝；只补测试挂载路径，不加时、不改产品fallback | 原正常门27 passed |
| 联合全engine format曾遇联合写入中的interop测试尚未格式化 | 不改对方文件，通知相关执行者完成后再check | 最后288格式0 |

## 封存影响与未完成

轻量实际核对当前与v4 base冻结行为依赖：96项对96项，changed_keys为空；未改研究清单/quant_execution/历史经济结果，不为本修复重新计算研究收益。也没有schema迁移或用户数据迁移。

本实现范围源码已供独审，机器回执含最终文件hash。最终全仓工程/安全门、TS包/非editable wheels、SBOM、归档SHA/官方安装和独立复核由协调者完成。真实Keychain、真实私有Demo/Mainnet账户、实盘成交与财务结果未验，未运行交易、提交或推送。
