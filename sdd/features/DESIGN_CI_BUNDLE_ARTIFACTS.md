# CI Bundle 测试产物交付

## 2026-12-12 原生包升级兼容性

**Drift**　归档内的引擎 0.5.3 已导入 `quant_execution.bybit_proxy`，但元数据接受任何执行包版本。留存的 1.8.2 和 1.8.3 各含一个同名 0.1.0 wheel，只有后者含该模块。工作区的可编辑安装不能证明下载包可以独立启动。

**决定**　沿用已安装的 DSH 1.8.3。变更 `python/packages/quant-execution/pyproject.toml` 为 0.1.1，在 `python/apps/quant-engine/pyproject.toml` 中由引擎 0.5.4 声明执行包下限，刷新 `python/uv.lock` 及 SBOM。版本约束归引擎维护，Host、策略和 Profile 均无需识别 Python 版本。保留 0.5.3 作为既有 OAuth 交接协议的起始版本。

**随包说明**　首次解压发现 `apps/dsh-plugin/README.md` 和 `README.zh-CN.md` 仍建议搭配引擎 0.5.3。同步说明六个 wheel 的安装方式和本次配套版本，重新构建本地候选包并核对运行文件。保留原安装路径及回退包，每份归档用独立 SHA-256 标识。

**防止复发**　用 `scripts/ci-artifacts.ts` 已读出的 Bundle 和引擎 wheel 版本检查归档内两份说明的版本行。只核对版本行，允许正文记录旧版本和恢复步骤。在 `scripts/test-ci-artifacts.ts` 覆盖双语通过、版本过期、说明缺失和正文提及新版本的情况。此检查与版本解析共处于打包层，Host 不感知说明的格式。

**验收**　在 `.github/workflows/ci.yml` 的实际制品扫描与上传之间，校验 SHA256SUMS，在独立临时目录按双语 README 安装锁定依赖和全部 wheel。以隔离模式加载本机交接、只读预检和启动命令的帮助。缺失模块必须阻止上传。只运行帮助，不读取凭证、不启动账户进程。更新主网与升级手册。本地额外复验从旧安装升级。对应主网 Define 第 17 项。

**设计复核**　按 software-design-philosophy 的八项诊断，本次打包改动满足 8/8，评分 10/10，未发现未满足项。版本由 wheel 和插件清单提供，调用方只提供目录和实际版本，说明格式与错误处理留在同一检查函数内。版本行用途、旧版本回退语义及运行边界写入接口注释与手册，审查覆盖了历史混装复现、负例和新环境安装。评分只覆盖本轮结构调整。远端 CI、账户授权和主网运行各自验收。

2026-12-03；当前隔离源码基线。原始 `DEFINE_BYBIT_AI_QUANT.md` / `DESIGN_BYBIT_AI_QUANT.md` 要求可安装 DSH Bundle、独立 Python 组件、校验与可审计交付；本项恢复该交付边界，不新增插件运行时或交易功能。

## 基线与 drift

协调者实查草稿 PR 的 CI run 47115433194：artifacts 空、release 空。英中 README 安装流程需要已构建的 tgz 与六个 native engine workspace wheels，但 CI 没有提供下载途径。现有 CI `verify` 已构建/验证 Bundle、Python、SDK、安全扫描并生成两个 SBOM；macOS Keychain、PostgreSQL 为独立必需 job，公开 Testnet network smoke 明确非阻塞。现有 `pnpm pack`、`bundle-archive.ts`、`uv build` 和 SBOM 入口足以复用，不应发 tag/release 或自动启动引擎。

## 最小设计

新增 CI 测试产物 job，依赖 verify、macos-keychain、postgres-schema 全部成功；draft PR 不过滤。保持 workflow `contents: read`，无 secrets/write/release 权限。全新 checkout 安装锁定依赖、从源码强制 Nx 构建，再运行一个本地可重复的 TypeScript 打包命令。输出目录必须新建且位于 checkout 外，拒绝已有目录，构建/检查临时工作区与最终允许上传目录分开。

只接收一个通过现归档 inspector 的 DSH tgz、六个明确指定 workspace 包的 wheel、两个当次生成的 CycloneDX SBOM，从 uv lock 当次导出的 `native-runtime-requirements.txt`，以及 manifest/SHA256SUMS（10项 payload + 2项清单文件）。对归档成员限定允许根/文件类型、拒绝路径穿越、重复与链接，实际解包后扫描全部明文文件。使用显式 gitleaks 默认规则、空 ignore 文件、忽略 inline allow 标记并隐藏扫描器敏感输出；任一步失败不生成可上传完成集合。workflow 上传仅选定文件模式，缺文件报错，保留14天。

manifest 记录实际 `git rev-parse HEAD` / tree、构建开始时 dirty 状态、产品元数据、逐件文件名/SHA256/字节数和适用 GitHub run 上下文。PR head/base 从 event 精确读取，与实际 checkout 分开；不将默认 merge checkout 冒称 PR head，不宣称本地 dirty 工作副本等同于 clean commit，也不将未签名清单说成来源认证或正式发布。SHA256SUMS 同时覆盖 manifest 和实际产品/SBOM。

