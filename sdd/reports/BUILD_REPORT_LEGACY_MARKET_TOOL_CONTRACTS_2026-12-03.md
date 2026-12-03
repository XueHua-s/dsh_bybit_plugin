# §17 七个兼容工具的真实合同

日期 2026-12-03，基线 ca7d497。按 [设计](../features/DESIGN_LEGACY_MARKET_TOOL_CONTRACTS.md) 实施，实施与独立审查分开。

## Drift 与实现

先验正常 apply 注册的 bybit_market 仍声明任意对象输出。带未知 extra 键调用 ticker，真实 Host 对合成 transport 发起一次 GET 并返回 ticker。先验断言“未知键必须在读取前拒绝”退出 1，有限事实为 genericSchema=true、unknownKeyReadCount=1、returnedTicker=true。

四份注册器只接入本域构造器，覆盖 bybit_market、bybit_trade、quant_backtest、quant_paper、bybit_instruments、quant_watchlist、quant_signals。构造器以工具名附加完整封闭输出，不接受调用者另传 outputSchema，入参为 Omit<ToolSpec,'outputSchema'>，返回完整 ToolSpec。

输入使用共享 validToolArguments，既不转换类型、丢键，也不注入默认值。未知键或错误类型在原 run 及所有请求、预演、状态读取/修改前拒绝。原 required enum 的 pick 抛错继续保留，例如 kind must be one of。非对象输入由原 Host 返回 invalid_arguments，七份输出均包含该分支。既有业务异常和读取失败继续抛错，不包装为成功。

领域 schema 逐一覆盖现有返回，包含五类行情、三种回测 detail、四种交易预演及受保护结果、四种纸盘动作、品种空/非空、观察列表分支和正常/不足历史/未选择的信号。合法动态符号、货币、旧纸盘 category、可选和 nullable 字段按真实领域处理，收益及回撤数值不因正负被过滤。

输出只使用 type、oneOf、properties、required、boolean additionalProperties、items、enum、const。封闭所有对象，保留原字段与清理规则。构造器对清理后的真实结果作合同检查。官方子集无法表达行情 tuple 的位置和长度，本域另外核验 candle 六元素和盘口二元素，结果形状不变。

旧纸盘的已知字段保留，可省略 note 等旧字段，读取不迁移或改写。未知未来 trade 行字段不能当作已知合同，会拒绝输出，不能通过删除字段或任意 JSON 兜底伪造兼容。状态本身未修改。

## 真实验证

| 命令 / 条件 | Exit | 结果 |
| --- | ---: | --- |
| 原 apply + 匿名合成公开 transport 的先验反例 | 1 | 多余键确实导致一次读取 |
| 协调者正常联合构建 | 0 | 收到构建完成与 dist 稳定信号后执行本域回归，本实现未清理 dist |
| `node apps/dsh-plugin/test/legacy-market-tool-contracts.ts` | 0 | 最终 109 个真实入口案例，1,589 个缺字段/错误嵌套类型/额外字段反例均拒绝，七份封闭 schema |
| `node apps/dsh-plugin/test/bybit-read-tools.ts` | 0 | 既有兼容账户/只读工具及市场分析回归 |
| `node apps/dsh-plugin/test/trade-cutover.ts` | 0 | 既有交易预演及拒绝合同 |
| `node apps/dsh-plugin/test/signals.ts` | 0 | 原信号算法回归 |
| `node apps/dsh-plugin/test/ai-universe.ts` | 0 | 原动态候选逻辑回归 |
| 产品 `tsc --noEmit`，首次 tests tsc | 各 0 | 初次领域源码/回归类型通过 |
| 后续整包 tests tsc | 2 | 并行实现中的 repository-source-locator / repository-locator 类型错误，已告知协调者，未越界修正 |
| 定点 oxlint、oxfmt | 各 0 | 本域九个源码/测试文件 lint 零警告，integration 原有 reverse 警告不属于本次改动 |
| 本域 13 份交付文件 `gitleaks dir --redact`、`git diff --check` | 各 0 | 零发现 |

109 案例从正常 apply 的真实注册器执行，通过独立 AJV 编译其登记输出。每个输入字段都作错误类型反例，另验证未知键、坏数组元素、非对象形状，要求请求数、凭据读取数及原状态字节均不变。缺省行情派生字段、spot/linear、1000PEPEUSDT、AAPLUSDT、ETHUSDC、空 K 线/资金费率、旧纸盘缺 note、三策略、观察列表全部分支、短历史和读取失败均有实际路径。

Testnet 四个 action 的 dryRun:false 仍返回 execution_authority_unavailable，且零请求、零凭据读取。Demo/Mainnet 的独立合成 Host 注册得到相同保护结果并保留真实 env，零请求、零凭据读取。所有 transport 被本地合成函数接管并断言只有 GET，未联网、未操作真实账户或发单。

integration.ts 只将旧的按工具名假定 object/固定 oneOf 长度的登记断言改为非空、封闭 object 分支检查，并支持嵌套 oneOf，业务断言未改。它的原完整脚本使用公开网络，本轮未运行，不冒称通过。

## 交付与未完成项

本域产品文件为三份 lib/legacy-* 模块与四份 host-tools 注册器。回归为 legacy-market-tool-contracts.ts、legacy-market-tool-fixture.ts，另更新 integration.ts 登记断言。所有手写文件不超过 500 行。协调者已将回归入口挂入 mandatory unit，本实现未修改 package.json、host-runtime、CI、版本、权限、模型或交易逻辑。

最后一次构造器 Omit 类型约束随共享 ToolSpec 必填 outputSchema 收尾，属于类型层改动。最终联合构建、109 项最终整包重跑、完整门、独立官方 DSH 验证及归档由协调者执行和单独记录，不能由此前绿色推定。有限收据见 [legacy-market-tool-contracts-2026-12-03.json](evidence/legacy-market-tool-contracts-2026-12-03.json)，原反例、各次类型失败与本域原日志保留在隔离私有证据目录。无提交或推送。
