# OpenTelemetry 运维指标

原始需求 §20 要求可观测性。当前公共行情服务的 `/api/v1/health` 与原生所有者的结构化状态分别包含实测值，但缺少 OpenTelemetry 导出。公共服务的 `execution.unknown` 准确反映其职责，仍由各交易所有者提供交易侧指标。

- Python 启动器接受可选 `--telemetry-port`，向 `127.0.0.1:<port>/v1/metrics` 发送标准 OTLP/HTTP Protobuf。依赖 OpenTelemetry SDK 和官方编码器。启动 OpenAPI 生成或省略参数不会创建导出线程或发送请求。
- 行情服务按固定周期采集原有健康状态，记录积压、消费、重连、最新行情的最大延迟、进程资源及就绪状态。Testnet 和 Mainnet 原生所有者直接投影已有结构化状态，包含队列、保护、对账、重连及原生订单接受延迟。内部模拟盘使用其只读状态采样，发布实际订单观测延迟。队列和时延证据缺失时省略对应值。
- HTTP 直方图记录真实耗时。ASGI 指标按固定 `success`、`client_error`、`server_error` 桶分类。交易所读取指标按传输完成或失败分类，不把成功收取的业务拒绝响应当作订单成交证据。
- 导出模块只暴露固定指标投影、HTTP 耗时记录及生命周期，避免把业务字典和 SDK 类型扩散到各所有者。指标名和维度均为固定集。仅从观测数据提取有限数字和布尔量，不导出 URL、交易品种、身份、正文、标头或凭证。进程和实例标识用于区分独立所有者的时间序列。
- 显式本机端口避免从通用环境变量继承代理、远程端点或认证配置。导出在线程中进行，使用短连接和有限超时。导出故障用固定结构化事件记录，交易和行情读取照常运行。关闭交易或行情进程之后结束遥测，不更改风控、授权或会话状态。
- 本阶段覆盖已实测指标的导出链路。持久化拒单率、风险事件计数和 DSH Agent 运行事件需要各自的终态统计，不能以最新若干条事件推算。

验收沿用原始 Define 的 `pnpm run verify`，并执行 Python 静态检查与定向运行测试。隔离用例通过真实 loopback HTTP 接收并解码 OTLP 负载，核对业务状态、API 耗时、未测量值、省略私密字符串、禁止重定向及关闭；另验证 OpenAPI、依赖扫描与 SBOM。

## Testnet 私有流恢复时的就绪指标

原始 §11、§20 和 AT-005 要求断线、恢复与健康状态可观测。对真实 Testnet 私有连接注入一次本机断线，编译 Host 的私有流状态与账簿可用性都按在线、离线、恢复切换。OTLP 中的 WebSocket 状态也发生切换，但三个阶段均缺少 `runtime.ready`。

Testnet 所有者复用策略观察的两项证据判定，把当前世代无积压的健康私有流与新鲜完整对账一起发布为 `ready`。OTLP 使用所在环境已经计算的观察就绪状态。Mainnet 沿用其只读状态 API 所用的 `reconciliation_fresh`。已停止、失去所有权或正在回收原生进程期间发布 `0`。交易授权由现有审批和风控检查决定，运维同时监控 `runtime.protected`。

验收核对真实 Testnet 断线前后的已认证观察 API、交易账簿和 OTLP 数值。在同一进程看到一次重连、新世代和完整签名对账后，以 SIGTERM 验证最终采样和隔离账簿仍受保护。自动化测试使用模拟交易所覆盖同一导出链路。

## Bybit REST rate limits and retry observations

The §21 rate-limit case currently records a failed signed read and keeps the
account protected. The shared Python HTTPS transport collapses the exchange
signals into ordinary errors and allows a new request during the indicated
cooldown. Preserve the documented rate-limit semantics at the read boundary.

- Observe HTTP 429 and Bybit's system-frequency response at origin scope.
  For the documented HTTP 403 frequency ban, apply a minimum 600-second
  origin cooldown. A Bybit 10006 API limit applies to the affected route
  in that client. Use valid `Retry-After` or Bybit reset timestamps, with
  a one-second floor for the rolling API limit. Convert the delay to a
  monotonic deadline.
  [Bybit rate limits](https://bybit-exchange.github.io/docs/v5/rate-limit)
  [Bybit error codes](https://bybit-exchange.github.io/docs/v5/error)
- Subsequent affected reads return a fixed local error until the deadline.
  Keep account protection and the signed reconciliation sequence in the
  existing owner. The next caller initiates recovery through its normal
  scheduled read when the deadline passes.
- Count exchange limit responses and local cooldown suppressions separately.
  Measure request latency for outbound attempts. Metrics and exceptions
  carry fixed labels without headers, response contents, or account data.
- Prove the cooldown with a deterministic HTTPS fixture and the protected
  Demo owner. Verify that the live exporter and Collector can distinguish
  the two events. Keep these deadlines in the process that observes the
  exchange responses.

## DSH Host Bybit reads

The DSH Host client treated Bybit limits as generic read failures and sent
the next request immediately. The Bundle's direct read tools needed their
own rate-limit handling for §11 and §21.

- Apply the same origin cooldown for HTTP or V5 429 and the documented
  HTTP 403 frequency ban across Host clients in one process. Scope V5
  10006 to the origin, route and active credential binding in each client.
  Capture the binding used to sign each request so rotation cannot move an
  in-flight response to a different account's cooldown.
  [Bybit rate limits](https://bybit-exchange.github.io/docs/v5/rate-limit)
  [Bybit error codes](https://bybit-exchange.github.io/docs/v5/error)
- Hold deadlines in the read transport and return a structured limit or
  cooldown result with the remaining delay. The next caller can read after
  the monotonic deadline. HTTP request and latency metrics cover outbound
  attempts. The Host health response counts observed limits and local
  suppressions separately across its market and account clients.
- Verify both on the compiled Host through the registered read tools and at
  the client boundary with simulated exchange responses. Preserve the
  ordinary authorization, cancellation, and invalid response contracts.

The 1.4.7 Bundle rehearsal exposed a fractional clock sample that could report
an extra millisecond after a limit. Keep observation and admission on the same
monotonic clock at its native precision. Round remaining time up only when
projecting the retry duration. A regression fixture checks suppression on both
sides of a fractional deadline.
