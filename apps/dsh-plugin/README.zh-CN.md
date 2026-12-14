# DeepSeek Harness 的 Bybit Quant 插件

Bundle 1.8.5 · Python 引擎 0.5.5

将归档保存在长期保留的目录，再从 DeepSeek Harness 的「插件」面板安装。Profile 会记录归档路径。打开「Bybit → 设置 → 使用 Bybit OAuth 连接」，按 UID 选择子账户。如果没有自动返回，请在五分钟内将本次页面的授权码填入「本次授权码」并兑换。只有已兑换的访问令牌才使用「已有兑换好的访问令牌」。请勿把授权信息发到聊天。新安装默认使用 Testnet。主网交易需要独立的原生执行进程和明确审批。

上述 OAuth 连接不需要额外的配置 Bundle。安装、启用、替换和移除均由官方 **Plugin Manager** 管理。不要手改受管理的 Profile 文件。

## 高级非秘密配置

只有连接原生服务或修改高级设置时，才需要单独的 configuration-only Bundle。

1. 由部署操作员保留当前 `bybit-quant` Host 的完整 config，并检查优先级更高的覆盖项。配置层会替换整个 config 对象，不能假设遗漏字段会自动合并。
2. 准备有独立名称和版本的本地配置 Bundle。在清单中声明 `dsh.bundle.patch`，补丁指定 `bybit-quant` 和完整 config。只包含非秘密设置和路径。
3. 先安装并启用 Bybit Quant 产品，再从「插件」面板安装配置 Bundle。安装回执出现「立即启用」时选择它。把两个归档保存在长期目录。
4. 若 DSH 提示重启，先重启。打开「Bybit → 设置」核对环境。连接公开行情引擎后，可在「系统与运行状态」选择「检查引擎」。

升级或回退时先保留配置归档，再通过管理器移除配置层。替换并启用目标产品后，重新安装并启用保留的配置 Bundle。核对生效设置后再恢复服务。

