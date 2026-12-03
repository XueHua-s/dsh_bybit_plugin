# §6 上游源码与许可原文取证

日期 2026-12-03。隔离工作树基线 `544fb5d006f5b46885a458168411296242e667fa`。实施与独立审查分开，无提交或推送。

## Drift / Define

现有 GitHub 审计后续分节已记录核心行为，不需要再复制一篇完整分析。缺口是逐库可复核的许可证原文件、NOTICE 检查范围和源码字节凭据。旧分节仍以「当前」描述当时未采用 Qlib/VectorBT/Nautilus 的状态，容易与现有锁文件和适配器混淆。

原 §6 的 13 项加保留的 freqtrade-strategies 共 14 库。分别核对既有审阅提交、实际依赖版本锚点和检查时的默认分支。原许可文件与源码各自记录 URL、HTTP 状态、检查时间、字节数和 SHA-256。源码摘要与 API/SPDX 字段不能代替许可原文。

## Design

只改既有 `docs/research/github-repository-audit.md`，在顶部给出当前索引，保留历史审核并订正其时态。逐库有限凭据最终放一份 `sdd/reports/evidence/upstream-reviewed-manifest-2026-12-03.json`。许可与源码正文仅留在私有只读取证目录，不发布第三方原文。

默认分支用免凭证 `git ls-remote --symref`。根目录 Git tree 决定实际许可/NOTICE 路径，再读取固定提交 raw 字节。NOTICE 缺失只限完整根树及明确检查的子目录，不能推广到全仓/依赖闭包。Nautilus 1.231.0 与 2.x、Qlib 0.9.7、VectorBT 1.2.2 和 TradingAgents 新旧实现分别记录。上游不运行、不安装，不改本地运行时、Skill、依赖或权限。

## Build / 当前状态

已读 AGENTS 和既有审计/锁文件/本地适配器。初审与后续分节中不同的提交也逐一补核，同一 repo/commit 合并，最终为 14 库、26 个快照、104 个实际文件。26 份完整根树与全部文件均 HTTP 200。原 14 项初表的提交均在覆盖范围内，Nautilus 原已更正的 2.x 提交沿用，其更早的截断无效引用不伪造为本次已验证来源。

实际命令在私有取证目录执行，脚本名及退出码如下。脚本仅用标准库作免凭证公共读取、解析与摘要，不执行第三方源码。

| 真实命令 / 检查 | Exit | 结果 |
|---|---:|---|
| `python3 heads.py` | 0 | 14 次 `git -c credential.helper= ls-remote --symref <公开URL> HEAD` 各 exit 0，记录默认分支、SHA、UTC 时刻 |
| `python3 collect.py` | 0 | 按固定提交读取根树与实际 LICENSE/核心/元数据，原文只缓存，不发布 |
| `python3 supplement.py` | 0 | TradingAgents licenses/ 下两份 OFL，三次 PyPI 固定版本元数据，三项真实 tag/peeled ref 各 exit 0 |
| `python3 finalize_evidence.py` | 0 | 独立许可/源码摘要核对，四个既有 Host 源码锚点全部匹配 |
| `python3 initial_history.py` | 0 | 再补六个最初历史提交，无失败文件读取 |
| `python3 freeze_manifest.py` | 0 | Freqtrade 三次审阅提交的 main.py、freqtradebot.py，canonical URL 和版本证据 |
| JSON/私有原文字节一致性与默认路径验证 | 0 | 所有 104 个摘要匹配，26 个 defaultSourcePath 均注册为对应核心文件 |
| `gitleaks dir <三份交付文件> --redact --no-banner --report-format json` | 0 | 无凭据发现，无第三方原文入库 |
| `git diff --check` | 0 | 仅审计、有限数据及本报告变更 |

当前固定分支比后续既有审阅前进的有 Nautilus、pybit 和 Freqtrade。Nautilus 1.231.0 的 tag、Qlib 0.9.7、VectorBT 1.2.2 的 tag 与 PyPI 元数据均独立记录，不能用 2.x、main 或 package license 标签替代实际采用版本。Nautilus 不同版本的 only/or-later 元数据分别记录，不由相同根 LGPL 文本推断其法律适用。VectorBT 原文含 Commons Clause 与 Apache 正文。ElegantRL 根 Apache 与 rlsolver 的 MIT 分开，订正原初表的混写。TradingAgents 新 TS/Skill 与旧 Python 图分开，并单列两份 OFL 字体许可范围。

全部快照的根树没有 NOTICE 命名项。这只证明所查根目录的缺失，不能代表全仓、发行 wheel 或传递依赖没有 NOTICE。文件内容身份、许可原文判读和当前工具再次读取是否成功是三个独立事实，不相互替代。本轮未测试第三方运行时、完整源码历史、全依赖许可闭包或具体用途的法律适用。

## 冻结与交付

先交接的数据 v1 摘要为 `972e1b1a1c5c9287effc45373ec0f82ac24257ec1c44296bc89adedb5a73e4c9`，原字节保留在私有 frozen-v1。最终派生版使用新的唯一文件名，不覆盖冻结历史。新增每快照推荐入口和每许可 root/font/subtree 范围，既有原文件、提交与摘要不变。

最终 manifest SHA-256 为 `de0bd0daef74f628a6f80746d666e66f8f9ce9cf842d1eb29376a452f79fb6db`。其 `license_text_review` 仅为历史原文观察，实时 source/license verification 必须另行进行。超限、网络失败、未匹配文件或版本均不能用历史标签冒称验证成功。

最终只交付既有审核文件、[冻结 manifest](evidence/upstream-reviewed-manifest-2026-12-03.json) 和本报告。未修改运行时、依赖、Skill、Profile 或账户。后续产品中的来源检索与独立核查由不同实现/复核者负责，不在本次文档工作中宣称通过。
