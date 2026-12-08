# BUILD REPORT：窄屏账户与交易历史可读性 1.7.1

## Metadata

| 项 | 记录 |
|---|---|
| 日期 / 实现者 | 2026-12-03 / selection_study |
| 基线 / 工作区 | `2ccf8bf91` / `$REPO` |
| 需求来源 | 协调者本轮明确要求；D6 `evidence/demo-web/MOBILE_TABLE_READABILITY_REVIEW.md` 与 8 项机器谓词 |
| Brainstorm / Define | 本次为已明确边界的修复，未新造前期材料；需求原样记录于设计 |
| Design | `sdd/features/DESIGN_MOBILE_ACCOUNT_READABILITY_2026-12-03.md` |
| Status | In Progress：源码已冻结、六项定点检查通过；初次缺构建产物的失败保留，独立浏览器及最终全门待验 |
| 正式归档 | `118d10adbb2ba8979328a9401a8ee68aac1e599198bc825dba34f589f03d2583`，插件 1.7.1 / engine 0.4.1 |
| 机器证据 | `sdd/reports/evidence/mobile-account-readability-build-1.7.1-2026-12-03.json`；完整定点日志位于该归档 `evidence/ui-implementation-checks/` |

## Mode Selection

顺序 default。三个已有 Client 布局位置、两个现有回归与版本/双语文档，小范围跨文件约束；无安全/数据/交易合同变更，无 runtime LLM prompt。协调者已明确授权此实现者负责 UI，并另派独立视觉审查；不再拆实现或追加审批。先落 drift/最小设计再改代码，未修改 C4/D6。

## Summary

账户持仓、挂单、最近成交和交易所历史只在表格内保留完整金融 token。长订单/成交 ID 完整显示、允许有界换行；滚动区复用表标题的可访问名称，可通过 Tab 聚焦，并保留原生触摸/方向键滚动。未新增提示、库、交互拦截或配置，13px 正文基线保持。普通非表文案仍正常换行。

当前完成实现及两项实际 React 回归；格式门通过，定点 lint exit 0（保留一个原有 `amount` scoping warning）。两类型门首次 exit 2，原因是新工树尚无 workspace SDK/contracts 与应用 dist；协调者正常构建后，按原参数复跑均 exit 0，未改类型规避。正式视觉及最终发布仍待复核。

协调者构建并封存正式 1.7.1 归档后，本实现者只读核对其 SHA、插件版本、三份变更 Client 源图的 sourcesContent 与当前冻结源逐字一致，两个包内 README 也逐字相同。机器证据同时记录归档运行时、源图、文档及源文件 SHA；未重建或改动 dist。

## Task Execution / Files Changed

| Manifest | 文件 | 实现与当前验证 |
|---|---|---|
| M1 | `apps/dsh-plugin/src/client-styles.ts` | 仅账户滚动区：正常断词、数据单元格 nowrap、局部宽度/原生滚动、可见焦点、长 ID 有界换行；浏览器几何待验 |
| M2 | `apps/dsh-plugin/src/client-exchange-book.ts` | 原容器加命名 region/tabIndex；ID class；React 真实元素/内容回归 exit 0 |
| M3 | `apps/dsh-plugin/src/client-venue-history.ts` | 相同滚动语义、订单/成交 ID 的 code；实际订单/成交响应回归 exit 0 |
| M4 | `apps/dsh-plugin/test/client-exchange-book.ts` | 验证完整品种/方向/数量/价格和 ID、原 table 标签、三个命名可聚焦滚动区；原只读/expiry/失败边界保留 |
| M5 | `apps/dsh-plugin/test/client-venue-history.ts` | 增真实 fills 响应，完整负费额/币种、数量/价格/ID；原查询窗口、下一页、取消/关闭仍检查 |
| M6 | `apps/dsh-plugin/package.json` | 仅插件 patch 1.7.0 → 1.7.1，无依赖变更 |
| M7 | `apps/dsh-plugin/README.md`、`README.zh-CN.md` | 随包简明更新及原生横滑/键盘使用方式 |
| M8 | 本报告与设计 | 如实保留 drift、命令/exit、源码冻结及待验范围 |

全部手写源/测试均低于 500 行。`client-assets.ts` 已检查，金融文本/翻译/格式未修改。并行出现的 SBOM 与独立 baseline evidence 由协调者/审查者拥有，不在本实现范围。

## Drift Detected

| 发现 | 决策 / 处理 |
|---|---|
| 既有 overflow-x:auto 容器未阻止 root anywhere 将金融 token 挤成逐字换行 | 在设计先记录；只修表格局部最小内容宽度，不删除全页面正常文案换行保护 |
| 只让全部单元格 nowrap 会使长 UUID 无谓占宽 | 不透明 ID 用独立有界完整换行，不截断、不取整，金融 token 保持完整 |
| 新工树未先构建 SDK/contracts/app，类型检查出现 TS2307 与级联错误 | 保留真实首次 exit 2，待协调者构建稳定后按原命令重跑，不改产品或类型掩盖 |

