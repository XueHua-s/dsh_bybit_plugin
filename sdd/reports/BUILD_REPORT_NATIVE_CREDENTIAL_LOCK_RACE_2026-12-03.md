# 0.4.1：原生凭证 protect 并发初创锁修复

2026-12-03。原串行`pnpm run check`在`test_native_credential_protection.py::test_concurrent_protect_serializes_and_no_key_means_no_new_plaintext`唯一失败（1173passed/83skip），不是可按负载忽略的测试故障。先记drift、在N/final-candidate/lock-race独立复现，再只改`credential_files.py`及直接测试/SDD；codec、key provider、launcher、交易/授权/数据库逻辑未改。生产文件冻结SHA为`sha256:69bbdfcca4b25f865dc3411fb531224ca3be49ff0473411eb47ec881cd2c87c1`（219行），版本/lock/SBOM和新轮由协调者处理。

## 真实反例与定位

未改源码的普通`launcher.main(['protect',…])`、独立CSPRNG外部key挂载、每轮新0700目录/0600原记录：100轮×4线程共400调用，59次锁名openat返回ENOENT；错误时父fd仍有效，目录中随后已有同名0600/nlink1锁。旧正式0.4.0非editable轮再用4个真实Python进程经READY/GO同步普通CLI入口，12轮48调用中20次失败。全部原记录内容仍可解且key挂载已删除；安全元数据、完整反例/驱动保留在scratch，没有真实凭证/Keychain。

控制实验每组1200次并发新锁：

| 调用形态 | ENOENT数 |
|---|---:|
| dir_fd + O_WRONLY +非exclusive O_CREAT | 734 |
| dir_fd + O_RDWR +非exclusive O_CREAT | 768 |
| 绝对路径 + O_WRONLY + O_CREAT | 0 |
| 绝对路径 + O_RDWR + O_CREAT | 0 |
| dir_fd + O_CREAT\|O_EXCL；EEXIST后不带O_CREAT打开 | 0 |

该控制实验隔离出本Darwin文件系统的并发非exclusive openat创建路径；不能仅换O_RDWR或增加重试。不是依赖一轮概率通过判断修复。已有`local_database_lock.py`的retained-inode/flock、O_RDWR/NOFOLLOW/NONBLOCK模式可沿用，但账户helper本身仍用非exclusive openat、且命名合同不同，直接转接不能修复这个已证路径；不为本次修改相邻模块或改变原锁名。

## 最小生产变化

明确区分创建者和已有锁：先EXCL创建；仅捕获EEXIST，随后无O_CREAT打开现存inode。永久ENOENT、被删除/重定向的名字不重建、不盲重试。保留`.owner.json.lock`原命名，稳定inode不unlink，原5秒flock预算不变。

取得锁前后及读/发布边界，检查canonical路径对应的父目录fd、锁fd与命名inode一致，验证owner/mode/nlink/regular；拒绝symlink、替换、硬链、foreign权限/FIFO。同步native事务内部以ContextVar隐藏固定目录fd的复用，读/临时密文/比较/原子发布使用同一物理目录，外部caller API不变。数据文件也必须单链接，避免opt-in只改一个硬链名而留下明文别名。锁/目录发生替换即拒绝且原件保留；不声称对任意同UID外部编辑提供文件系统CAS，原建议锁边界保持。

## 确定性与压力复验

新增`test_credential_file_lock.py`12项：确定性注入已证非exclusive创建ENOENT（正常protect必须走安全协议）、永久缺失及EEXIST后缺失不重试、锁inode替换、canonical父目录替换、symlink/hardlink/FIFO/权限/foreign-owner拒绝、数据硬链拒绝、持锁期间unlink不重建；全部核对原字节或最终同内容密文。

修复后相同普通入口三轮各100目录×4线程，合计1200调用零失败；三轮各12目录×4真实新Python进程，合计144调用零失败。每轮原内容可解、独立key挂载删除；EEXIST按明确已有锁协议处理，不计为产品失败，未吞任何ENOENT。真实原始receipt目录链接见机器回执，未将压力输入密钥/记录复制Git。

实际命令（仓库新工树根；下列最终退出0）：

```sh
python/.venv/bin/python N/final-candidate/lock-race/reproduce.py 100
python/.venv/bin/python N/final-candidate/lock-race/process-protect.py 12
BYBIT_QUANT_TESTNET_HOST_PROBE=1 uv run --project python --locked pytest python/apps/quant-engine/tests/test_credential_file_lock.py python/apps/quant-engine/tests/test_native_credential_protection.py python/apps/quant-engine/tests/test_credential_encryption.py python/apps/quant-engine/tests/test_credential_vectors.py python/apps/quant-engine/tests/test_bybit_operator_launcher.py python/apps/quant-engine/tests/test_bybit_mainnet_launcher.py -q --tb=short
uv run --project python --locked ruff check python/apps/quant-engine
uv run --project python --locked ruff format --check python/apps/quant-engine
uv run --project python --locked pyright python/apps/quant-engine
```

N为`$ACCEPTANCE_ROOT`，头两命令分别独立跑三次；整合回归**75passed/15.95s**，含原普通CLI/受控Host链接/新旧源本地Nautilus/两向量，未跳过并发测试。全engine Ruff/289文件format/Pyright最后通过。新增单元的首个正例曾用过短合成pair，被原凭证校验正确拒绝；改成合法合成输入后重跑。新unit最后一个nested-with引起SIM117，按项目风格合并后重跑12项通过；无产品放宽。

## 边界、独审与交付

单文件219行，未引入新依赖或改变AEAD wire/兼容读取合同。独立审查与本实现者分离。六轮0.4.1物证及正式f379 Bundle重验另在D6/evidence：应使用真正不可editable Q环境，PG/公共WS按原时窗重跑，不把旧0.4.0运行直接改标签。本开发回执不代填整套最终门、真实Keychain/账户或盈利验收。
