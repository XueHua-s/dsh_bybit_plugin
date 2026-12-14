# 1.7.3C 条件式后台提示

日期 2026-12-03。实施与独立审查分开。保留 A、B 归档及反例。B SHA-256 为 `c4e8eb2518c55868fb7bcea735b7d0fe06ea990023b922a2259c960d46f60208`。

## Drift / Define

B 的真实 Chrome 复核显示，backgroundLoopMode 缺失时主状态正确显示模式未知，通用帮助却无条件称启用后仅记录模拟决策。当前 Host 正常提供这些字段，但通用 Client 接受可选字段，不能把缺失信息推定成模拟。

只修改 `client-assets.ts` 的两条通用 hint 和现有 `test/render.ts` 的定点双语回归。用条件句说明模拟模式、仅观察连接和独立原生授权。原生专属提示、主网授权文案、模式分类、程序行为、文档、locale、YAML、版本和技能均不改。

## Design / 验收

测试走正常 Client 主 slot 和实际双语字典。先用精确 B Client 复现缺模式反例，再验证模拟、原生、仅观察、未知、矛盾和主网输入。两条提示不含分号，不暗示执行或成交。

在独立同源临时工作树执行正式无缓存构建，不碰主工作树 dist。C 以精确 B 为底，只替换该正常构建的 Client JS/source map。正规 payload 比对只允许这两项变化，保留未变声明与全部其他输入。正式 pnpm pack 后核对 Client 编译字节。当前结果待执行，不预记为通过。

## Build / 实际结果

| 实际命令 / 条件 | Exit | 结果 |
|---|---:|---|
| `pnpm install --frozen-lockfile`，独立同源工作树 | 0 | 沿用相同锁文件与源输入 |
| `node apps/dsh-plugin/test/render.ts`，精确 B Client / 新回归 | 1 | 缺模式却被通用提示推定为模拟，反例明确复现 |
| `pnpm exec nx run @bybit-quant/dsh-plugin:build --skip-nx-cache` | 0 | 正常构建，无缓存，不改写生成 JS |
| `node apps/dsh-plugin/test/render.ts`，C 正常 Client | 0 | 真实主 slot/字典，中英模拟、原生、观察、未知、矛盾与主网覆盖 |
| 插件 `typecheck`、`typecheck:tests` | 各 0 | 严格类型通过 |
| 两文件定点 oxlint、oxfmt、`git diff --check` | 各 0 | 无额外运行代码变动 |
| `pnpm pack --pack-destination <C交付目录>`，B 安全展开包 cwd | 0 | 只覆盖编译 Client/图谱，保留 B 其他文件 |
| `node apps/dsh-plugin/scripts/check-bundle.ts --archive <C归档>` | 0 | 原脚本校验通过 |
| `gitleaks dir <C展开包> --redact --no-banner --report-format json` | 0 | 无凭据发现 |

新通用提示：

> 后台循环默认关闭。模拟模式记录模拟决策。仅观察连接可通过「检查引擎」查看开仓控制和对账状态。原生策略请求仍需独立授权。

> The background loop is off by default. Simulation mode records simulated decisions. An observation-only connection lets Check engine show entry control and reconciliation status. Native strategy requests still require separate authorization.

实际 B Client 摘要为 `6dfd042888d9d5515bde0303dffd3bf59971d5c65519d4c2657d0ad1ddc64c9e`。正常构建与 B 的全部 JS/JS map 比较，只改变 `dist/client.js` 和 `dist/client.js.map`，无增删。source map 中只有 `client-assets.ts` 的 sourceContent 变化，机械还原确认恰为上述两字符串替换。C 两项编译文件均与正常构建逐字相同，未手写或替换编译 JS 字符串。全部其他 B 文档、locale、YAML、版本、声明、程序和技能逐字保留。

## 交付 / 待独审

C 仍为 Bundle 1.7.3 / Python 0.4.1。`bybit-quant-dsh-plugin-1.7.3.tgz` SHA-256 为 `4703e28134fb91b8b14f2c4ab4f5b6841582533858b3f7fd1967176088134fb6`，1,048,075 bytes。420 个正规成员只有两项批准差异，418 项完全相同。

Client JS 摘要为 `f2592f2cf7ce1e168e05132a8ac10d60d421bfd87d1e4b35cf8f01c67144f75f`，map 为 `771f40308b2433bf0b684e8ba4813ea1e84db11ea60defb237b8205ce3f67cc1`。隔离源码/构建位置、真实日志和逐项摘要在 C 私有 evidence 留存。只向主工作树同步批准的 TS/test 与本记录，没有写主工作树 dist。

有限收据：[readiness-hint-1.7.3c-2026-12-03.json](evidence/readiness-hint-1.7.3c-2026-12-03.json)。协调者将独立重建交叉核对与实装 UI 复验，这些待项未记通过。A/B 及负例均保留，无提交、推送、真实账户或交易操作。
