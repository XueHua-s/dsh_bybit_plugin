# DSH 1.5.1 独立包生命周期验收

日期：2026-12-03。验收使用官方 Desktop `0.2.2-rc.5`、alpha
`0.2.3-alpha.3` 和 Node `24.23.0`，所有 Host 使用独立临时
`DSH_HOME` 的 SDK Profile。未修改现用 Desktop Profile、项目实现或经济研究产物。
本文不包含用户路径、凭证或账户数据；完整原始 argv、退出码及私有收据保留在
1.5.1 本地交付目录的 `evidence/` 中。

## 精确保留归档

| 归档 | SHA-256 |
| --- | --- |
| 最终 1.5.1 | `5f31e4fbf91d97c08a14c99afe2c1f4cf18a9e0f017b79588fc8023d9f316f85` |
| 旧精确 1.4.13 | `1f2a517acf70f08e36b5fb4eec4245dd1835b853f5a0b2ae8acde760bd5c94cd` |

两个官方运行时均已通过实际注册的 `plugin_manager`：安装精确 1.4.13 →
安装精确 1.5.1 → 重装精确 1.4.13 → `remove_bundle`。均退出 0，并核对
每一阶段的实际版本、全部安装文件（366 → 379 → 366）、工具注册、六项
Skills 正文和官方 Skill loader、12 个合成用户文件的字节与私有权限。
临时 SQLite 实际迁移至 `0030_strategy_selection`，保留三行合成记录，完整性
检查为 `ok`。Host 确认 shutdown 并退出 0，临时 Profile 已删除。

## 工作区重新打包的有限差异

工作区原命令 `pnpm --dir apps/dsh-plugin run bundle:lifecycle` 的 Desktop
运行本身退出 0，完整功能检查通过；额外的只读归档身份观察器退出 1，原因是
它实际打出的归档 SHA 为
`ef849907911eec0fcef4eab0cc3bd626feedef47303906919b1750669532cce2`，
并非最终保留归档。此结果没有被标记成精确归档通过。

逐文件比较显示，两包均有 379 个文件。所有运行时 JS（包括 Host、Client）、
sourcemap、源码、README、Skills、配置和其余非 `.d.ts` 文件均逐字一致。
差异限于四个声明 chunk 改名、八个声明入口内容变化，主要是 union 成员顺序与
对应引用；另有一处 `lastClose?: never` 与 `readonly lastClose?: never`
的声明差异。该差异不是纯 tar 元数据，本文没有宣称两包全部字节或声明完全相同。
完整差异保留为私有收据 `desktop-source-pack-difference.json`、
`desktop-declarations.normalized.diff` 及 `desktop-declaration-equivalence.json`。
差异归档也单独保留，未替换最终交付包。

## 精确解包根的原生命周期脚本

最终保留归档另行解包至临时根。未重新构建、修改文件或链接工作区依赖，直接
`pnpm pack` 的结果与最终归档逐字相同，见 `retained-stage-repack.json`。

本机 PNPM `12.6.0` 对独立根直接执行 `pnpm run` 时，自动尝试安装未公开的
workspace 开发依赖并返回 404，因此该启动尝试退出 1。它尚未执行 DSH 生命周期；
原始错误已保留，未归为产品测试通过。随后先核对归档内
`package.json` 的 `bundle:lifecycle` 恰为 `node scripts/plugin-manager-smoke.ts`，
在该精确根直接执行这条原命令，避免包管理器的外部自动安装。归档脚本和产品实现
均未修改。

两种运行时的这一最终检查均已串行通过，现场直接记录到的基础包 SHA 也均与
最终保留归档完全相同。该脚本使用合成 1.5.2 升级和故意损坏的
1.5.3，检查失败自动恢复、降级、link/file 切换、旧归档恢复、工具及 Skills 卸载、
安装后命令、模拟 OAuth 隐私和读取冷却；这些合成版本与上面的真实
1.4.13 → 1.5.1 比较分别记录。

## 适用范围

本轮只验证合成私有状态、临时迁移数据库和包管理生命周期。没有验证实际用户
数据库迁移、真实账户、交易所成交、当前 Desktop 代理配置或主网交易权限。
所有操作严格串行，未提交、推送或修改经济研究证据。

## 最终结果与复核入口

| 检查 | Desktop 0.2.2-rc.5 | alpha 0.2.3-alpha.3 |
| --- | ---: | ---: |
| 精确 1.4.13 → 1.5.1 → 1.4.13 → 卸载 | 退出 0 | 退出 0 |
| 精确解包根的原 `bundle:lifecycle` Node 命令 | 退出 0 | 退出 0 |
| 实际生成基础包等于最终 SHA | 是 | 是 |
| 故意损坏升级的官方自动恢复 | 恢复至 1.5.2 | 恢复至 1.5.2 |
| 私有状态、工具、六项 Skills、模拟 OAuth、冷却及安装命令 | 通过 | 通过 |
| 自建 Profile 与冻结解包临时根清理 | 已完成 | 已完成 |

外层 Node 为 `24.23.0`；精确 Host 收据分别记录 Desktop 内嵌 Node `24.21.0`
及 alpha 的 Node `24.23.0`。本轮没有把有差异的工作区重新打包档替换为交付档，
也没有把两次前置失败隐藏在最终四项成功里。

[脱敏机器回执](evidence/dsh-lifecycle-1.5.1-2026-12-03.json) 包含版本、归档摘要、
实际脚本体、退出码、差异范围及限制。完整 argv、逐阶段文件检查、临时数据库
证明、自动恢复回执和原始日志位于本地 1.5.1 交付目录的以下私有文件：
`lifecycle-verification.json`、`exact-lifecycle.json`、`exact-lifecycle-alpha.json`、
`desktop-lifecycle.json`、`alpha-lifecycle.json`。其中路径已在仓库报告中脱敏，
不会把临时路径失效误记成用户数据丢失。
