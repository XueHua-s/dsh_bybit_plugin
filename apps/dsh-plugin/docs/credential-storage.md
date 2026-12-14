# Standalone credentials

Use **Settings → Connect with Bybit OAuth** for the normal DSH-managed connection.
The standalone commands support native-owner deployments that need a local file.
New API pairs, OAuth access/refresh tokens and pending PKCE records are encrypted.

macOS keeps the master key in the current user's Keychain. Linux/headless requires
an independently provisioned, owner-only secret mount outside the credential
directory. Set `BYBIT_QUANT_VAULT_KEY_FILE` to its absolute path. Its contents must
be standard base64 decoding to exactly 32 random bytes, optionally one final LF.
Keep the key in your deployment secret manager; do not put its value in a shell
command, environment variable, Profile, JSON or repository. Linux does not
automatically provision Secret Service. Without a safe source, new sensitive
writes fail and preserve existing records. An invalid explicit mount never falls
back to Keychain. Empty Profiles and old plaintext reads require no vault key.

Old files remain readable and are never migrated merely by loading or upgrading.
To protect existing valid files without re-entering their secrets, run from the
installed Bundle directory:

```sh
npm run credentials -- --env=testnet protect
npm run oauth -- --env=testnet protect
```

Use `--env=demo` for Demo API pairs, or `--env=live` for Mainnet files. OAuth
supports Testnet and Mainnet. `credentials status` and `oauth status` show presence
without printing values. `credentials clear` stores an encrypted empty marker;
`oauth clear` removes this environment's standalone OAuth files and selected pair.
File operations do not revoke venue grants or change DSH-managed records.

`protect` validates the selected record, encrypts and verifies it in memory, then
atomically replaces the unchanged source. Already protected records are checked
and left byte-identical. No plaintext backup is created. OAuth migration handles
each present file separately; an error may follow earlier successful migrations.
Retry after resolving it. Cross-environment or malformed records are refused.
The secret-free write lease releases automatically if a process exits abnormally.

Keep ciphertext and master-key recovery material separately protected. A copied
JSON alone cannot be decrypted on another host. Old plaintext-only programs
cannot read this format. Keep encrypted records and private recovery backups
when rolling back; there is no automatic plaintext export or downgrade.

## 中文

正常连接优先使用「设置 → 使用 Bybit OAuth 连接」，由 DSH 凭证服务管理。
独立命令用于需要本地文件的原生 owner。新 API pair、OAuth access/refresh token
与待完成的 PKCE 记录都加密保存。macOS 自动通过当前用户 Keychain 保管主密钥；
Linux/headless 须由部署秘密管理服务提供独立、仅操作员可读的挂载文件，位于凭证
目录之外，`BYBIT_QUANT_VAULT_KEY_FILE` 只指定绝对路径。文件内容为标准 base64，
解码恰32随机字节，最多末尾一个LF。不要把密钥值放进命令、环境变量、Profile、
JSON 或仓库。Linux 不自动初始化 Secret Service。缺安全来源拒绝新敏感写入并保全
原件；明确挂载出错不回退 Keychain。空 Profile 与旧明文只读不初始化密钥。

上面的 `protect` 是自选迁移，不用重新输入已有秘密。Demo pair 用 `--env=demo`，
Mainnet 文件用 `--env=live`；OAuth 支持 Testnet/Mainnet。`status` 只显示配置情况，
不打印秘密。凭证 `clear` 保存加密的空标记；OAuth `clear` 删除本环境的独立 OAuth
文件及已选 pair，不撤销交易所授权、不改 DSH 托管记录。

迁移先验证旧数据，在内存加密并解密复核，再核对来源未变后原子替换。已加密记录
重验后字节不变，不生成明文副本。OAuth 对各现存文件分别迁移，中途报错前可能已有
部分成功；解决问题后重试。错环境、格式错误会拒绝。无秘密的写租约会在进程异常
退出后自动释放。加载、升级不自动迁移旧文件，也不授予交易权。

密文和主密钥恢复材料分别保护；仅复制 JSON 无法在另一主机解密。旧程序不能读取
新格式。回滚时保留密文和私有恢复备份，不自动导出或降级为明文。
