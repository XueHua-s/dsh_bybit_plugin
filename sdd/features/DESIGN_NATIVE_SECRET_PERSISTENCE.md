# SEC14-01：Python 原生凭证安全持久化

2026-12-03。基线 HEAD `87adb34a2c9c3162cdee7fb5046bbd1085179202`；只在协调者新工树实施，原1.6.0源树、归档和用户环境不动。

## drift / 授权范围

原§14要求敏感数据安全保存；`_CredentialRecord.persist`目前把configure/link-dsh完整pair写成0600明文。文件权限并不等于加密。普通preflight/start以及Mainnet本地source也需要能读取新密文且保留旧数据只读兼容。修复不改变交易、授权、账户签名核验或FD内存传递。

## 决定与边界

复用锁定公开库cryptography的AES-256-GCM；完整JSON payload加密，随机96位nonce、128位tag。AAD绑定格式/版本、用途与环境，native记录另绑定profile_ref。共同wire已核定：format=bybit-quant-secret-v1、purpose、environment、context、key_id=local-master-v1、nonce/ciphertext/tag标准base64（恰12/任意有界/16bytes）。AAD是UTF8紧凑JSON数组[format,purpose,environment,context,key_id]；native-owner context=预期profile_ref，其余用途context为空。用途还含bybit-credentials/bybit-oauth-token/bybit-oauth-init/bybit-oauth-callback，环境仅demo/testnet/live。

主密钥32字节，macOS默认来自系统Keychain（service=bybit-quant.local-vault/account=local-master-v1），Linux/headless使用协调者核定的独立受保护外部挂载（不引入secret-tool覆盖风险）；不写入JSON/同目录旁车文件/argv/日志。外部挂载固定BYBIT_QUANT_VAULT_KEY_FILE，内容标准base64解码恰32bytes且最多末尾单个LF；仅接受独立受保护secret挂载；文件路径允许是非秘密配置，密钥值不得放环境变量。解密只能读取现存key，永不悄悄生成替代key。显式挂载错误不能回退其他后端。macOS使用Keychain的原子唯一性：add不带-U，主密钥仅stdin交互命令，重复创建从readback取得胜者，绝不覆写现存或锁定item。Linux无挂载即拒绝新写。

旧明文只读兼容，不在加载/升级时写回；跨环境/错profile/篡改/缺key一律固定诊断拒绝。configure/link-dsh保持原create-only合同：已有目标仍拒绝；新payload完整加密后才原子no-replace发布，失败保护原件且不残留敏感临时明文。协调者新增明确opt-in `protect` 子命令：验证现存native记录scope，在同目标进程锁内AEAD后解密逐字段一致，核对目标指纹/原字节未变后原子替换；已密文重验后幂等，无明文备份。缺key/错scope/检测到并发变化均拒绝并保全当前原件；正常读取绝不自动调用protect。TS显式更新原子写密文；Python仅适配共同格式读取JS Testnet/Mainnet source。owner只收原有继承FIFO的内存pair，不新增持久文件、自动交易或用户审批步骤。

所有新增私有文件/目录检查有界、regular、owner、mode及symlink；Darwin仅精确root拥有的/var→/private/var、/tmp→/private/tmp系统别名可规范化，任意用户/文件symlink拒绝；外部key与credential存储位置独立。系统命令只用绝对受信程序路径、无shell、不把key放argv，子进程输出只内部捕获并固定诊断；测试全部注入mock后端或独立临时外部key，绝不连接真实用户Keychain。

## File Manifest

