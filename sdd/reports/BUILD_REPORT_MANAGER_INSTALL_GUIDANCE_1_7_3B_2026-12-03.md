# 1.7.3B 安装文档修正

日期 2026-12-03。实施与独立审查分开。A 包 SHA-256 为 `242ac769d881daa575e32b4e24c4565f86dc8bb348343410fa8153e6c239bf4c`，保留归档及全部原证据。

## Drift / Define

真实官方 Manager 独审确认 A 文档所称「插件 → Bybit 量化 → 配置」入口不存在，Manager 中文详情中的相对手册链接未成为可点链接。根 `docs/DETAIL.md` 仍有过时的全局禁止交单和手改受管理 Profile 指令。说明文字本身需要修正，程序、策略与权限合同不变。

默认连接只需已验证的「Bybit → 设置 → 使用 Bybit OAuth 连接」。只有原生服务或高级非秘密设置使用 configuration-only Bundle。既有独立实测在正式 Manager 中经过产品安装、配置层后装、升级和回退，21 项规范设置/路径及完整 config 均相同。此为配置保全证据，不是账户连接或交易授权。

## Design / 文件边界

仅覆盖随包 `README.md`、`README.zh-CN.md`、`docs/DETAIL.md` 和两份 locale。移除不存在的按钮，说明完整配置对象、产品先装启用、配置层后装启用以及升级先移除配置层的顺序。手册使用已推送 `b562a192ccd658378cb46d0db3318fdd7a4bf360` 的稳定 HTTPS runbook 链接，避免 Manager 相对链接和自链接。简介与新段落采用短完整句，不用分号。

根 `docs/DETAIL.md` 保留原引用路径，改为现行双语安装指南索引。其余运行源码、编译文件、技能、包内脚本、版本和依赖不改。版本仍 1.7.3，Python 仍 0.4.1。B 从精确 A 安全展开后覆盖获准的说明文件，再用正式 pnpm pack。W 不重建，不接触 Profile、账户、真实秘密或远端。

协调者随后授权同时修正 `cordis.patch.yml` 一条过时注释，说明默认模拟与另行授权的原生 Testnet 请求。允许归档差异因此增为六个正规文件，其余 414 项必须逐字相同。用已有 YAML 解析器比较 A 与 B 的配置对象，实际值完全不变。

## Build / 当前状态

已读 AGENTS、既有配置层/升级 runbook 和独立 21 项实测摘要。默认 OAuth 路径与高级配置层分开。新段落只用完整短句，未用缺失按钮、自链接或相对手册链接。已有回退顺序和完整 config 对象语义均保留。

| 实际命令 / 核对 | Exit | 结果 |
|---|---:|---|
| 精确 A 摘要核验及安全展开 | 0 | 拒绝重复、不安全路径和非正规成员，保留 A 原件 |
| `pnpm pack --pack-destination <B交付目录>`，独立展开包 cwd | 0 | 正式 pnpm 封装，不用 W 的 dist，不重建 |
| A/B 完整正规成员比较 | 0 | 名单均为 420，六项批准差异，其余 414 项逐字一致 |
| `node apps/dsh-plugin/scripts/check-bundle.ts --archive <B归档>` | 0 | 使用原包兼容校验，关键边界不变 |
| 已有 `yaml@2.9.0` 解析 A/B 并 `deepEqual` | 0 | 对象完全一致，YAML 仅改一条注释 |
| 固定 HTTPS 链接逐一核对 Git 对象 | 0 | 六个目标 URL 均对应已推送 b562 的现存 runbook，正文没有分号、旧按钮或相对手册链接 |
| `gitleaks dir <独立展开包> --redact --no-banner --report-format json` | 0 | 没有凭据发现 |
| `git diff --check` | 0 | 文档补丁有效 |

414 项复用包括 161 个运行 JS、133 个声明文件、83 个 source map、六份 Skill 和 26 个包内脚本。实际 YAML 值、风控、模型、运行代码、版本、端口和依赖无变化。不重新生成没有变动的程序或 SBOM，不把 A 的验收改称 B 的新实测。

## 交付 / 待独审

B 归档 `bybit-quant-dsh-plugin-1.7.3.tgz`，SHA-256 `c4e8eb2518c55868fb7bcea735b7d0fe06ea990023b922a2259c960d46f60208`，1,048,016 bytes。A 的 SHA 仍相同，原证据完整保留。长期私有 B evidence 保存实际命令、退出码、完整逐项比较、YAML 对象摘要及扫描结果。

公开机读收据：[manager-install-guidance-1.7.3b-2026-12-03.json](evidence/manager-install-guidance-1.7.3b-2026-12-03.json)。默认路径与高级配置流程已经校订。真实 Manager 中的链接点击和实装体验仍待独立复核，不能由静态 URL 核对推断通过。未提交、推送或改变真实桌面状态。六份相同 wheel 的复制由协调者执行。