## Verification Results

命令均在新工树执行。app cwd 为 `$REPO/apps/dsh-plugin`；repo cwd 为其仓库根。

| 命令 / cwd | Exit | 真实结果 |
|---|---:|---|
| `node test/client-exchange-book.ts` / app | 0 | 只读账户、完整原始金融 token/ID、命名键盘区域、成交及过期边界通过；MockTimers 原实验性提示保留 |
| `node test/client-venue-history.ts` / app | 0 | 真实订单/成交响应的完整 fee+currency、查询/分页固定时窗、切换/关闭取消及命名键盘区域通过 |
| `pnpm exec oxfmt …五个源/测试文件` / repo | 0 | 正常格式化；pnpm 同时核对既有 lock，无新增依赖 |
| `pnpm exec oxfmt --check …同五文件` / repo | 0 | All matched files use the correct format |
| `pnpm exec oxlint …同五文件` / repo，首次 | 0 | 原 amount scoping warning，加一项新增测试 no-shadow warning |
| 同 lint 命令，修正新测试局部变量后 | 0 | 仅剩基线已有 amount scoping warning；未扩大改动去重构无关函数 |
| `pnpm --dir apps/dsh-plugin run typecheck` / repo，首次 | 2 | workspace 包和 `dist` 尚不存在，TS2307 及其级联；待构建后原参数重跑 |
| `pnpm --dir apps/dsh-plugin run typecheck:tests` / repo，首次 | 2 | 同上；待构建后原参数重跑 |
| `pnpm --dir apps/dsh-plugin run typecheck` / repo，正常构建稳定后 | 0 | 原参数通过 |
| `pnpm --dir apps/dsh-plugin run typecheck:tests` / repo，正常构建稳定后 | 0 | 原参数通过 |
| 两份定点 React、同五文件 format check 与 lint，构建后重跑 | 各 0 | 六项最终日志及 SHA 均封存于正式交付 `evidence/ui-implementation-checks/`；lint 仍仅原有 warning |
| 只读比对正式 tgz SHA、版本、三份 source map 内容与包内双语 README | 0 | 全部与本次冻结源一致，归档 SHA 为上列 118d10ad…；没有构建/修改归档 |

定点回归检查实际 React 输出元素及原始值，不匹配 CSS 字符串；它们不能证明浏览器的换行、触摸或滚动几何。正式 Verify Gate 为独立审查者对同一新归档执行 MOB-00…07，并与最终构建/完整门、PR head 和 artifact SHA 对齐。实施者交付源码时，这项独立检查尚未运行。下文记录独立复验的实际结果。

## Acceptance Test Verification

| 谓词 | 实施者交付时的状态 |
|---|---|
| MOB-00 同归档 SHA / 文件 / Skills / 实际 wheel | 待最终 1.7.1 归档 |
| MOB-01/02 中英 390 金融 token 完整、长 ID 可读、13px | React 内容/语义通过；真实浏览器逐行与裁切待验 |
| MOB-03/04 仅表格横滑、页面不横溢、末列可达、触摸/键盘 | 已实现局部原生滚动和焦点；实际手势/键盘/几何待验 |
| MOB-05 1440 桌面不退化 | 待真实浏览器 |
| MOB-06 分页及固定查询窗口、末列触达 | 查询/分页/取消回归通过；滚动后末列待验 |
| MOB-07 Demo/paper、失败、未发送草稿、零停止事件 | 相关逻辑未改；最终同包独立业务回归待验 |

## Advisor Ledger / Issues / Deviations

D6 独立基线 P2 原证据保留，没有覆盖历史截图或旧回执。本次逐项采用其 MOB-00…07 范围；独立修复后审查尚未进行。第一次新 test 的 no-shadow warning 已局部改名；一次 patch 因 formatter 已改变目标行而未应用，读回后精确修改，没有源内容损失。没有产品范围或授权偏差。

## Blockers / Final Status

实施者交付时的状态为 IN PROGRESS。源码与六项定点检查完成，正式归档和当前源的绑定已核对；剩余同一正式归档的真实中英 390/1440 独立视觉/交互门及最终全门。没有执行真实账户、交易、数据库迁移或 Profile 操作，也未提交/推送。此报告不把待运行检查预先记为 pass。

## 归档独立验收

MOB-00 至 MOB-07 全部通过。同一原生 Demo 夹具在旧包的英文窄屏重现 14 处断字。新归档在中英文两档宽度的 24 个表格状态中覆盖 124 个金融值，最大视觉行数为 1，最小正文字号为 13 像素。12 个窄屏区域均用键盘和触控滑至完整末列。原有分页、账户与风险查询、故障恢复及未发送草稿保持可用。完整工作区与隔离 PostgreSQL 的检查均退出 0。[视觉与交互回执](evidence/mobile-ui-1.7.1-2026-12-03.json) · [完整工程回执](evidence/workspace-checks-1.7.1-2026-12-03.json)
