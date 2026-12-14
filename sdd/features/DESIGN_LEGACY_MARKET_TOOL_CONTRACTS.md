# §17 兼容工具真实合同

日期：2026-12-03。基线 ca7d497。实施与独立审查分开。

## Brainstorm / Define / Drift

兼容行情、交易预演、回测、纸面账、品种、观察列表、信号共七个工具仍依赖通用任意对象输出。bybit_market 的多余输入键在公开请求之后才被处理，登记 additionalProperties=false 没有确保真实入口提前拒绝。

本次只补真实 DSH 输出与输入合同。保留现有数据、默认值、合法别名、动态符号、数值 clamp、成功结果、预演和受保护结果及业务抛错，不改变权限、调度、交易或持久状态算法。未知键和错误 JSON 类型必须在任何网络、store、preview 之前拒绝，不进行强制转换。原 kind/action/strategy 的具体业务拒绝继续保留。

## Design

领域 schema 明确列出七个工具全部现有结果分支及原 invalid_arguments。对象封闭、完整列举字段，optional 与 nullable 分开。行情按 kind，预演按 action，纸盘按 status/reset/buy/sell，观察列表按 list/set/add/remove，回测保留三策略 detail，信号保留完整与不足历史 frame。市场符号、货币、历史 category 使用真实字符串领域，不硬编码个别币种或把未知历史归属改写。

仅使用官方 DSH 子集 type、oneOf、properties、required、boolean additionalProperties、items、enum、const。数值数组 tuple 的位置/长度无法用该子集精确表达，将在工具本域验证真实 tuple，不改变结果形状。没有任意 JSON 结果袋或字段删除。

共用本域 ToolSpec 装饰器：复用协调者提供的 validToolArguments，不写第二套 validator，输入拒绝先于 run。required enum 的既有 pick 拒绝保留。返回清理后的真实结果匹配领域 schema，拒绝不符合合同的输出，禁止把异常包装成成功。公共 Host/runtime 不改。

旧版纸盘已存在的可选 note/realizedPnlUsd 等字段保留，旧记录不补写或迁移。未知未来字段不能伪装成已知合同。非对象通用 invalid_arguments 由既有 Host 返回。

## File Manifest

- src/host-tools-account.ts、host-tools-trade.ts、host-tools-backtest.ts、host-tools-watchlist.ts：只接入本域合同装饰器。
- src/lib/legacy-market-tool-schema.ts、legacy-analysis-tool-schema.ts：封闭领域结果。
- src/lib/legacy-tool-contract.ts：共用输入检查、结果检查及 tuple 事实检查。
- test/legacy-market-tool-contracts.ts 与独立合成 fixture：正常 apply 注册、真实工具执行与输出 validator。
- 必要时更新现有 integration.ts 的 schema 登记断言，不改变业务断言。
- 本设计及相应 Build 报告/有限收据。

## Verify Gate

LC-01：七工具不能接受任意对象，拒绝必填丢失、错误嵌套类型/分支和额外字段。LC-02：每个输入字段错误类型、未知键、数组坏元素在任何读写/预演前拒绝，原件字节不变。LC-03：行情五分支、交易四预演/受保护分支、三策略回测、纸盘四动作、品种空/非空、观察列表全部分支、信号完整/不足/未选择均通过真实注册合同。LC-04：合法动态符号、spot/linear、可选字段缺失、nullable 及旧纸盘行被保留。LC-05：业务错误/上游失败仍拒绝，不伪造成功。

定点 Node、真实类型/lint/格式、正常构建与相关 mandatory 入口按协调窗口运行并记录实际 exit。无需账户、真实网络、数据库、模型、发单或版本修改，禁止改 package.json、host-runtime、CI。未运行的门保持待验证。
