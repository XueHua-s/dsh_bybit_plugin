# DSH Bundle 1.4.13 备份及界面验收

2026-12-02，新加坡。独立 DSH Profile 使用官方 Plugin Manager 安装 `bybit-quant-dsh-plugin-1.4.13.tgz`。归档大小为 955,916 字节，SHA-256 为 `1f2a517acf70f08e36b5fb4eec4245dd1835b853f5a0b2ae8acde760bd5c94cd`。本机交付目录为 `~/.local/state/bybit-quant/dsh-deployments/2026-12-02-1.4.13.oon21zy9/`。目录中的 `evidence/` 保存行为断言、归档校验、主网只读结果及中英文截图。现用桌面保留用户选择的 1.4.10 及其本机代理配置。

## 从故障到恢复

在已安装的 1.4.12 上，省略目的路径的备份命令退出 0。接下来两次正常的 Host 状态保存覆盖了 `state.json.bak`，恢复命令退出 1。显式指定目的路径时，把旧清单设为只读后再次创建备份也退出 1，之前的原始备份已被替换，其清单无法恢复。测试使用合成账本。

1.4.13 将面板滚动副本写到 `.previous`。替换手动备份时，v1 清单先指向已校验的上一份完整副本，新文件落盘后再发布新清单。所有者进程在同一备份位置写入时由 SQLite 文件锁串行执行。[设计记录](../features/DESIGN_BUNDLE_LIFECYCLE_EVIDENCE.md#dashboard-backup-recovery)

| 已运行的命令或检查 | 退出码 | 实际结果 |
| --- | ---: | --- |
| `pnpm --dir apps/dsh-plugin run build`，`node apps/dsh-plugin/test/backup.ts` | 0 | 面板两次保存后可恢复策略、模拟交易与审计标记。中断替换后可恢复，两个独立并发写入进程均完成，随后可从只读备份目录恢复。损坏的备份被拒绝 |
| 两版已安装的 `dist/cli/backup.js create` 和 `restore` | 0 | 1.4.12 创建的备份经两次 1.4.13 面板状态保存后仍可恢复。1.4.13 替换原始载荷后被 `SIGKILL`，1.4.12 的恢复命令仍能还原前一快照。重试成功后，1.4.12 也能还原新快照。篡改载荷后 1.4.13 退出 1，原状态逐字节保留 |
| `plugin_manager install_bundle` 和 `remove_bundle`，Desktop 0.2.2-rc.5 的独立 SDK Profile | 0 | 用保留的归档实际执行 1.4.12 → 1.4.13 → 1.4.12 → 卸载。三次安装各有 366 个文件与相应归档逐字节一致。四个阶段的 11 个合成用户文件均保留原始内容与私有权限，包括 Alembic 账本 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`，分别使用桌面和上游 CLI | 0、0 | DSH 0.2.2-rc.5 与 0.2.3-alpha.3 均完成管理器安装、合成升级、失败恢复、降级和卸载。上游 CLI 使用 SHA-256 经核对的官方 Node 24.23.0。[DSH 上游版本](https://github.com/deepseek-ai/deepseek-harness/releases/tag/dsh-v0.2.3-alpha.3) |
| `gitleaks dir --redact --no-banner --ignore-gitleaks-allow <extracted-archive>` | 0 | 逐一核对并提取 366 个实际安装文件后，扫描约 4.70 MB，未发现密钥 |

## 工作区验证

| 命令 | 退出码 | 实际结果 |
| --- | ---: | --- |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false UV_OFFLINE=1 pnpm run check` | 0 | 构建、格式、静态类型、Bundle 与 SDK 检查、工作区测试、进程验收及两项依赖审计通过。Python 在 667.80 秒内报告 1,075 项通过、57 项按环境跳过、941 条警告 |
| `pnpm run sbom` 及独立环境中的 `uv sync --project python --locked --all-groups --all-extras` 和 `cyclonedx-py environment --output-reproducible` | 0 | npm 清单有 234 个组件，包含 1.4.13。Python 清单有 252 个组件，移除六个可编辑工作区包的本机文件 URL 后，与仓库的脱敏清单和依赖关系完全一致。两项依赖审计均未报告已知漏洞，Python 审计跳过可编辑的本地包 |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive <归档>` | 0、0 | 对保留的 1.4.12 和 1.4.13 分别检查，两份归档均通过 |
| 官方 `dsh plugin --profile web remove` 和 `dsh plugin --profile sdk remove` | 0、0 | 清理了独立验收 Profile，回环测试端口已关闭。本机桌面仍为 1.4.10，原归档的 285 个文件中只有此前记录的 Host 代理定制有差异 |

## 安装后的交互界面

在 Chrome 的中英文会话中，从 DSH 侧栏打开 Bybit，将 BTC 永续切换至 ETH 现货、15 分钟，点击刷新。界面价格与 Host 返回的 Bybit 公开 Testnet 最新价按界面精度一致，K 线绘制成功。实际展开并收起设置及策略中心。1440 像素窗口的内容区为 1160 像素，390 像素窗口的内容区为 390 像素，两者均无横向溢出，浏览器页面异常数为零。

两个归档中的 `dist/client.js` 字节一致。1.4.12 更广的交互验收还覆盖观察列表持久化、原生回测、模拟账本、研究、授权发起和错误重试。旧版 DSH 0.2.2-rc.5 在重启 Host 后有时需要刷新已打开的 Web 页面。[完整面板验收](BUILD_REPORT_DSH_DASHBOARD_1_4_12_2026-12-02.md)

## 主网账户及发布状态

15:26 UTC，1.4.13 已安装 Host 的三个注册工具均成功发出主网签名 GET，读到了统一账户余额、USDT 永续持仓及挂单，两个列表均完成分页验证。受保护凭证文件的内容及私有权限通过前后校验。15:10 UTC 的独立签名权限检查读到 `Wallet.AccountTransfer` 和 `Wallet.SubMemberTransferList`，原生 `preflight` 退出 1，原因为 `permissions_unknown_or_excessive`，下单许可为 false。没有发单。主网成交、只减仓平仓及成交后的恢复对账仍待合适的主网子账户授权。远端草稿位于 `127aabc`，本地改动尚未提交推送。[Bybit 权限字段](https://bybit-exchange.github.io/docs/v5/user/apikey-info) · [主网操作手册](../../docs/runbooks/mainnet-reconciliation-owner.md) · [草稿 PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

15:44 UTC 再次执行主网签名 `GET /v5/user/query-api` 和正常启动器的 `preflight`。交易所确认是子账户，带有合约下单和上述两项划转权限。预检仍以退出码 1 拒绝下单，凭证内容校验一致。原始需求第 14 节要求主网交易凭证禁用资金划转，Bybit 的子账户建钥 API 需要主账户身份。后续验收依赖账户所有者在 Bybit 签发符合该范围的子账户凭证。[Bybit 子账户建钥要求](https://bybit-exchange.github.io/docs/v5/user/create-subuid-apikey)
