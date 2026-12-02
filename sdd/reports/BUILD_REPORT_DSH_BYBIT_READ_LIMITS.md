# DSH Host Bybit 读取限流验收

原始需求 §11 和 §21 要求处理并测试交易所限流。DSH Host 直接读行情、账户与订单时，按 Bybit API 域名共享 HTTP 429、V5 429 和已确认的 HTTP 403 频率封禁。V5 10006 使用本次读取的域名、路由和凭证绑定。403 频率封禁冷却至少十分钟。`Retry-After` 和 Bybit 重置时间转换为单调时钟上的截止时间。冷却到期后，由下一次调用发起读取。 [设计](../features/DESIGN_OPERATOR_TELEMETRY.md#dsh-host-bybit-reads) · [Bybit 限流文档](https://bybit-exchange.github.io/docs/v5/rate-limit) · [Bybit 错误码](https://bybit-exchange.github.io/docs/v5/error)

注册工具分别返回 `rate_limited` 和 `cooldown`，并报告 `retryAfterMs`。Host 健康接口 `runtime.bybitReadLimits` 分开统计交易所限流和本地冷却。HTTP 请求及延迟指标只记录实际发出的请求。限流正文和原始响应头留在传输层。 [英文说明](../../README.md) · [中文说明](../../README.zh-CN.md)

## 验证

| 命令 | 退出码 | 实测结果 |
| --- | ---: | --- |
| `pnpm --dir apps/dsh-plugin run build` | 0 | 生成 Host、Client 和声明文件。 |
| `node apps/dsh-plugin/test/bybit-read-limits.ts` | 0 | 编译 Host 的公开和签名工具在 429 后共用冷却。模拟跨域名隔离、403 十分钟、10006 路由隔离、凭证轮换与在途响应、HTTP 日期解析、时间跳变、取消、计数与恢复。 |
| `node --input-type=module`，编译客户端和本机 `node:http` 流式响应夹具 | 0 | 客户端从真实 loopback HTTP 套接字读取分块 403，在响应结束前检测到限流并关闭正文流。第二个客户端读取另一条路径时得到 `cooldown`，服务端合计只收到一次请求。 |
| `node apps/dsh-plugin/test/bybit-read-tools.ts` 与 `node apps/dsh-plugin/test/bybit-account-boundary.ts` | 0 / 0 | 原有工具路由、响应结构、行情质量和签名账户的隐私边界校验通过。 |
| `pnpm --dir apps/dsh-plugin run typecheck` 与 `pnpm --dir apps/dsh-plugin run typecheck:tests` | 0 / 0 | 产品和测试严格类型检查通过。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 1 / 0 | DSH 0.2.2-rc.5 初次拒绝 Tool 输出 schema 的 `minimum` 和 `maximum`。改用官方子集支持的整数声明后，在临时 SDK Profile 验证安装、升级、失败回滚、降级和卸载。归档版 Host 在两次读取工具调用中只发出一次模拟 HTTP 请求，第二次返回冷却。保留了模拟用户状态文件和托管 OAuth 记录。 |
| `pnpm --dir apps/dsh-plugin pack`、`bundle:check --archive`、`gitleaks dir --redact=100 --no-banner --ignore-gitleaks-allow <归档解包目录>` | 0 / 0 / 0 | 验证归档的 Bundle 声明、Cordis Patch、Host 和 Client 入口。约 4.63 MB 的解包扫描无凭证发现。1.4.6 候选归档 SHA-256 为 `026d5f7285a7372ef5539704d837012bd69b7828122eefa78a1e4b1264e31903`。 |
| `pnpm run sbom` 与 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 使用锁定环境重新生成 234 个 npm 组件和 252 个 Python 组件的清单。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 项目构建、格式与类型检查、OpenAPI、SDK、凭证扫描、依赖漏洞审计与进程回归通过。Python 回归 1,043 项通过、57 项跳过，输出 941 条警告，包括已有的 Pandas API 弃用提示。 |

## 待验收

本次交易所响应和凭证均来自模拟夹具。最近一次真实签名预检因 IP 绑定、权限范围和无正可用保证金而拒绝提交订单。正式 Testnet 成交与成交后签名对账仍待账户准入，之后才能提交及推送。完整前向研究样本等待 2026-12-04 17:00 UTC 收盘。 [最近签名预检](BUILD_REPORT_BYBIT_READ_LIMITS.md) · [研究样本](BUILD_REPORT_RESEARCH_FROZEN_COHORT.md)
