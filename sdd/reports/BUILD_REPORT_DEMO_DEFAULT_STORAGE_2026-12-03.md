# Demo 默认文件隔离：实现与可复跑回执

2026-12-03（Asia/Singapore）。冻结反例见 [原七场景审查](DEMO_PROFILE_DEFAULTS_REVIEW_2026-12-03.md)，设计见 [默认存储与旧源边界](../features/DESIGN_DEMO_DEFAULT_STORAGE.md)。协调者授权的源修复；独立复核、归档与安装由其他执行者承担。

## 修复范围

Demo 新默认 `bybit-quant/demo/{credentials,state}.json` 与 `BYBIT_DEMO_API_KEY/SECRET`；无凭证正常 Host 注册。Testnet正常仍是root与原变量；root已有明确其他环境归属或已建立独立Testnet目标时，用 `testnet/`。Mainnet原 `live/` 不变。显式文件/变量优先，foreign marker仍拒绝。

只读旧源按各文件自身的明确归属使用。root `credentials.env=demo` 只证明凭证，不能证明相邻 state；unknown notes/fixture_environment从不参与选择。状态自己的 env/environment 任一非空未知或相互矛盾，就不自动复用；显式选择该冲突文件时拒绝且不rename为corrupt。未标记历史保留为独立本机模拟账簿，包内中英README均给出绝对 `stateFile` 示例及 `quant_paper action:status` 入口，明确显式路径仍按原规则可写，不冒称 Demo 真实成交。

有明确归属的旧源加载时不复制、不移动、不写；state首个实际 mutation 使用已有原子保存写入新环境目标，原件保留供回退。新目标一旦存在即权威，空pair也不复活旧凭证。混合root（Demo state + Testnet cred，及反向）分别保留可证明的只读fallback，不因共同目标目录选择丢掉另一文件的合法连接/历史。

`environment-storage.ts`封装路径/来源决策；host-config与store只接所需结果。BybitOAuth兼容CLI和credentials CLI共享默认目录，凭证状态和写目标与Host一致；OAuth原foreign marker写前保护保留。凭证CLI新增显式 `--env`、默认仍Testnet，写入标记该次明确环境，不把旧未知文件自动划给Demo。没有批量迁移、用户文件覆盖或新交易授权。

## 文件与冻结

应用源码：`src/lib/environment-storage.ts`、`host-config.ts`、`state.ts`、`bybit-oauth.ts`、`src/host-runtime.ts`的必要接线；CLI `scripts/credentials.ts`；包内双语README新末节。`test/demo-profile-defaults.ts`是正常apply入口回归；TS同事已挂入test:unit。手写文件均≤500行，host-runtime为496行。

局部复杂度9/10：环境目录和归属规则集中在一个模块，state只负责归属拒绝与原子copy-on-write；无拷贝迁移状态机。常规多进程store写入语义沿用原实现，没有宣称新增事务锁。并发只读加载及原件/新完整目标分别验证。

联合plugin build由TS同事执行exit0；本实现者随后只读运行dist，未清理或重建。最后一个进tgz脚本变化是 `scripts/bundle-operator-smoke.ts` 的旧期望修正及同簇隔离检查，完成后再次向协调者通知全源冻结；具体冻结时间和文件摘要见机器回执。

## 验证命令与结果

仓库根执行：

```sh
node apps/dsh-plugin/test/demo-profile-defaults.ts
(cd apps/dsh-plugin && node test/demo-profile-defaults.ts)
node apps/dsh-plugin/test/oauth.ts
node apps/dsh-plugin/test/backup.ts
pnpm exec tsc --noEmit -p apps/dsh-plugin/tsconfig.json
pnpm exec tsc --noEmit -p apps/dsh-plugin/tsconfig.tests.json
```

退出均0。defaults **8组通过，0网络请求**，涵盖fresh/原七场景、变量隔离/显式优先、只读来源/首写/重启、混合归属两方向、目标优先、冲突未知marker、foreign显式文件及refresh重验。通过真实Host `apply` 注册、health路由和 `quant_paper status` 的余额断言验证默认行为；直接store断言同时核对原件字节及unknown字段保留。OAuth **9项通过，0真实外部请求**；backup通过原件备份、v1恢复、坏内容拒绝、失败重试/并发写入检查。

对应源与测试 `pnpm exec oxlint` 退出0无输出；`git diff --check` 退出0。`oxfmt`已处理修改文件。没有读取真实 DSH_HOME、凭证服务或真实环境变量值；仅保存/恢复列出的环境变量，不输出值。

### 安装脚本旧期望

TS同事第一次 bundle:check exit1：旧smoke只期待 `{apiKey,apiSecret}`，实际credentials CLI现在显式标记 `env:testnet`。旧日志保留在协调者临时证据 `T/demo-bundle-check-final.log`；其中仅有临时随机合成值，报告不转载。修正该期望，并新增实际包脚本Demo写入/状态/clear、Testnet原文件字节不变检查；同脚本backup其它写入仍保留原验证。

局部真实执行以下入口exit0，输出 `operator CLI smoke: pass; synthetic files only`。没有重建dist：

```sh
node --input-type=module -e 'import {mkdtempSync,rmSync} from "node:fs";import{tmpdir}from"node:os";import{join,resolve}from"node:path";import{checkInstalledCommands}from"./apps/dsh-plugin/scripts/bundle-operator-smoke.ts";const d=mkdtempSync(join(tmpdir(),"bq-operator-check-"));try{checkInstalledCommands(resolve("apps/dsh-plugin"),d);console.log("operator CLI smoke: pass; synthetic files only")}finally{rmSync(d,{recursive:true,force:true})}'
```

另一次正常app cwd的完整unit发现新夹具曾使用root相对路径，拼出重复apps/dsh-plugin并报MODULE_NOT_FOUND（测试编排缺陷）。只改两处测试CLI路径为import.meta.url绝对定位，应用cwd单独重跑8组exit0；产品/进tgz脚本/dist未改。完整unit由TS同事继续独立重跑，不用根目录成功替代该门。

协调者之后的最终打包和 bundle:check 尚须独立执行；局部入口不会冒充最终tgz实物验收。另一执行者遭遇dist清理并发时的unit失败保留为编排失败，需稳定构建后重跑，不作为通过。

## 未完成与边界

最终归档/SHA/官方安装、完整工程门及独立defaults重放不由本回执代填。无Schema迁移，无用户文件迁移或账户操作；本次源码不在研究行为封存集合内，轻量查验v4的96项behavior_dependencies与当前完全一致，无需为本修复重跑研究经济计算。未改旧基线、历史反例或已验证归档。
