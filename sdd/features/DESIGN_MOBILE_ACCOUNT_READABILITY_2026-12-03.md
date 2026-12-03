# 窄屏账户与交易历史可读性：1.7.1

状态：已授权实现，独立视觉验收与最终发布门待运行。基线为 `2ccf8bf91`，工作区仅 `$REPO`。

## 需求与 drift

协调者提供的 D6 真实英文 390px 账户截图出现 `0.0 / 02`、`4950 / 0.25`、`B / uy` 等字中折行。账户/订单/成交表虽已有横向滚动容器，根节点 `overflow-wrap:anywhere` 却使表的最小内容宽度接近单字符，浏览器会先把金融 token 压碎，无法靠现有滚动容器解决。此行为不满足可阅读账户金额、方向与品种的要求。

用户本次限定：390px 中英文的普通 BTCUSDT、Buy/Sell、价格、数量、费额与币种完整可读；仅表格区域可横向滚动且能抵达最后一列，触摸和键盘可用，页面/非表内容不横溢；1440px 普通表不退化。分页、表格标签、数据、订单、轮询和草稿行为保留。无需新提示、依赖、权限或交易操作。

本修正依据此次明确需求直接进入顺序 Build；不虚构早期 Brainstorm/Define。新工树存在、基线与清洁状态已只读核对。UI 实现与独立视觉审查分人，协调者负责最终打包/全门。

## 最小设计与边界

1. 只在 `.bq-account-scroll` 内恢复表的内容最小宽度，数据单元格的金融 token 使用 `white-space:nowrap` 与正常断词；表头可在单词间换行。继承根节点的普通文案换行策略保持。
2. 订单/成交 ID 是不透明标识，单独用有界 `code` 元素完整呈现，允许其在字符间换行。这样完整金融 token 不被压碎，UUID 类长标识也不会把 1440px 普通历史表撑成无谓的大宽度。不截断、不省略、不改变实际值。
3. 现有滚动容器维持原生 `overflow-x:auto`，限制自身到父可用宽度；可通过触摸/触控板横滑。容器增加 `tabIndex=0`、`role=region` 和原表格的可访问标题，并给键盘焦点可见轮廓，使用浏览器原生键盘滚动，不引入事件拦截或自定义滚动协议。
4. 账户持仓、挂单、已对账成交和 venue-history 订单/成交共用同一 CSS 边界。保留现有 table/thead/th scope/aria-label，不动请求、查询时窗、分页、到期或订单处理。

### 结构理由

布局知识集中在现有样式模块，不新增传递式组件或配置开关；两个已有表构造位置只声明其滚动区的语义，长 ID 的表现局限于 ID 单元格。软件设计哲学自检 8/8（10/10）：职责、接口、边界、布局知识归属、意图文档、审查和设计投入均明确；最终分数不替代独立审查。没有跨 Host/SDK/Python 的实现知识泄漏。

## File Manifest

| ID | 文件 | 变更 |
|---|---|---|
| M1 | `apps/dsh-plugin/src/client-styles.ts` | 账户/历史表内容宽度、局部滚动和焦点样式 |
| M2 | `apps/dsh-plugin/src/client-exchange-book.ts` | 可聚焦命名滚动区、完整且有界 ID |
| M3 | `apps/dsh-plugin/src/client-venue-history.ts` | 相同滚动语义与订单/成交 ID 呈现 |
| M4 | `apps/dsh-plugin/test/client-exchange-book.ts` | 实际 React 元素的命名滚动区、完整金额/方向/品种/ID回归 |
| M5 | `apps/dsh-plugin/test/client-venue-history.ts` | 真实查询响应的订单/成交/费额与分页、可访问结构回归 |
| M6 | `apps/dsh-plugin/package.json` | 插件 patch 版本 1.7.1，无依赖变化 |
| M7 | `apps/dsh-plugin/README.md`、`README.zh-CN.md` | 随包双语简明更新 |
| M8 | 本设计、`sdd/reports/BUILD_REPORT_MOBILE_ACCOUNT_READABILITY_2026-12-03.md`、`sdd/reports/evidence/mobile-account-readability-build-1.7.1-2026-12-03.json` | drift、执行和真实门结果 |

## 验证与停止条件

- 轻量实现回归：从正常 app cwd 执行两份现有 client 测试；断言完整原始值、滚动区命名/焦点结构和既有分页/取消行为，不能只匹配 CSS 字符串。运行前记录为未运行。
- 补充：应用 typecheck / test typecheck / lint 与格式检查；在协调者允许负载和依赖就绪后执行，保留命令/退出码。
- 视觉/交互门：另一审查者对最终实际包在中英文 390px 与 1440px 检查金融 token、仅表局部滚动及最右列、触摸/键盘、页面边界、分页和草稿。源码单元测试不冒充浏览器布局证明。
- 最终 build、bundle 和完整仓库 gate、同 head CI/交付 SHA 由协调者执行。任一必需门未运行、失败或独立视觉发现未消除时保留待验，不声称发布完成。

不修改 C4、D6、真实 Profile、用户状态、凭证或数据库，不提交/推送。LLM Prompts=false；无迁移，无新增依赖。
