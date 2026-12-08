# 跨语言交易观察接口验收

- `GET /api/v1/bybit/status`、`/account`、`/positions`、`/orders` 和 `/events` 在各所有者的观察入口使用现有 Bearer 与本地边界认证。
- 快照必须包含环境、会话、代次和数据时间。不可用和不完整状态必须忠实于对应所有者的账簿。
- `GET /api/v1/events` 默认返回有界 JSON 事件页。使用 `Accept: text/event-stream` 时，订阅状态与已提交的交易事件。断线后可通过 `Last-Event-ID` 恢复。连接和每页都有资源上限。
- 接口只公开结构化、最小化的事件字段。跨会话游标或恢复备份后失效的游标返回固定错误。观察权限不能控制交易。
- FastAPI 导出 OpenAPI，TypeScript 调用方以生成的契约读数据并检查会话和环境。
- 市场进程的 `GET /api/v1/instruments` 使用现有观察认证并返回交易所发布的现货和 USDT 永续目录。客户端可以分批发现品种，且分页过程中目录变更时收到明确冲突。研究进程的同源 `GET /api/v1/strategies` 返回现有研究目录，并保留兼容路径。
- `POST /api/v1/backtests` 使用已配置的数据集与原生回放，成功后返回持久化的完整比较 ID。相同证据生成相同 ID。`GET /api/v1/backtests/{id}` 读取该次比较，在进程重启后可用。`GET /api/v1/performance` 根据配置的数据集和策略版本返回已测研究绩效。
- Mainnet 的 `POST /api/v1/trading/authorize-live` 复用单独的控制凭据、已准备的操作员确认和一次性授权。观察凭据、订单凭据、未准备的请求和已撤销的授权均须拒绝。

范围追踪见构建报告。策略、研究、OAuth 写入口及实盘授权走各自已有的权限边界。
