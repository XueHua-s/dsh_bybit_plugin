# CI Bundle 测试产物交付 Build 补证

2026-12-03。对应 `sdd/features/DESIGN_CI_BUNDLE_ARTIFACTS.md`，原始 Bundle 架构/交付范围沿用 `DEFINE_BYBIT_AI_QUANT.md` / `DESIGN_BYBIT_AI_QUANT.md`。实施者在协调者指定的新隔离工作树从源码安装和构建，没有复制旧 dist；未 commit、push、tag、release、启动引擎或访问真实账户/Mainnet。

## 基线与实施边界

协调者独立查到草稿 PR exact CI run 47115433194 的 artifacts 与 release 均空；本作者未将该观察冒称为自己远端运行。源码 CI 确认只有检查/SBOM，没有上传；英中 README 却要求打好的 Bundle 与六 wheels。新增只读 CI `ci-artifacts` job，`needs` verify、macos-keychain、postgres-schema 全部成功，不过滤 draft PR；原公开 Testnet network job 继续非阻塞。没有增加写权限/secret/release/自动引擎启动。

一个 TypeScript 命令集中完成有限交付：强制禁用 Nx 缓存的源码构建 → 现有 pnpm pack/Bundle inspector → 明确六个 uv workspace 包 wheel → 两个当次 SBOM → 当次 uv lock 基础运行时 requirements → 全部实际解包和显式默认规则 gitleaks 扫描 → manifest/SHA256SUMS。拒绝已有输出目录、checkout 内输出、未知成员、路径穿越、重复与链接；非 dist Bundle 成员须为 Git 跟踪文件，仅允许 pnpm 自动附加且与工作区 LICENSE 完全同字节的公共许可证。失败删除未完成输出；临时解包与上传树分离，最终只允许10 payload+manifest/SHA共12文件。

扫描显式使用默认规则、空 ignore 文件和 `--ignore-gitleaks-allow`；不信任用户本地 allow list，捕获而不打印扫描器内容。wheel ZIP 的合法 Hatchling metadata 未设置 POSIX 文件类型位会被 zipinfo 显示为 `?`，按普通 ZIP 文件处理并在解包后 lstat 复核；符号链接/硬链接依然拒绝。

manifest 由实际 Git HEAD/tree、dirty 状态、实际 pack/wheel 元数据、文件名/大小/SHA256 和公开 CI run 上下文构造；Git 子进程移除继承的 GIT_* 本地控制变量。PR head/base 与实际 checkout 分开，CI 比较 GITHUB_SHA 与真实 HEAD，只有真正 merge 且含 PR head 的检出才标 merge。CI 必须 clean，构建结束再检查 commit/clean 状态；本地 dirty 工作副本如实标记，不当作 clean commit 或来源签名。

基础 `native-runtime-requirements.txt` 复用 `uv export --locked --no-dev --no-emit-workspace --no-header --no-annotate --format requirements.txt`。标准输出仅接受公共第三方精确名字/版本、标准 marker 和 SHA256；拒绝 workspace 包、URL、路径和未固定要求。清单已进入明文 scan、manifest、SHA及CI显式上传。用户在校验后的解压目录创建Python3.12环境、按hash且--no-deps安装基础第三方、--no-deps安装六wheel，无需克隆仓库；可选postgres/vectorbt/qlib保留源码uv开发路径。

现 TS SBOM 生成器增加可选 `--output FILE`，默认无参行为保留，避免打包覆盖已跟踪根SBOM。该脚本属于 packaged scripts，因此会改变包字节；没有宣称旧1.7.5D的身份不变。协调者另行把最终产品统一为1.7.6并作D→新版本验收；本报告的本地包仅为实施中工作副本验证。

## 官方上传动作查证