[配置 Bundle 步骤](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/desktop-public-market.md#apply-a-configuration-only-bundle) · [安装、替换与回退手册](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/dsh-bundle-upgrade.md#install-or-replace)

## 执行与调度边界

`bybit_trade` 在所有环境都仅作预演，`dryRun: false` 返回 `execution_authority_unavailable`，不会交单。独立配置且获授权的 Testnet 或 Mainnet 原生执行进程，仍须通过账户身份、当前授权、对账和风控检查，才能在核准范围内交单。OAuth 本身不授权执行。Mainnet 默认保护，连接成功或受理请求均不保证成交。观察连接不能代替控制或下单权限。

`aiBackgroundLoopEnabled` 默认关闭。普通 Testnet 周期记录模拟决策，internal-paper 模式使用独立的合成服务。原生 Testnet 策略请求需要 `testnetProposalSocket`、匹配的执行进程、有效操作员授权及已准入的策略证据。Live 模式通过 `mainnetProposalSocket` 和限时授权，每周期从原生执行进程已审阅的策略目录中提出一个目标。原生执行进程核对签名证据和风险限额，再由 Nautilus 派发开仓或有上限的只减仓订单。

主网运行时，请在新的 Python 3.12 环境安装同一份已校验下载中的六个 wheel，保留原环境以便回退。引擎 0.5.5 需要 quant-execution 0.1.1 或更新版本，旧包可能缺少启动所需的代理模块。本次配套的 quant-data 0.2.2 使用 Alembic 迁移 `0035_mainnet_proposal_timing`。

部署主网时，在浏览器以 Bybit 主账户完成授权，再按 UID 选择已有的 AI 子账户。使用「连接独立主网引擎」填写本机启动器的一次性码，生成供签名预检读取的加密文件。执行进程核对签名返回的权限，发现钱包划转等额外权限时拒绝接入。执行签名读取和保护启动期间保持调度关闭。[主网 OAuth 接入步骤](https://github.com/XueHua-s/dsh_bybit_plugin/blob/codex/bybit-ai-quant-sdd/docs/runbooks/mainnet-reconciliation-owner.md#connect-with-bybit-oauth)

在本机完成首笔原生订单，核对交易所订单及成交与账本一致后，再启用无人值守调度。[主网执行手册](https://github.com/XueHua-s/dsh_bybit_plugin/blob/codex/bybit-ai-quant-sdd/docs/runbooks/mainnet-reconciliation-owner.md#verify-the-first-mainnet-order-locally)

普通图表、回测和本机模拟/AI 工具使用公开主网价格。Testnet 的品种/观察列表面板及研究团队使用公开 Testnet 行情。Demo/Live 的该面板使用主网公开行情。签名账户视图来自所选原生进程。安装 Bundle 不会自动启动独立 Python 行情或账户服务。

独立凭证和终端 OAuth 命令的新敏感写入改为加密。旧文件继续可读，只有显式 `protect` 才无需重输地迁移。参见[密钥保管、headless 配置与回滚](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/credential-storage.md)。

窄屏上的账户及订单、成交历史表会完整显示品种、方向和金额。在表格内横滑，或用 Tab 聚焦表格后按方向键，可查看其余列。

六项内置技能提供中英文使用说明。可以提出市场分析、策略假设、历史回测、组合风险、算法仓库审查或环境状态检查，也可以在 DSH 中按注册名称调用相应技能。

直接核对仓库来源时，在已启用 AI 的 Testnet 配置中打开「Bybit → AI 研究团队 → 仓库来源取证」。粘贴已审仓库名、根地址或精确 GitHub blob/raw 文件链接，可另填已审版本和精确路径，再点「核对来源」。此入口直接读取固定来源，不由模型代填工具参数。根地址使用标明日期的已审默认核心文件；了解项目自述可明确填写 `README.md`。文件链接保留其版本与路径，参数冲突会拒绝。

分别检查指定源码、附加实现入口（若提供）、每项许可/通知和版本依据。卡片展示完整预期及本次 SHA256、核对时间、字节数，以及纯文本摘录和截断状态。选中目标不代表文件已经匹配；未取得或摘要不符都会保留。点击已审候选仅填写表单，仍须再次点击核对；编辑查询会清除旧结果。此页面不构成完整工作流审查或法律结论，也不访问交易账户。

## 识别图表行情

新装的 Testnet Profile 在面板顶部显示「交易环境 · 测试网」。普通图表默认读取主网的公开价格和 K 线，价格旁标有「行情来源 · Bybit 主网公开行情」。原生 Testnet 引擎单独读取测试网行情。切换币种、市场或周期会清除上一份价格和来源，直到新快照到达。无法取得报价、使用自定义端点或旧版 Host 未提供来源时，面板显示「来源未知」。

## 复核一项研究决策

打开「Bybit → AI 研究团队」，按任务 ID 查看结果。1.7.2 会显示哪些角色交回了合格报告，哪些尝试过但没有合格回执，哪些尚未启动。在任务中可查看已接受的报告和已记录的拒绝次数。旧任务仍可查阅原报告，缺少记录或记录相互矛盾的角色会显示「角色活动状态未知」。

只有任务已完成且有终态提案时才显示「最终研究建议」。独立审查期间，以及任务失败、超时或未封存后，卡片保留「冻结初稿」供核查。面板同时显示「尚无最终研究建议」。历史已完成报告保留原始有效期，到期显示「已过期」，查阅不会续期。

普通研究先冻结组合经理的提案和七份分析报告，第九位研究员读取这份快照，写出反方理由、价格阈值和观测期限。后续有符合时间要求的观测时，可以从面板打开来源任务。这里展示的是价格毛变动。策略能否进入交易审批，由研究 CLI 另行核对原生成交、费用、资金费和相对现金及固定敞口的净收益。

## 查看 Demo 账户

Demo Profile 的「风控管理」默认读取当前 Demo 账户。「风险账本 → 内部模拟盘」对应独立的合成账本，Demo 证据缺失时不会回落。在「账户与交易」刷新 Demo 账簿可核对最近成交，展开历史可查询订单或成交。不可观测与已确认无记录分别显示。

Demo 观察连接只有只读权限。本机操作员须为同一 Demo 会话单独配置 `demoEntryControlSocket` 才能启用保护控制。「准备紧急停止请求」只生成对话草稿，发送后还需确认本次 DSH 审批。停止冻结新开仓，撤单仅限另行配置的托管范围。接受请求不代表订单已撤，未完成或未知的订单继续显示。此操作不会平仓。

## 备份仪表盘状态

在已安装的 Bundle 目录中运行以下命令，Node.js 版本需为 22.19 或更高。将 `STATE_FILE` 设为 Host 状态文件的绝对路径，将 `BACKUP_FILE` 设为备份文件的目标路径。

```sh
npm run backup -- create "$STATE_FILE" "$BACKUP_FILE"
npm run backup -- restore "${BACKUP_FILE}.manifest.json"
```

省略 `BACKUP_FILE` 会保存到 `$STATE_FILE.bak`。恢复命令会先校验内容，再替换清单中记录的状态文件。面板上一次保存的内容位于 `$STATE_FILE.previous`。如果备份中断，请将清单与旁边的 `.manifest.json.work` 目录一起保留，直到下一次备份成功。原生交易数据库使用单独的迁移和恢复流程。[备份与升级手册](https://github.com/XueHua-s/dsh_bybit_plugin/blob/b562a192ccd658378cb46d0db3318fdd7a4bf360/docs/runbooks/dsh-bundle-upgrade.md)

## Demo 与旧 Profile 文件隔离

Host 默认文件位于 `$DSH_HOME/bybit-quant/`。未设置 DSH_HOME 时为 `~/.dsh/bybit-quant/`。本机模拟历史与各原生所有者的数据库分开。

Demo 新默认使用 `$DSH_HOME/bybit-quant/demo/credentials.json` 和
`demo/state.json`，环境变量为 `BYBIT_DEMO_API_KEY` / `BYBIT_DEMO_API_SECRET`。
缺少 Demo 凭证仍可加载插件。显式 `credentialsFile`、`stateFile`、`apiKeyEnv`
和 `apiSecretEnv` 继续优先，且必须与所选环境一致。

Testnet 保留原根路径及 `BYBIT_API_KEY` / `BYBIT_API_SECRET`。根文件有明确的
其他环境归属时，Testnet 使用 `bybit-quant/testnet/`。凭证 CLI、旧 OAuth CLI
与 Host 使用同一目标。Mainnet 仍用 `bybit-quant/live/`。文件凭证命令支持
`--env=demo`、`--env=testnet`、`--env=live`，省略时为 Testnet。

旧文件始终保留。根凭证自身标记 `env: demo` 时，在新 Demo 凭证文件建立前
可只读使用。凭证标记不能证明旁边历史文件属于 Demo。状态只有自身的 `env`
或 `environment` 明确且一致地匹配 Profile 才自动兼容：加载只读旧源，后续首次
仪表盘写入落到新环境目标，不复制覆盖或修改旧源。已有新目标始终优先，刻意
清空的新凭证文件也不会使旧凭证复活。

未标记的旧状态保留为独立本机模拟历史。如需打开，按上文的配置 Bundle 步骤将
`stateFile` 设为旧文件的绝对路径，例如 `/absolute/path/to/legacy/state.json`，
再调用 `quant_paper`（`action: status`）读取本机模拟账簿及保留成交。这不会导入交易所成交，也不构成 Demo 账户账本。显式路径
沿用正常可写状态文件语义。若需保留原字节，请在修改前备份。矛盾或跨环境标记
会拒绝加载，不会把文件改名为损坏文件后替换。不自动移动旧文件或猜测其归属。
