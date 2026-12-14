# DSH 1.8.4 量化面板滚动验收

2026-12-13，新加坡时间。基线 `dee5b4f`。本次验收范围是 [量化面板滚动](../features/DESIGN_DSH_PANEL_SCROLL_2026-12-13.md)。
仅调整客户端、回归测试、版本、双语安装说明和 SBOM。引擎仍是 0.5.4，不涉及数据库迁移。

## Build 与回归

| 命令 | 退出码 | 观察 |
| --- | --- | --- |
| `cd apps/dsh-plugin && node test/render.ts` | 1 → 0 | 新增断言在旧客户端提示缺少主槽滚动区。修复并重建后中英文渲染通过 |
| `pnpm run build`，在插件目录运行 `node test/client.ts` | 0 | 主槽和侧栏注册成功 |
| `pnpm run verify && pnpm run typecheck:tests && git diff --check` | 0 | 工作区构建、格式、类型、模拟测试、SDK、工具和归档检查通过 |
| `pnpm exec nx show projects --json`、`pnpm exec nx graph --file="$W/graph.json" --view=projects`、`pnpm exec nx run-many -t build,typecheck --graph="$W/tasks.json"` | 0 | 9 个项目、9 条内部依赖、16 项任务、11 条任务依赖 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 | TS 清单更新插件版本，Python 清单重建后相同 |
| `pnpm run security:deps`、`pnpm run security:secrets`、`git diff \| gitleaks stdin --redact=100 --no-banner --ignore-gitleaks-allow` | 0 | 未报告泄密或扫描范围内的已知漏洞 |
| `UV_OFFLINE=1 node scripts/ci-artifacts.ts --output "$CANDIDATE/artifacts"`、`shasum -a 256 --check SHA256SUMS`、`zip -q -X`、`unzip -qt` | 0 | 本地候选包含 10 个载荷、清单和校验文件。清单记录构建时工作树有未提交更改 |
| `pnpm --dir apps/dsh-plugin run bundle:check --archive "$DSH_BUNDLE_ARCHIVE"`、`pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.3.0-rc.1 临时 Profile 完成安装、升级、回退和卸载。保留合成 OAuth 和状态，交易所请求 0 次 |

## 界面验收

在临时回环服务中用 React 装入实际构建的客户端、DSH 主槽布局和主题样式，行情与设置来自模拟数据。
用 `tar xOf "$DSH_BUNDLE_ARCHIVE" package/dist/client.js | cmp - "$W/current.js"` 对照浏览器验证的文件，退出 0。

- 1184 × 600 下，旧版末行底部位于 1774 px，主槽为 visible。新版 Page Down 将面板从 0 移到 580 px，End 后末行底部在 525 px。展开设置后滚动范围从 1247 增至 1646 px，滚轮向上移动一屏，外层位置始终为 0。
- 1280 × 720 中文浅色窗口拖动滑块移动 922 px，刷新后仍保持位置。390 × 620 英文深色窗口末行可见，主区域无水平溢出。首次用截图裁切检查滑块时视口尺寸发生变化，拖动选中了文字。改用完整窗口复测，滑块清晰可见，拖动令位置从 0 到 1122 px，Home 返回 0。1350 × 2550 无溢出时纵向范围为 0。
- 关闭临时服务并恢复浏览器尺寸。在实际 macOS DSH 里确认插件 1.8.4 已启用，新区域可见，右侧有滑块，滚动后可展开设置。桌面端曾短暂显示公开行情不可用，随后自行恢复。

## Release 与交接

本地插件 SHA-256 为 `307578930815e3fe90ab16fdfe1712e76e0a29ac353fd3d00c56ef7938cb92cc`，
完整 ZIP 为 `9b8377db9cac2ff592294c94ef4a06906d2d4026f8018b9fb19d2ac1269b4327`。
在独立 Profile 先后用 `dsh plugin --profile sdk add` 安装实际 1.8.3 和 1.8.4，均退出 0。
正常退出桌面程序，保留用户私有备份及已验证的旧包。执行官方 `dsh plugin --profile desktop add "$DSH_BUNDLE_ARCHIVE"` 退出 0。
本机校验脚本比对 11 个用户状态文件、其余插件来源和受管理配置，重启前后均退出 0。
用 `diff -qr` 和 `cmp` 核对 dist、清单和补丁，退出 0。
桌面 Profile 的 `dsh plugin --profile desktop peers check` 退出 1，提示其他包的 peer 依赖，输出不含本插件，锁文件差异只有本插件。未改其他包。
需要回退时按 [升级和回退手册](../../docs/runbooks/dsh-bundle-upgrade.md) 使用保留的 1.8.3 归档。

主网授权和交易不属于滚动验收。真实账户连接未通过，不把公开行情、已配置标记或模拟测试作为连接或可交易的证明。

## 推送前检查的偏差与修复范围

- 本地 `git push origin HEAD:refs/heads/codex/bybit-ai-quant-sdd` 首轮退出 1，1,244 通过、87 跳过、1 失败。模拟模型封存的故障注入场景期望两次观察，临时 SQLite 记录在启动约 15.56 秒后进入保护，观察数为 0。原因仅记录为 `research_trial_failed`，无法确定是否启动超时。用 `uv run --project python --locked --offline pytest -q` 单跑该节点退出 0。一次 SSH 连接提前关闭，退出 128，复核远端分支未变。
- 第二轮完整推送检查退出 1，1,244 通过、87 跳过、1 失败。上述模拟模型记录了两次观察并按预期进入保护。此次失败在 `test_bybit_operator_exit.py` 的名义额拒绝场景，新进程未在默认 8 秒内返回预期结果。对三个拒绝参数单独执行 `uv run --project python --locked --offline pytest --tb=short -q --durations=3 --disable-warnings python/apps/quant-engine/tests/test_bybit_operator_exit.py::test_operator_exit_rejects_changed_position_or_notional` 返回 0，耗时 5.41 至 6.70 秒。单跑不足以证明全套稳定。
- 同文件中首次启动及重启后的结果均使用现有的 20 秒冷启动等待，唯独拒绝场景沿用运行中进程的 8 秒默认值。该断言要验证仓位不符与名义额超限时拒绝退出。仅将该测试首次读状态改用同一冷启动常量。保留拒绝原因、保护状态、空应急事件表和 8 秒退出检查。无生产超时、策略、引擎或已安装归档变更。验证要求为三个拒绝场景及完整推送检查均通过。
- 修正后再次执行上述三个拒绝场景，退出 0，3 项通过，用时 14.91 秒。对该单文件执行 Ruff 检查、格式检查及 git diff --check，均退出 0。完整推送检查由 Git 钩子执行。
- 第三轮推送检查退出 1，1,234 通过、87 跳过，前两轮所涉用例均通过。其他 10 个模拟用例超时于新进程首次状态读取，涉及条件退出、紧急停止后重启、模拟主网观察进程，另有一次归档命令运行超过 20 秒。以该轮 11 个失败节点为参数执行 `uv run --project python --locked --offline pytest --tb=short --disable-warnings -q --durations=3` 退出 0，11 通过，耗时 86.74 秒。继续将受影响测试在创建进程后的首次读取统一为同一个冷启动时限，保留运行中等待、退出时限、所有业务断言及归档命令的原限时，不改线上进程或测试筛选。
- 冷启动等待调整后按原节点重跑，11 通过，退出 0，用时 83.07 秒。3 个文件的 Ruff 检查、格式检查和 git diff --check 均退出 0。
- 第四轮推送检查退出 1，1,244 通过、87 跳过，只有 SQLite 策略表现模拟用例在 `gap_count == 1` 处读到 0。单独重跑退出 0。该用例在发请求前取当前毫秒作为末端，服务处理请求时的对账窗口可能已覆盖这一刻。`attribute_positions` 仅在对账覆盖不足时计入尾部缺口。测试明确要求一个缺口，应让查到平仓的请求覆盖一段尚未对账的尾部。仅在这个模拟读取中将末端延伸至 HTTP 超时之后，保留缺口数、费用、仓位、恢复和所有其他断言。生产查询时间范围不变。
- 修改后运行 uv run --project python --locked --offline pytest --tb=short -q --disable-warnings python/apps/quant-engine/tests/test_bybit_strategy_performance_process.py 返回 0，SQLite 通过，未配置 PostgreSQL 的用例跳过。Ruff、格式和差异检查均退出 0。