- 新`credential_files.py`封装安全路径/文件读取与原子密文发布，供key挂载和owner记录使用。
- 新`credential_key_store.py`封装同步外部挂载/OS主密钥获取与并发初始化；新`credential_encryption.py`负责共同AEAD wire和严格解析，不泄漏给交易层。
- 修改`bybit_operator_launcher.py`的persist、native read与JS OAuth source read，并加入opt-in protect；必要时将record逻辑提取到`bybit_owner_credentials.py`保持≤500行；修改`bybit_mainnet_launcher.py`仅source read。`bybit_private_frame.py`内存解析/FD合同保持。
- 新针对性codec/key/files/正常launcher与跨语言回归；原configure断言改为密文事实，合成key挂载注入该测试及受控link-dsh测试，不接真实store。
- 新双语`docs/runbooks/credential-storage.md`并由Demo/Testnet/Mainnet原runbook链接，补存储边界、旧数据兼容、headless配置/备份密钥限制。engine直接依赖cryptography==50.0.2、版本0.4.0/lock/SBOM由协调者处理。

## Verify Gate / 独立复核

固定公开交叉向量：TS写Python读、Python写TS读；AAD环境/用途/profile错误、bitflip/truncation、重复JSON字段与非法编码都拒绝。正常configure Demo/Testnet和link-dsh持久化无raw pair；protect新旧、幂等、无明文备份及并发变动拒绝；preflight/start、Mainnet source新旧兼容且隔离；缺安全存储保留旧文件、不落明文。并发初创、nonce变化、目录/文件symlink、权限、外部挂载同目录拒绝、创建冲突/失败清理、日志/argv不泄漏。

只用Mock/临时数据库和密钥挂载，真实Keychain与账户验收保持未做。运行target pytest、ruff/format、pyright；协调者执行全门、独立审查/包门。每个手写文件≤500行。复杂度目标9/10：crypto、key管理和文件原子性各自隐藏细节，launchers仅两处边界接线；OS后端真实平台可用性需单列而非由mock推定。

共同协议依据：cryptography [AESGCM官方文档](https://cryptography.io/en/50.0.2/hazmat/primitives/aead/#cryptography.hazmat.primitives.ciphers.aead.AESGCM)；本机`man security`核对-i stdin命令、add-generic-password不带-U不更新已有项。原生读取保持同步；Keychain子进程仅捕获、固定诊断，不将输出/异常带回日志。跨语言公开向量由TS实现者写入`apps/dsh-plugin/test/fixtures/credential-envelope-v1.json`，Python独立校验；向量key/nonce由公开递增字节构成而非真实密钥。

## 0.4.1 drift：并发首次创建锁

2026-12-03串行全门的原并发protect测试出现os.open锁名ENOENT；独立scratch在未改源码下普通CLI主入口100新目录×4线程复现59/400失败，父dir fd有效、同名锁随后已存在且0600/nlink1。不能视为纯负载/采样问题，不改测试成功条件或吞永久ENOENT。证据在N/final-candidate/lock-race/。先以控制实验比较当前openat flags与项目retained-inode/O_RDWR模式，再只修改credential_files与直接回归，保持同一已有锁名防跨版本分裂。锁取得后及读写发布前验证稳定inode、canonical父目录/文件属性，拒绝symlink、替换、hardlink及foreign权限；并发创建采用明确创建者/现存锁路径，不盲目重试未知缺失。当前codec、key provider、launcher合同不改。

验证要求：普通protect真实线程/进程多轮新私有目录；确定性初创竞争、永久ENOENT、锁/目录替换及权限/链接拒绝，均核对原件。原全部crypto/跨语言/launcher门仍需通过。版本0.4.1/lock/SBOM/新轮由协调者处理，独立审查另人。本轮实现不能以概率压力通过替代确定性反例验证。

0.4.1实现冻结：EXCL创建/EEXIST后只打开现存inode，不捕获ENOENT；保留原锁名与5秒flock预算。ContextVar仅封装同步native事务的固定目录fd，锁前后和读写/发布前核对canonical路径、fd/命名inode及权限/单链接。数据硬链也拒绝，避免只保护一个别名留下明文。源码219行，75项整合回归与三轮线程/三轮进程压力通过；真实复验/边界见BUILD_REPORT_NATIVE_CREDENTIAL_LOCK_RACE_2026-12-03。未改其它生产模块。
