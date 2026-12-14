# DSH 品种管理与观察列表

原始需求 §18 Instruments 要求动态发现、搜索、分类、多选、交易规则和观察列表。当前 DSH 面板只有单品种图表输入及 AI 候选提示。`quant_watchlist` 保存的是 AI 候选范围，和 AT-032、AT-033 所约定的页面展示选择具有不同职责。

## 设计决策

- 在现有 Bybit 面板中添加品种区，支持现货与 USDT 线性永续。复用严格的 Bybit V5 公共读取并采用 Profile 对应的行情来源。现货读取一份列表，线性跟随交易所游标；先完成整份品种发现，再按名称与币种搜索并返回每页 24 条。展示状态、价格步进、数量步进、最小下单量及名义额。已停售及未开盘品种保持原始状态，可选择的集合来自 `Trading` 品种。
- 观察列表以 `(category, symbol)` 保存，最多 24 项，可跨分页和分类多选并显式提交。使用当前 Profile 状态路径旁的独立环境偏好文件，原子替换。保存同一内容可安全重试。响应携带版本摘要，旧页面提交收到冲突提示。确认新增项时使用对应公共品种目录；已有项目在品种下架后仍可移除。
- 通过 DSH 认证 Fetch 路由读取目录、读取和保存偏好。POST 使用固定 JSON 契约、限制正文和读取时间、拒绝重复品种与未知字段。无交易权限与签名调用。浏览器切换品种或搜索时取消已失效请求，目录失败仍可读取已有偏好。保存结果不明时保留当前编辑并检查最新状态，控制由页面操作员触发。
- 原 AI 候选允许列表、风险、策略、纸面账簿及图表状态保持各自边界。独立观察列表修复图表筛选和候选约束复用所引入的需求差异。偏好不进入模型输入。

| 层 | 文件 |
| --- | --- |
| 公共目录与偏好 | `lib/instrument-catalog.ts`、`lib/panel-watchlist.ts`、`instrument-panel-contract.ts` |
| DSH 桥接 | `host-instrument-panel.ts`、`index.ts` |
| 页面 | `client-instruments.ts`、`client-instrument-strings.ts`、`client.ts`、`client-assets.ts` |
| 验收 | 目录、偏好、桥接、Client 及安装验证，双语 README 和 Build Report |

Verify Gate 沿用 `pnpm run verify`。验证线性多页、现货单次、跨页搜索、精确规则、过期选择、身份边界、目录错误、跨分类持久化、AI 允许列表与交易账簿隔离。用公开 Testnet 和模拟数据验证。此阶段无新 Python 或数据库迁移，无新增模型提示。

临时 Web Profile 验证后采用两个缓冲 GET 路由和单独的流式 POST 保存路由。面板可在图表快照不可用时独立打开，保存请求携带之前读取的环境和版本。Host 在环境或版本发生变化时拒绝写入。真实 Testnet 验证发现线性目录混有带到期日后缀的合约。共用品种解析器仅为已标记 `LinearFutures` 的条目接受带连字符的代码，再由面板仅展示符合要求的永续品种。

[Bybit V5 品种规范](https://bybit-exchange.github.io/docs/v5/market/instrument) · [官方 DSH Fetch 与浏览器边界](https://raw.githubusercontent.com/deepseek-ai/deepseek-harness/dsh-v0.2.2-rc.5/packages/client/connection/README.md)
