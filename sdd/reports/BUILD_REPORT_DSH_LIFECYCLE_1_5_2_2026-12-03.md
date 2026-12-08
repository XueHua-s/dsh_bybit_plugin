# DSH 1.5.2 独立官方生命周期复验

日期：2026-12-03。结论：隔离夹具范围通过；四条真实运行均退出 0。没有修改产品源码、当前 Desktop Profile、真实用户数据或交易所账户。

## 封存对象

- 最终 1.5.2：`sha256:957ec521de863d5792e77a8761bfdbeb20bd7cd0432aed13d5fef5bac06f6087`，379 个常规成员。
- 回退基线 1.5.1：`sha256:5f31e4fbf91d97c08a14c99afe2c1f4cf18a9e0f017b79588fc8023d9f316f85`，379 个常规成员。
- 两份归档均先验真实 SHA；逐文件比对与 Skill 验证使用归档原字节。未用工作区重打包替代精确归档。

## 精确双版本官方宿主

| 官方管理器 | 宿主 Node | 实际阶段 | 每阶段结果 | 退出码 |
| --- | --- | --- | --- | --- |
| 0.2.2-rc.5 | 24.21.0 | 未安装 → 1.5.1 → 1.5.2 → 1.5.1 → 未安装 | 通过 | 0 |
| 0.2.3-alpha.3 | 24.23.0 | 未安装 → 1.5.1 → 1.5.2 → 1.5.1 → 未安装 | 通过 | 0 |

两次均由官方宿主实际注册的 `plugin_manager` 执行 `install_bundle` / `remove_bundle`。每个已安装阶段核对 379 个归档成员 SHA、注册 Tool、六项 Skill 的目录/正文及官方 `skill` loader；卸载后检查消失。默认没有 Testnet 策略执行 Tool。每个阶段均核对 12 个合成状态文件字节及私有权限，包括 SQLite、迁移前备份与占位策略/交易历史/审计记录。

临时 SQLite 在夹具准备时通过真实迁移进入 `0031_native_protection_history`，前后 `integrity_check=ok`、3 个占位行且文件字节保持。这里的回退是 Bundle 回退，未执行数据库 schema 降级。精确用例中 Bybit fetch、账户/交易 Tool 执行均为 0；两个临时 Home 均已删除。

## 归档随附原脚本的故障恢复

两套官方运行时均从最终归档独立解包，执行未修改的 `scripts/plugin-manager-smoke.ts`（声明入口 `bundle:lifecycle`），退出 0。观察器证实原脚本基础包的 SHA 与封存 1.5.2 完全相同。

合成 1.5.3 升级成功；缺少 Bundle 声明的合成 1.5.4 以 `not-bundle` 失败，官方管理器自动恢复 1.5.3。`link:` 自动更新被拒绝，`file:` 切换及恢复 1.5.2 成功。合成用户状态、管理 OAuth 夹具、账户脱敏边界、429 冷却及六项 Skill 官方 loader 均通过；全部自有临时目录已清理。这一补充套件会调用非法参数或模拟账户/授权/冷却工具，不能写成账户 Tool 零调用；冷却请求是 mock，真实交易所请求为 0。

## 命令与证据

以下是实际命令的路径脱敏形式；完整 argv、逐阶段收据、脚本快照和打包观察记录存于本次私有交付 `evidence/`，公开机器收据保留每份证据 SHA。

```sh
node "$LIFECYCLE_DRIVER" "$REPO" "$DESKTOP_DSH" "$BASELINE_TGZ" "$FINAL_TGZ" "$EVIDENCE/exact-lifecycle-desktop.json"
node "$LIFECYCLE_DRIVER" "$REPO" "$ALPHA_DSH" "$BASELINE_TGZ" "$FINAL_TGZ" "$EVIDENCE/exact-lifecycle-alpha.json"
"$REPO/python/.venv/bin/python" "$EVIDENCE/run-shipped-lifecycle.py" "$DELIVERY" desktop "$DESKTOP_DSH"
"$REPO/python/.venv/bin/python" "$EVIDENCE/run-shipped-lifecycle.py" "$DELIVERY" alpha "$ALPHA_DSH"
```

`LIFECYCLE_DRIVER` 是本轮复用的隔离驱动，已连同 probe 原字节归档至私有交付；两条精确运行的驱动 Node 为 22.20.0，宿主 Node 如上表。公开收据：[dsh-lifecycle-1.5.2-2026-12-03.json](evidence/dsh-lifecycle-1.5.2-2026-12-03.json)。设计：[原生保护审计设计](../features/DESIGN_NATIVE_PROTECTION_AUDIT.md)。

## 仍未由本项验证的经营行为

本项没有验证真实账户、真实成交、成交后恢复、前向观测期、PostgreSQL 实测、当前 Desktop 新版本 UI 或新的真实模型评估；不替代这些独立验收。本轮没有发现需要修复的生命周期缺陷，也没有提交或推送。
