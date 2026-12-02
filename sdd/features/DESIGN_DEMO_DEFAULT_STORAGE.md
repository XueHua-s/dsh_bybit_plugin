# Demo 默认文件隔离与只读旧源兼容

2026-12-03。按 [七场景冻结反例](../reports/DEMO_PROFILE_DEFAULTS_REVIEW_2026-12-03.md) 与协调者确认先记录drift：旧Demo默认复用root credentials/state与BYBIT_API变量，导致Testnet marker阻断Host，未知本机模拟历史混入Demo。`fixture_environment`及notes不是归属证据；凭证env不能证明状态归属。原件保留不等于能证明属于Demo。

## 决定

Demo新默认固定`bybit-quant/demo/{credentials,state}.json`，变量BYBIT_DEMO_API_KEY/SECRET。明确自定义路径/变量优先且保持严格foreign marker拒绝。Mainnet原live/路径不变。Testnet正常继续root与BYBIT_API_*；若root明确foreign（或已建立testnet/目标）则使用稳定testnet/目标，OAuth和凭证状态统一用该解析结果，避免误用/覆盖旧Demo root。

合法root凭证只有自身`env:demo`才可作Demo的只读兼容来源，仍把写目标设为demo/。混合归属时，独立Testnet目标仍可只读复用root自身明确testnet的凭证；状态也仅按自身证据复用。存在的新目标即权威，空文件/空pair不会触发旧凭证复活；配置的新目标错误保持拒绝。未知旧凭证不推测、不移走。无Demo凭证仍正常注册。

状态按自己的顶层env/environment明确且一致的环境证据判断，任一非空未知标记或两标记矛盾即不作自动归属；不认notes/fixture_environment，不以相邻凭证推定。未标记旧状态作为独立本机模拟历史保留，提供显式stateFile用法打开，不默认导入Demo。带确切归属且合法的旧状态可作只读fallback：始终以新环境目标为store.file，初次加载只读原件；用户实际mutate时才用既有原子完整写入写新目标。无自动双文件复制/覆盖/移动，回退仍有原件。每次refresh再次验证fallback归属；目标已有即不回读旧源。

显式foreign状态不能按corrupt重命名后覆盖：用专门环境冲突错误保留原件并拒绝。未标记显式自定义状态仍能按原用法读为本机模拟历史，不给旧数据补造环境标记。新建状态可记录当前配置环境，不改已有未知历史的归属。

## File Manifest与验证

`host-config.ts`委托新`environment-storage.ts`统一默认路径、只读凭证兼容及状态归属检查；保留原readCredentialsFile导出与错误合同。`state.ts`添加可选environment/readOnlyFallback，`host-runtime.ts`只接线。`bybit-oauth.ts`与credentials CLI共享目录选择，状态输出和写目标一致；CLI显式--env而默认testnet原用法保留。OAuth writer仍有foreign marker写前检查，不增加迁移器或交易权限。包内中英文README末尾说明新路径和未归属旧本机历史的显式stateFile入口。

正常Host apply回归`test/demo-profile-defaults.ts`：七旧场景、新Demo缺凭证、默认变量隔离、自定义优先、明确Demo旧凭证/有证据状态只读兼容、未知历史不导入、首次写新目标/原件字节不变、已有目标不复活旧数据、Testnet遇旧Demo目标一致、foreign marker严格拒绝、无网络/credential服务。合成文件均位于独立DSH_HOME，旧文件保留/回退另验，不访问用户私有文件。

局部设计9/10：无拷贝迁移状态机，统一环境解析与可证明来源，store继续负责原子写入。剩余I/O刷新前态与多进程常规store写入语义沿用原实现，以并发只读加载/完整目标写回归验证，禁止宣称资金操作或部署验收完成。