官方 [latest release v7.0.2](https://github.com/actions/upload-artifact/releases/tag/v7.0.2) 指向 [cf430e030ddbb5b0abf93d22962f4752f3646cd9](https://github.com/actions/upload-artifact/commit/cf430e030ddbb5b0abf93d22962f4752f3646cd9)，已在 YAML 使用完整固定 SHA。官方 [action.yml](https://github.com/actions/upload-artifact/blob/cf430e030ddbb5b0abf93d22962f4752f3646cd9/action.yml) 为 Node24；新job是GitHub-hosted Ubuntu24.04。上传显式选择tgz/六wheel/两个SBOM/requirements/manifest/SHA，缺文件报错，压缩0、隐藏文件false、保留14天。README说明GitHub登录、fork审批、必需job成功与过期条件，不将测试artifact称为正式release。

## 本作者实际命令与结果

本轮初次读隔离树时 node_modules、Python .venv 与 app dist 均不存在。下表以 `TASK_ROOT` 表示协调者指定隔离工作树的父目录；工作副本的实际commit为 `89303a5fc8e156f39933c15a51451bee0f34a40c`，tree `ebe777a9bd34be6f99a8cccfdc26419281f4a4bf`，manifest如实为 dirty=true / local。最终CI clean检出、PR merge上下文与远端下载由协调者独立核验。

| 命令 | 实测 |
| --- | --- |
| `pnpm install --frozen-lockfile` | **0**，按锁定依赖建立新Node环境 |
| `uv sync --project python --locked --all-groups --extra postgres --extra vectorbt --extra qlib` | **0**，建立新Python环境并实际构建六个workspace源包 |
| `node scripts/ci-artifacts.ts --output "$TASK_ROOT/standalone-download"` | **0**；本命令内部正常执行禁用缓存Nx源码build、pnpm pack、六次uv wheel build、两个SBOM、requirements export与实际解包扫描，10 payload+2清单文件 |
| `node apps/dsh-plugin/scripts/check-bundle.ts --archive "$TASK_ROOT/standalone-download/bybit-quant-dsh-plugin-1.7.5.tgz"` | **0**；这里只是本轮dirty工作副本实际版本，代码没有写死1.7.5/1.7.6 |
| 在产物目录 `shasum -a 256 --check SHA256SUMS` | **0**；全部11条checksum通过（SHA文件不自哈希） |
| 实际manifest/目录/stat/Git核对 | **0**；10 payload、12文件、六wheel、两SBOM；每项大小与实际文件一致，commit与真实Git HEAD一致；SBOM无file://、本机home或checkout路径 |
| `node scripts/test-ci-artifacts.ts` | **0**；真实tar普通文件通过，禁止成员/链接、已有输出/checkout内输出、实际合成secret默认规则scan拒绝，requirements URL/路径/workspace/未固定/无hash反例拒绝 |
| `node node_modules/typescript/bin/tsc -p scripts/tsconfig.json` | **0** |
| `node node_modules/typescript/bin/tsc --noEmit -p apps/dsh-plugin/tsconfig.json` | **0**；本轮实施时源码，后续UI作者改动另行集成 |
| `node node_modules/oxfmt/bin/oxfmt --check scripts/ci-artifacts.ts scripts/test-ci-artifacts.ts apps/dsh-plugin/scripts/sbom.ts` | **0** |
| `node node_modules/oxlint/bin/oxlint scripts/ci-artifacts.ts scripts/test-ci-artifacts.ts apps/dsh-plugin/scripts/sbom.ts` | **0**，无警告 |
| `node scripts/git-hooks.ts check-secrets` | **0**，本轮源/历史扫描；本机gitleaks版本8.30.1；CI另沿现有SHA验证安装相同版 |
| 用Python现有yaml模块解析workflow并核对read-only permissions、三项needs、upload固定SHA | **0**；本机未安装actionlint，没有冒称运行它或远端Actions |
| `wc -l` 三个手写TS（最终PR绑定增量后） | 430 / 115 / 101，均<500 |

真实初始失败保留：首次完整构建已产出Bundle和六wheel，但严格权限解析将Hatchling metadata的 `?` 当成非法文件，退出1并清理输出；核对真实ZIP元数据后按上述合法文件类型修复，重跑0。加上tracked-only保护后，pnpm自动附加的公共工作区LICENSE被拒绝，退出1并清理；仅为与tracked工作区LICENSE字节完全相同的继承许可证增加明确例外，重跑0。没有禁用扫描或放宽未知/私有文件上传。

## 无源码目录的独立安装复验

将本次新产物放入没有.git、python/uv.lock或源码的全新目录，在该目录照README三条命令实际执行：

```sh
uv venv --python 3.12 .venv/bybit-native
uv pip install --python .venv/bybit-native/bin/python --no-deps --require-hashes -r native-runtime-requirements.txt
uv pip install --python .venv/bybit-native/bin/python --no-deps ./bybit_quant_*.whl
```

三项均退出0，当前macOS平台安装50个公共第三方包与6个wheel；导出清单为跨支持平台的51个精确pin/716个SHA256。独立Python `-I` 核实六包均来自新环境site-packages、非editable、无源码checkout，fsspec为2026.6.0。该环境 `quant-engine-research --help` 退出0；没有启动服务、账户进程或任何交易。README已经用这三条代替克隆匹配git/搬移wheels的摩擦；manifest源码SHA仍用于追溯。

## 本轮实际产物清单

以下为本轮dirty、实施中1.7.5工作副本的实测值，**不是旧D归档或最终1.7.6交付**。本地原始manifest/SHA与文件在 `TASK_ROOT/standalone-download`，永久公开证据由协调者处理。

| 文件 | 字节数 | SHA256 |
| --- | ---: | --- |
| `bybit_quant_data-0.1.1-py3-none-any.whl` | 167268 | `d8ed3b19bd93a904ff4e29cbfd39b0ed3196740b567bd45bbbd59fceb4f06dac` |
| `bybit_quant_engine-0.4.1-py3-none-any.whl` | 419240 | `31ed098e3fa927a28865868ddb6fe52385a73976ba5080a0d3ef00c25294d49a` |
| `bybit_quant_execution-0.1.0-py3-none-any.whl` | 111839 | `5c8a216b039c973cac4ae167ebe48b949845577ef63ebd80fe150f72e3c5aacb` |
| `bybit_quant_portfolio-0.1.0-py3-none-any.whl` | 5000 | `fb51c1f2181f3d3e1207f4604075e98eb613b32d14ecfdb73b536f754578b7d9` |
| `bybit_quant_risk-0.1.0-py3-none-any.whl` | 10014 | `ffff73a3767179fcc638dd3c7ed162a50a6ff880519cdbb6248de60363a806d4` |
| `bybit_quant_strategies-0.1.0-py3-none-any.whl` | 21393 | `01b41ca524a44fa56f7b0ff98a46564f17a27e6b9cae34ce24e23dc34e0b0586` |
| `bybit-quant-dsh-plugin-1.7.5.tgz` | 1175304 | `8a030633cb686c3835c31bb18085b7a322b0ded5e7d47e5e8dd5a1cbd88b9143` |
| `native-runtime-requirements.txt` | 61983 | `dcd301a0f09f4310835f3210bdeb624e3ab738a4e04ed5a798f4da1467166b81` |
| `sbom.cdx.json` | 69708 | `ede9aab5cc60f6e344c1e1bb6960e90233fbec106d511956e09a5f8fee963787` |
| `sbom.python.cdx.json` | 307180 | `499333bd987733173833fe46a8cc54f3a7473dc99295fba330d8e6fa6421c03c` |

Node SBOM实测237组件、Python SBOM252组件；它们由本次命令实际生成，不是复制仓库旧SBOM充数。

## 所改文件与未完成项

- `.github/workflows/ci.yml`：成功依赖、干净来源构建与显式上传。
- `scripts/ci-artifacts.ts` / `scripts/test-ci-artifacts.ts`：单入口交付与实际拒绝回归。
- 根 `package.json`：将新回归接入既有mandatory `test:tooling`。
- `apps/dsh-plugin/scripts/sbom.ts`：可选输出路径，默认行为保留。
- 根 `README.md` / `README.zh-CN.md`：Actions条件、校验、无需源码的三条基础安装与源码构建回退；首行最终版本由协调者统一。
- 此Build报告与对应Design。

剩余是协调者的最终1.7.6禁用缓存构建/正式包验收、草稿PR实际全门、CI artifact上传/登录下载/过期条件和永久公开证据。代码已准备好，本文不把本地验证冒称为远端已上传、release已发布或最终1.7.6已验收。协调者宣布开始正式build后，本作者停止任何并行build/dist写入，仅完成静态文档与扫描。当前诊断9/10，未完成行是独立远端CI/最终版本交付覆盖，交接后继续由独立验收关闭。

## 分发独立检查后的 PR base/head 绑定修正

协调者指出 sourceMetadata 之前仅核父列表含head，却把event base写入清单，不能证明merge确实使用了该base。仅修改分发脚本：从Git读取并记录`source.checkout_parents`；直接head检出仍接受。merge必须恰好两个父，实际第一父等于event base，第二父等于event head，否则拒绝，不能只凭head出现就标为merge。该脚本不入DSH归档，没有修改包、dist、job或插件权限。

原 `scripts/test-ci-artifacts.ts` 增加独立bare Git对象库，用 `mktree`/`commit-tree`生成真实图并用实际`rev-list --parents`取父关系。子进程清除继承GIT_*，禁用系统/用户Git配置并使用纯合成身份，临时库没有共享objects/config/index，也不更改源码仓库HEAD。两个正例（直接head、标准base/head merge）及八个反例（错误base、倒序、错误head、三父、单父、无父、event base错误、event head错误）全部通过。是临时测试对象，不是源码提交或推送。

此次仅运行静态检查和既有工具测试；按协调者要求，没有与最终1.7.6正式build并行重建/pack或写dist。上方本地实施中产物表保留原值，不被新元数据字段回写；正式CI将从最终检出重新生成manifest与SHA。

PR绑定增量最终实际命令：`node scripts/test-ci-artifacts.ts` **0**（真实图10例及原archive/scan/requirements反例）；`node node_modules/typescript/bin/tsc -p scripts/tsconfig.json` **0**；三文件`oxfmt --check` / `oxlint` 均 **0**、无警告；最终430/115/101行。

## 零源码安装的 six 依赖反例与修正

独立验收在真实干净 macOS 安装中调用公开 selector-study v4 的 `selector-study-replay`，CLI 首轮退出 **1**，仅返回 `Strategy research command refused`。协调者逐项核对八份原始行情摘要、六包、平台和行为依赖，唯一差异是基础安装缺少 `runtime:six`，冻结记录为 `1.17.0`。首轮失败保留，没有改封存定义、摘要或经济判据。上方51个pin/716个SHA的安装和导出记录是当时真实结果，继续保留，不回写成修正后的数量。

在原隔离树基线 `f546add157268debd556b0cc52e2bf30bedac489`，只给虚拟 workspace 的基础 dependencies 增加 `six==1.17.0`。`uv lock --project python --offline` **0**，共解析254个package；实际文本diff仅 workspace dependencies/requires-dist各加一行，独立 TOML 逐项比较确认其余253个package及制品元数据无变化。六包、引擎/插件实现和版本、冻结研究、构建规则不变；未重建包、写dist、提交或推送。

正常导出入口重新执行：

```sh
uv export --project python --offline --locked --no-dev --no-emit-workspace --no-header --no-annotate --format requirements.txt --output-file "$PROOF/native-runtime-requirements.txt"
```

退出 **0**，现在为 **52个精确pin / 718个SHA256**，62165字节，SHA256 `150e5d0330b89c1d591c61f6db2da5fe0ce1bf17b19341b9d761278775f09b87`。新增six的sdist/wheel哈希分别为 `ff70335d468e7eb6ec65b95b99d3a2836546063f63acc5171de367e834932a81` / `4721f391ed90541fddacab5acf947aa0d3dc7d27b2e1e8eda2be8970586c3274`，均与原锁一致。既有manifest/SHA/扫描/上传入口自动纳入新导出，不改清单规则，也不将旧产物中的requirements冒称已更新。

`scripts/test-ci-artifacts.ts` 增加真实 `uv export --offline --locked` 回归：现有严格公共pin/hash校验必须通过，基础导出须包含six精确版本及SHA。CI检查基础导出，公开封存研究另用匹配运行时重放。`node scripts/test-ci-artifacts.ts` **0**，原PR父图、归档、secret scan与畸形requirements反例保留；脚本136行。scripts TypeScript检查、此测试oxfmt/oxlint和`git diff --check`均 **0**；新导出实际明文secret scan **0**。英中README仅补源码free安装与封存重放的Python/OS/架构/行为依赖边界。

在全新无源码目录，用本次导出与当轮ci-local的六个实际wheel离线运行三步安装，均 **0**；独立 `python -I` metadata检查 **0**，确认CPython3.12.16、six1.17.0、fsspec2026.6.0、engine0.4.1，安装来源为新site-packages。初次另起的无超时冷native import由审查者主动终止（子进程 **-15**、检查脚本 **1**），保留该结果；改用限时、私有HOME的metadata检查，native import由随后实际CLI回放覆盖，不重复冷初始化。

安装实际使用 `uv venv --offline --python "$MATCHING_PYTHON" "$VENV"`、`uv pip install --offline --python "$VENV/bin/python" --no-deps --require-hashes --only-binary :all: -r "$PROOF/native-runtime-requirements.txt"`，再以 `--offline --no-deps` 安装六wheel；本机实际51个第三方包。匹配运行时为macOS/arm64、CPython3.12.16，产品wheel与ci-local逐件同字节；这项修正没有生成新的正式CI归档。

本作者随后在禁网sandbox、私有HOME下实际执行协调者冻结的公开驱动（驱动未修改）：`python "$REPLAY_DRIVER" "$VENV" f546add157268debd556b0cc52e2bf30bedac489 "$PROOF/public-v4-replay"`。驱动从该commit读取公开八份输入、v4封存及预期结果，分别调用正常 `quant-engine-research selector-study-replay`。整体 **0**；base **0 / 94.06s**、double_execution_costs **0 / 31.42s**，两者所有输出字段与原结果一致。结果artifact SHA分别为 `6ad863e47a1689a9a403f9cb8d96456ec121131b0e4e25c8966b84f4fe58a036` / `641db890bbeb879af151a2df2737aa2c2d643622309a5984f34a0b4b8ca0cfc7`。用原成本输入重放双倍成本封存，正常CLI退出 **1**，stdout为空。两场景仍各仅1/4周胜过被动，authority仍none、state仍research_only。没有新行情、账户、服务或交易。

私有证据位于当轮交付目录 `evidence/six-runtime-fix-bndvg4p7/`，含导出/安装/执行收据、原始结果及stderr；公开JSON没有本机路径。驱动已移除临时输入/HOME，结束无遗留研究进程；私有无源码venv保留供独立核对。首轮CLI拒绝与51/716旧清单仍在原证据，不被新绿结果覆盖。

本增量仅改：`python/pyproject.toml`、`python/uv.lock`、`scripts/test-ci-artifacts.ts`、英中README、原Design和本报告。新的正式CI产物须由协调者从最终检出重新生成；本次没有覆盖历史清单或归档。
