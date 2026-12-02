# DSH Web 1.5.2 独立安装与交互验收

2026-12-03。本轮实际完成正式归档安装、379 个成员逐文件比对、Chrome 中英文交互、桌面与 390px 检查、官方卸载及隔离环境清理。范围为 Web 交互与本地合成研究证据，不代表真实账户、交易或策略经济准入验收。

## 精确产物与隔离

正式产物为 `bybit-quant-dsh-plugin-1.5.2.tgz`，SHA256：

`957ec521de863d5792e77a8761bfdbeb20bd7cd0432aed13d5fef5bac06f6087`

归档含 379 个常规文件，无符号或硬链接。通过 DSH 官方 `plugin_manager` 的 `install_bundle` 安装到新的临时 Web Profile；工具返回版本 1.5.2、package exit 0、application applied。实际安装路径全部位于隔离目录内，379 个文件逐字节等同正式归档，摘要保存在 `exact-install-final.json`。

环境为 DSH **0.2.3-alpha.3**、Chrome **158.0.8127.91**。复用上一轮已通过的交互脚本并复制到新的受保护临时目录，使用独立 `HOME`、`DSH_HOME` 和 Chrome user-data-dir。只注入官方管理器桥接探针及 Testnet 配置，不修改受管理的 package.json/cordis.patch.yml、Host 结果或插件实现。市场请求为真实公开 Testnet 读取，未配置账户凭证。

## 中英文研究交互

使用精确已安装模块的正常 `createResearchTeam.start` 入口，在两个合成时点分别完成一个研究任务。独立反方通过正常受限提交通道提供证据引用和可观察失效条件；没有直接改写任务文件或伪造 Host 响应。

第一任务为 `a6fc5111-19aa-4dec-844a-cde7fc2b5844`，后续观测任务为 `7a14ee51-a9f4-4ca7-83fa-6278a234dc60`。冻结提案摘要以 `05a36a35ce2f` 开头，完整证据摘要以 `330387679d34` 开头。两份完整摘要在私有机器记录中保留。

Chrome 中英文界面均实际完成：输入任务 ID、提交查询、读取冻结提案/证据摘要与独立反方、核对失效状态，以及点击观测来源按钮跳转到第二任务。两个真实 Host API 查询均为 HTTP 200，原始结果保存在 `research-first-api.json` 和 `research-source-api.json`。

合成参考价 100→99 触发声明的价格失效条件；界面显示同窗口价格变化 -100 bps、现金 0 bps、假设目标敞口变化 -10 bps。界面同时保留实际费用、资金费、成交与净策略收益未知的说明。这是价格论点的合成验证，不能转称真实成交绩效或交易授权。模型返回的合成反方文字为英文；中文界面标签已切换，原始研究文字保留原文。

## 行情、设置与布局

两种语言均通过实际控件选择 **ETHUSDT / Spot / 15m** 并点击刷新；经已安装 Host 返回 180 根 K 线和正的报价。设置折叠区实际展开，DSH 设置菜单用于真实语言切换；额外保存中文设置区的宽窄截图。

| 语言与视口 | 文档宽度 | 面板宽度 / 内容宽度 | 结果 |
|---|---:|---:|---|
| English，1440px | 1440 | 1160 / 1160 | 无横向溢出 |
| English，390px | 390 | 390 / 390 | 无横向溢出 |
| 中文，1440px | 1440 | 1160 / 1160 | 无横向溢出 |
| 中文，390px | 390 | 390 / 390 | 无横向溢出 |

交互期间 `pageErrors=[]`。人工查看了英文宽屏行情、中文窄屏行情、英文宽屏质疑与中文窄屏质疑四张截图，确认图表、摘要、失效说明和来源按钮可见，长文本换行。DOM 测量与截图分别保存，未仅凭静态枚举宣称交互通过。

## 卸载与清理

Chrome 经 `browser.close()` 正常关闭，独立 Chrome 包装器 exit 0。官方管理器的 `remove_bundle` 完成卸载，package exit 0，Bundle 列表及已安装路径均确认不再存在该包。卸载前后的 8 个合成研究状态文件逐字节一致。

首次卸载请求误用了 `remove`，被官方 schema 在执行前拒绝；更正为 `remove_bundle` 后成功。失败回执 `remove-final.json` 和成功回执 `remove-confirmed.json` 均保留，未将失败尝试计作通过。

对已核验隔离进程组发送正常 SIGTERM 后，Host 包装器报告 **host exit 0**。临时 HOME、DSH Profile、Chrome Profile 全部删除，所属 Chrome Profile 无残余进程。Web 认证 URL、CDP endpoint、进程 ID 与管理器指令文件不进入持久证据，并从临时目录移除。未修改用户实际 Profile、旧证据、源码或 Git。

## Python wheel 前置回执核对

独立核对了同一交付目录中六个 wheel 的实际摘要与安装回执；data 0.1.1 / engine 0.2.1 的非 editable site-packages 路径和版本一致。新保护复验记录经 SHA 链绑定仓库脱敏 before 记录及上一轮原始失败记录，确为相同的两个原因。两次 fresh SQLite 回执均保留两因、前态、时间、重开可读和显式 ID 重试幂等；命令、预留和审批记录为零。

0.2.1 策略重放回执对应冻结的八归档 base artifact `6ad863e47a1689a9a403f9cb8d96456ec121131b0e4e25c8966b84f4fe58a036`，与 0.2.0 回执仅 engine 版本不同，退出记录为 0。其费用口径为 taker/maker/spread/slippage/impact **6/2/3/1/1 bps**。本次是回执与摘要核对，没有重新运行 CPU 研究。主线另行执行的双成本 wheel 重放不包含在本 UI 报告的独立执行结论中。

## 命令、退出码与证据

本轮实际使用新隔离目录中的下列脚本，均通过已安装正式包及真实浏览器工作：

| 命令或工具 | 退出与结果 |
|---|---|
| 官方 `plugin_manager install_bundle` | package exit 0；1.5.2 |
| 归档与已安装文件 Python 比对 | 379 / 379 字节相同 |
| `node seed-research-final.ts` | exit 0；正常两时点研究任务 |
| `node prepare-panel.ts` | exit 0；真实侧栏打开，Chrome 版本核验 |
| `node final-ui-accept.ts` | exit 0；EN/ZH、1440/390、来源跳转及行情刷新 |
| `node capture-extra.ts` | exit 0；设置截图与两份 Host API 证据 |
| `node close-chrome.ts` / Chrome 包装器 | 均 exit 0 |
| 官方 `plugin_manager remove_bundle` | package exit 0；移除且保留合成研究文件 |
| Host 正常 SIGTERM / 包装器 | exit 0 |

私有交付证据位置：

```sh
DEPLOYMENT="$HOME/.local/state/bybit-quant/dsh-deployments/2026-12-03-engine-0.2.1.ifhzt2yz"
EVIDENCE="$DEPLOYMENT/evidence/web-ui"
```

其中包括正式归档绑定、官方安装/卸载回执、379 个文件摘要、合成任务来源、完整交互结果、四个宽窄组合截图、设置截图、脱敏 Host 日志与清理记录。文件清单和校验摘要以 `sha256-manifest.json` 为准。私有证据 `gitleaks dir --no-banner --redact` 实际 exit 0、无泄漏，结果另存 `secret-scan.json`。
