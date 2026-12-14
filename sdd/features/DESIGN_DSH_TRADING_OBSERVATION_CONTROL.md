# DSH 交易观察与模拟盘控制

## 需求差异

§17 要求组合、持仓、订单、启动模拟、停止交易、启用实盘、紧急停止及严格权限契约。现有 Testnet 观察只读健康状态和单笔命令，模拟盘状态不携带持仓或完整订单。旧模拟盘入口由本机 Owner 能力控制。当前代码没有 Mainnet 原生执行所有者。

## 快照与控制

- `quant_get_portfolio`、`quant_get_positions`、`quant_get_orders` 显式指定 `internal_paper` 或 `testnet`。三个工具基于同一套账簿结构并返回观察时间、账户世代和适用的对账版本。Testnet 读取经过认证的所有者对账切片并检查世代、时效和私有流。数据不可用时返回固定失败码，各工具不跨环境回退。
- 模拟盘从现有序列化所有者读取持久化余额、持仓和挂单预留，运行时行情有效且持仓与 OMS 相符时附带原生估值。停机后的持仓与未完成预留仍可作为持久化事实观察。缺少原生估值时，估值字段为 null。
- `quant_start_paper_trading`、`quant_stop_trading`、`quant_emergency_stop` 本阶段接入独立内部模拟盘。DSH 使用真实工具调用的 agent、callId 与 signal 向官方 `ctx.approval` 申请单次动作，账户服务继续要求自己的控制能力。审批缺失、拒绝、取消和错误均终止派发。
- 紧急停止走专用模拟盘端点，在所有者锁下封闭接收、尝试取消已跟踪订单并终止原生进程，用独立原因保留持久保护记录。成功停止不意味着头寸已平仓。超时或运输异常时查询状态，不能推断动作未发生并自动重发。
- 本增量保留原生 Testnet 运营员命令与旧模拟工具契约。Testnet 模型侧停止由独立设计覆盖。独立 Mainnet 权限栅和 `quant_enable_live_trading` 的正式启用流程仍待实现和验证。[Testnet 停止审批](DESIGN_DSH_TESTNET_STOP_APPROVAL.md)

## 实现清单

| 层 | 文件 |
| --- | --- |
| Python 所有者 | `trading_observation.py`、`paper_admission.py`、`paper_api.py`、`bybit_status_api.py`、`bybit_status_server.py` |
| SDK | 内部模拟盘与 Testnet OpenAPI、生成 DTO、`paper.ts`、`testnet.ts`、`validation.ts` |
| Host | `host-tools-trading.ts`、`host-runtime.ts`、`engine-paper.ts`、`engine-testnet.ts`、Bundle 探针 |
| 验证 | 真实内部模拟原生进程、带签名模拟响应的 Testnet 对账进程、DSH 审批边界与临时 Profile 安装 |
| 文档 | 中英文 README、风险管理 Skill 和可审计 Build Report |

[DSH 0.2.2-rc.5 审批机制](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.2-rc.5/docs/subsystems/approval.md)