为避免生成器修改本地已跟踪 SBOM，给现 TS SBOM 入口添加可选 `--output FILE`（默认行为不变）；Python SBOM 复用现入口，在隔离工作目录生成。英中 README 说明 Actions 成功条件、登录/保留期、下载/解压/核验与 actual checkout 追溯、官方 Plugin Manager 安装和无需源码检出的基础六wheel安装；无可用产物时给出源码构建同一命令回退。

## 官方动作固定

官方 latest release（本次查证）为 [upload-artifact v7.0.2](https://github.com/actions/upload-artifact/releases/tag/v7.0.2)，release 所指 [commit cf430e030ddbb5b0abf93d22962f4752f3646cd9](https://github.com/actions/upload-artifact/commit/cf430e030ddbb5b0abf93d22962f4752f3646cd9)。其 [action.yml](https://github.com/actions/upload-artifact/blob/cf430e030ddbb5b0abf93d22962f4752f3646cd9/action.yml) 使用 Node24，上传 job 使用当前 GitHub-hosted Ubuntu24.04。上传设置 archive=true、if-no-files-found=error、include-hidden-files=false；官方支持的 artifact URL 需要 GitHub 登录且会过期。

## 结构与验证

打包命令集中隐藏允许清单、归档/扫描、manifest 的知识，workflow 只负责必需 job 顺序及上传；避免多段 shell 重复版本清单或引入发布框架。沿用软件设计哲学，当前设计诊断9/10；未满足行是独立远端CI运行覆盖，由协调者在草稿PR实际验收，不能以本地通过代替。

文件：`.github/workflows/ci.yml`、`scripts/ci-artifacts.ts`（必要时单一归档检查模块与对应测试，每个<500行）、现 TS SBOM 入口、英中 README、此 Design 与 Build 报告。验证：新隔离源码安装锁定依赖、实际源码构建/pack/six-wheel/SBOM/解包secret scan；类型/lint/format；构造禁止成员、合成secret、已有输出目录等拒绝反例；manifest核对实际checkout与hash/大小；远端upload和永久公开证据由协调者独立完成。无 Git commit/push、真实账户、Mainnet 或引擎启动。

## 基础运行时无需源码的安装增量

协调者独立实测 `uv export --project python --locked --no-dev --no-emit-workspace --no-header --no-annotate --format requirements.txt` 得到公共第三方精确pin与SHA256，保留fsspec安全覆盖。新增该当次生成清单到实际明文scan、manifest/SHA256SUMS与CI显式上传；校验UV标准输出仅含精确第三方名字/版本、标准marker和SHA256，拒绝URL、路径、workspace自身包与未固定依赖，不写额外复杂解析器。README在解压且SHA通过后用三条命令创建Python3.12环境、按hash且--no-deps安装基础第三方依赖、--no-deps安装六wheel。可选postgres/vectorbt/qlib仍用原源码uv路径。最终计数10个payload+manifest/SHA256SUMS共12文件。

## PR merge 双父绑定补证

独立检查指出，仅验证父列表含head仍可能把另一base的merge标为当前PR。读取实际Git父列表，清单记录`checkout_parents`；merge只在恰有两个父且按GitHub标准顺序`[event.base.sha,event.head.sha]`完全一致时接受，直接检出head仍标为head。用既有工具测试内全新独立bare Git对象库（无共享objects/config/index、清除继承GIT_*）生成真实commit-tree图，覆盖head/正确merge，以及错base、倒序、错head、多父、单父、无父和event base/head不匹配反例。仅创建测试对象，不提交源码仓库、不动dist或新增job。

## 基础运行时的封存回放依赖修正

协调者在按 README 从零安装的 macOS 环境实际重放公开 selector-study v4，CLI 首轮拒绝行为依赖不匹配：八份输入摘要、六包、平台和其余版本一致，唯一差异是当前缺少 `runtime:six`，封存值为 `1.17.0`。这是基础导出遗漏，不能改封存记录或经济判据来适配。保留先前51个pin/716个hash的历史结果。

最小修正是在虚拟 uv workspace 的基础依赖显式加入已锁定的 `six==1.17.0`，不改六包、引擎/插件代码、版本或构建输入规则。执行 `uv lock --project python --offline`，要求只增加 workspace 的 dependency/requires-dist 两项，其余锁定发行版及制品hash逐字保持。原导出入口自然包含该模块，并用实际导出、严格现有 requirements 校验与独立安装核实。README 将基础安装可无源码与封存研究的精确平台/Python/行为依赖匹配分别说明，不宣称跨平台重放同一封存结果；可选扩展路径不变。此项保持原模块边界，依赖知识归 workspace，沿用现有导出入口；没有新增脚本或产品特例。
