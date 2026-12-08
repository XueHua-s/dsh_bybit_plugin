# DSH 面板 1.4.12 交互验收

2026-12-02，新加坡。现用桌面保留 1.4.10 和本机代理。通过 macOS 辅助功能点击该桌面的 Bybit 侧栏和刷新按钮，实际读到了 24 小时涨跌、高低价、成交额及资金费率。对照安装归档的 285 个文件，仍只有此前记录的 `dist/index.js` 代理定制。1.4.12 在官方管理器安装的独立 Web Profile 中完成以下验收。

## 归档与修复

归档名称为 `bybit-quant-dsh-plugin-1.4.12.tgz`，大小 952,863 字节，SHA-256 为 `92df7118e1ac1fe773391efc936f16466eaa7b7a5ead5c3857c98ad7f605414a`。安装目录中的 366 个文件与该归档逐字节相符。交付目录为 `~/.local/state/bybit-quant/dsh-deployments/2026-12-02-1.4.12.XfSq1VH2/`，其 `evidence/` 子目录保存了独立 Profile 的截图和断言结果。原 1.4.11 归档的 SHA-256 仍为 `27125c645c18a2ff1a4c45890bc45535f81000df94bc6eaadd11a42049f49078`。

| 在 1.4.11 复现的现象 | 1.4.12 的实际行为 |
| --- | --- |
| 首次响应之前显示模拟交易、缺少凭证及零余额 | 初次挂载显示加载状态。环境、凭证、模拟账本、回测和研究记录各自等到 Host 返回数据 |
| 从 BTC 切到 ETH 并注入 HTTP 503 后，ETH 输入框下仍有 BTC 价格 | 币种、市场或周期改变后立即清除旧价格、K 线和更新时间。重试取得 ETH 数据，账户入口保持可用 |
| 重连时重复执行 Client 会在浏览器全局作用域触发变量重名 | 同一 Chrome 文档连续加载两次安装包中的经典脚本，收到两次正确注册，异常数为零 |
| 320 像素屏宽下闭合面板占 348 像素 | 320、390 和 1440 像素下均实测根面板和展开后的控件没有横向溢出。390 像素设备上的坐标字号由 3.28 像素提高至 11 像素 |

## 在已安装的界面上操作

测试使用 Chrome、DSH Desktop 自带的 0.2.2-rc.5 Host 与真实的 Plugin Manager 安装目录。行情来自 Bybit 公开 Testnet。策略使用原生引擎与合成的历史行情归档，账户使用独立模拟 Testnet 对账进程，研究团队使用隔离目录中的合成报告。

| 操作 | 观察结果 |
| --- | --- |
| 切换 BTC/ETH、永续/现货、1h/15m，延迟、拒绝并重试行情请求 | 新行情、图表、周期选中项一致。503 时价格和图表同时消失，点击刷新后恢复 |
| 品种分页、搜索、添加两个不同市场的关注项，保存、重载、移除 | BTC 永续和 ETH 现货在页面重载后都存在。移除 ETH 再重启 Host，观察列表只剩 BTC 永续 |
| 查研究任务、错误 ID、缺失 ID 和已完成的报告 | 空列表、无效输入和未找到任务分别可辨认。最近任务和按 ID 查询均展示了同一份八角色报告及研究建议 |
| 选策略、版本、归档并点击运行回测 | 引擎返回 27 个策略版本。对 `sma_cross @ 0.1.0` 使用 `mock-hourly-replay` 后，页面展示报告和验证窗口 |
| 刷新账簿、查询历史订单及历史成交、更改日期范围 | 账簿展示合成账户的 100 USDT 可用保证金及已实现盈亏。两种历史视图均展示了原生观察数据，超长日期范围触发校验 |
| 在设置里检查权限、跳转策略和风控，准备紧急停止草稿 | 能读到原生风险限额及已对账敞口。草稿进入 DSH 编辑区，此操作的插件写请求为零 |
| 从设置发起和取消 Bybit OAuth | 按钮给出 `testnet.bybit.com` 的官方授权链接，取消后恢复连接入口。此次界面验收在账户登录前结束 |
| 检查引擎与模拟盘、切换中英文、改变窗口宽度 | 公共 Testnet 引擎显示就绪，合成模拟盘会话与 Testnet 观察进程各自可见。两种语言均通过窄屏检查 |

**Host 重启。** 在浏览器保持打开时重启 0.2.2-rc.5，原页面可变为空白。另一个完全没有 Bybit 插件的官方 Profile 也复现了同一条 `session-maybe` 异常。普通刷新即可重新进入面板，并重新读到已保存的观察列表。

## 验证命令

| 命令或探针 | 退出码 | 结果 |
| --- | --- | --- |
| `pnpm --dir apps/dsh-plugin run build`，随后运行 `node test/client.ts`、`node test/render.ts`、`node test/client-snapshot.ts` 和 `pnpm typecheck:tests` | 0 | 同一 JavaScript 环境内重复加载、React 19 渲染、换币竞态、旧请求取消、请求失败与恢复全部通过 |
| `dsh plugin --profile web add <archive>`，独立 Profile 依次安装保留的 1.4.11 和最终 1.4.12 | 0 | 管理器记录版本正确，最终安装内容逐文件核对通过 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`，分别指定官方 Desktop CLI 和 0.2.3-alpha.3 CLI | 0、0 | 安装、合成升级、降级、卸载和用户状态保留通过。alpha CLI 使用官方 Node 24.23.0 |
| Chrome 界面探针 `chart.cjs`、`sections.cjs`、`instruments.cjs`、`expanded.cjs`、`final-session.cjs`，以及重启前后检查 | 0 | 通过的断言收录于交付目录内的 `evidence/ui-acceptance.json` |
| `gitleaks dir --redact --no-banner --ignore-gitleaks-allow <installed-package>` | 0 | 对完整安装包的密钥扫描通过 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false UV_OFFLINE=1 pnpm run check` | 0 | 工作区构建、静态检查、Bundle 校验、SDK 检查、单测、进程测试和两项依赖审计通过。Python 报告 1,075 项通过、57 项跳过、941 条警告，耗时 640.52 秒 |

本次没有发送真实订单。实盘成交及成交后对账仍受独立主网权限检查约束。[主网签名验证记录](BUILD_REPORT_MAINNET_OWNER_LIVE_GATE_2026-12-02.md)

## 最终归档复核

在独立 SDK Profile 中，官方 `plugin_manager` 依次安装 1.4.11、升级到 1.4.12、回滚到 1.4.11 并卸载，退出 0。每次安装逐文件核对 366 个归档成员，每一步均核对 11 个合成用户文件的内容和私有权限，覆盖账户授权、策略、研究、观察列表及完成 Alembic 迁移的原生账本。保留的 `evidence/exact-lifecycle.json` 记录各阶段。

15:10 UTC，安装后的 1.4.12 Host 使用三个签名 GET 从主网成功读取统一账户余额、USDT 永续持仓及挂单。原生准入检查仍报告 `permissions_unknown_or_excessive`。复核另发现面板连续保存会覆盖默认手动备份，已另行在 1.4.13 修复并跨版本验证。[修复与归档验收](BUILD_REPORT_DSH_BACKUP_1_4_13_2026-12-02.md)
