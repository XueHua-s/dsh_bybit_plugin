# Protected local Bybit credentials / 本地凭证加密存储

The native owner launcher and standalone Bundle commands use the same versioned
AES-256-GCM envelope. The complete record is encrypted; the public header binds
its purpose, environment and (for native owners) Profile. This changes storage,
not trading permission, account identity or order approval.

On macOS the master key is provisioned in the current user's system Keychain on
first successful write. Keys never go into JSON, command arguments or logs.
Linux/headless deployments require an independently provisioned protected secret
mount. Set only its path, for example:

```sh
export BYBIT_QUANT_VAULT_KEY_FILE=/run/bybit-quant-secrets/master-key
```

The mounted file contains canonical standard base64 decoding to exactly 32 random
bytes, with at most one trailing LF. Provision it through the deployment's secret
manager, owner-only (0400 or 0600), outside the credential directory. User/file
symlinks and writable/foreign ancestors are rejected. Only the two exact,
root-owned macOS system aliases `/var` and `/tmp` are normalized. Do not place
key bytes in environment variables, the checkout, a Profile patch or beside the
encrypted JSON. An explicit bad mount never falls back to another key source.
Without a secure key source, new sensitive writes are refused; the previous file
is preserved. Linux does not silently initialize Secret Service or plaintext
storage.

Existing plaintext records remain readable with their original scope checks.
Reading or upgrading never rewrites them. `configure` and `link-dsh` still refuse
to overwrite an existing native owner record. To encrypt one existing native
record without re-entering its API pair, explicitly run:

```sh
uv run --project python --locked quant-engine-bybit-owner protect \
  --environment testnet --profile-ref existing-profile
```

For Demo use `--environment demo`. For a custom owner record add its existing
`--credentials-file /absolute/path/to/owner.json`. This is an opt-in file
migration, not a preflight or trading command. The CLI validates scope, encrypts
in memory, decrypts and compares the complete result, then replaces the unchanged
source atomically under the native record lock. Detected concurrent changes,
missing keys or mismatched data refuse replacement. Repeating `protect` validates
an already encrypted record and leaves its bytes unchanged. It creates no
plaintext backup. Writers outside the native CLI do not participate in its
advisory lock; source identity and bytes are checked immediately before commit.

Testnet `--oauth-credentials-file` and the Mainnet local source accept both old
plaintext and the shared encrypted `bybit-credentials` record. Testnet remains
Testnet; Mainnet requires `env: live` and becomes a `mainnet` frame only in the
existing private FIFO. Scope/UID/signature checks remain mandatory. No new
Mainnet authority is introduced.

Back up encrypted records and arrange independent secure recovery of their
master key. A JSON copy alone cannot be decrypted on another host. A legacy
plaintext-only executable cannot read the new envelope after an explicit
migration; there is no automatic plaintext downgrade or export. No credentials,
real Keychain or account are exercised by the automated fixture tests.

## 中文

原生 owner 与独立 Bundle 命令共用版本化 AES-256-GCM：完整记录加密，认证绑定
用途、环境，原生记录还绑定 Profile。存储变更不授予交易权，也不改变身份或单次
订单审批。macOS 首次成功写入时自动通过当前用户系统 Keychain 保管主密钥；不把
密钥放进 JSON、argv 或日志。Linux/headless 使用独立部署的受保护秘密挂载，环境
变量 `BYBIT_QUANT_VAULT_KEY_FILE` 只指定路径，不放密钥值。

挂载内容必须为标准 base64，解码恰32随机字节，最多一个末尾LF；由部署秘密管理
服务提供，文件归当前操作员所有且0400/0600，位于凭证目录之外。不接受用户/文件
symlink或可被其他用户写入的祖先目录；仅规范化macOS精确root拥有的 `/var`、
`/tmp` 系统别名。明确挂载出错不回退其他来源；无安全来源时拒绝新敏感写入，保留
旧原件，不静默生成明文或初始化Secret Service。

旧明文仍按原环境、Profile及身份校验只读兼容，读取/升级不修改。configure 与
link-dsh 继续禁止覆盖现有原生记录。上面的 `protect` 是明确选择的安全迁移：无需
重输API pair，验证旧记录、内存加密后解密逐字段一致、在目标锁内核对指纹及字节
未变，再原子替换。缺密钥、数据错误或检测到并发变化就拒绝替换；已加密重复调用
重验后保持字节不变，不生成明文备份。CLI以外写入者不参加其建议锁，提交前另核对
来源身份与字节，不把此锁描述为文件系统对任意外部编辑的事务锁。

Demo 用 `--environment demo`；自定义原生记录显式带原 `--credentials-file`。
Mainnet来源仍必须属于live，Testnet来源仍属于testnet；解密后继续原有UID/签名/
作用域检查与私有FIFO，不新增主网权限。密文及主密钥须分别安全备份/恢复；仅复制
JSON不能在另一主机解密。显式迁移后旧明文版程序不能读取新格式，不提供自动降级
明文。自动测试只用合成挂载和Mock，未接触真实用户Keychain、账户或凭证。
