# Bybit 私有 WebSocket 握手限流和重连验收

原始需求 §11 和 §21 要求处理 Bybit 限流、断线和对账恢复。私有流原先在拒绝 HTTP 重定向时也替换了握手的 HTTP 状态。反复订阅成功后立即断开也会将退避重置到初值。现在私有流复用 REST 的 HTTP 限流判定，按交易所冷却与本机退避中较长的时间等待。订阅保持一个心跳周期才重置退避。 [设计](../features/DESIGN_TESTNET_PRIVATE_STREAM.md#websocket-upgrade-limits-and-short-lived-connections) · [运行手册](../../docs/runbooks/testnet-reconciliation-owner.md#owner-recovery-and-shutdown) · [Bybit 限流](https://bybit-exchange.github.io/docs/v5/rate-limit)

每次订阅丢失都会先推进受保护的账户世代。恢复就绪需要新世代完成正常签名对账。HTTP 升级明确限流期间，所有者报告 `private_stream_rate_limited`。关闭信号能唤醒等待中的所有者。

| 命令 | 退出码 | 实测结果 |
| --- | ---: | --- |
| `uv run --project python --locked --no-sync pytest -q --tb=short python/apps/quant-engine/tests/test_bybit_private_stream.py -k 'upgrade_honors_rate_limit or flaps_keep_exponential_backoff'` | 1 | 改动前，真实 loopback HTTP 升级的 429 和频率封禁 403 都退化为普通连接错误，已订阅的短连接未逐步退避。三项回归均复现。 |
| `uv run --project python --locked --no-sync pytest -q --tb=short`，选择私有流、Bybit REST 限流和 HTTP Provider 三个测试文件 | 0 | 35 项通过。覆盖原生 WebSocket 升级冷却、冷却后的实际订阅、等待关闭和逐步退避，也核对了此前的 REST 限流结果。 |
| `uv run --project python --locked --no-sync ruff check` 与 `ruff format --check`，选择变更范围 | 0 / 0 | 修正测试中相邻样本的迭代方式后，通过 lint 和格式检查。 |
| `uv sync --project python --locked --offline --all-packages --no-editable --no-dev`，以及隔离 Python 的导入检查 | 0 / 0 | 运行时从独立环境的 `site-packages` 导入。 |
| 隔离 wheel 环境 `python -I`，本机 HTTP 302 和普通 403 升级探针 | 0 | 302 仅请求一次固定路径，返回重定向拒绝。普通 403 保留普通拒绝分类。 |
| `uv build --project python --all-packages --wheel --offline` 和 `gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow <解包目录>` | 0 / 0 | 构建六个 wheel。引擎的私有流和执行包中 HTTP 限流模块逐字节与源文件一致。解包凭证扫描无发现。 |
| `pnpm run sbom` 与 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 锁定环境重新生成 234 个 npm 组件和 252 个 Python 组件的清单。 |
| 初次 `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 1 | Pyright 指出检测夹具的 `server.sockets` 接口是可迭代对象，改为按迭代读取实际绑定的第一个套接字。 |
| 修正后的 `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 构建、格式、类型、OpenAPI、SDK、依赖审计和凭证扫描通过。Python 1,046 项通过、57 项跳过，输出 941 条警告，包括已有的 Pandas API 弃用提示。 |

## Testnet 范围

用既有兼容 OAuth 绑定进行签名只读预检。预检用时 12.34 秒，退出 1 并返回 `ip_binding_missing` 和 `permissions_unknown_or_excessive`。仍未观察到正可用保证金。账户凭证文件前后逐字节一致。真实成交和成交后的签名对账待账户准入。

隔离 wheel 中的原生所有者使用临时 SQLite 账本连接真实 Testnet 私有流。探针在首次完整对账后中断本机套接字，并注入一次 4 秒握手冷却。下一次连接在 6.889 秒后发起。私有流和就绪状态都按 `true → false → true` 变化，签名对账修订从 1 增为 2。会话保持保护，SIGTERM 退出 0。临时账本含零条执行命令，原授权记录逐字节一致。

`python -I <只读恢复探针>` 的三次退出码为 `1 / 1 / 0`。前两次在起始观察阶段超时。第二次的结构化状态表明启动时已发生一次普通重连，随后签名对账完整。最终探针以首次就绪后的重连计数为基线，完整验证主动断线、冷却等待和恢复。
