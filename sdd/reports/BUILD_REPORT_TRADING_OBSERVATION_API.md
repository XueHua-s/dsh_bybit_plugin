# 交易观察 API 验收

2026-11-29

## 交付

Paper、Demo、Testnet 和 Mainnet 所有者支持统一的账户、持仓、订单与连接状态查询。Paper、Testnet、Mainnet 提供统一风控查询。Demo 的原有观察服务没有风控投影。观察 API 与原查询共享鉴权和可信账簿，沿用各自新鲜度和保护规则。

`GET /api/v1/events` 返回最多 64 条已提交事件。订阅发送初始状态、状态变更和新入账的交易事件。按会话游标消费，支持从 `0` 回放和用 `Last-Event-ID` 续读。连接限时 35 秒，每个所有者最多两条并发流。Paper 事件使用命令日志，交易所事件使用从已提交私有流日志投影的订单和成交。余额、未结订单和持仓以独立快照为准。

OpenAPI 输出四个所有者的合约，TypeScript 使用生成类型、JSON Schema 校验、私有观察能力和会话匹配。读取使用现有数据库表，无 Alembic 结构变更。

独立行情服务提供 `/api/v1/instruments` 和 `/api/v1/strategies`。品种目录使用公开 Testnet 数据，支持 Spot 和 USDT 永续，按规范化品种名有序分页。策略目录复用研究注册表。

研究服务的 `POST /api/v1/backtests` 持久化完整比较并返回内容摘要。`GET /api/v1/backtests/{id}` 取回该版比较，`GET /api/v1/performance` 返回当前配置下已测的分策略绩效。Mainnet 的 `POST /api/v1/trading/authorize-live` 使用现有控制 Socket 和预览确认流程，重复提交同一确认返回同一授权回执。

## 命令记录

| 命令 | 退出码 | 验收结果 |
| --- | --- | --- |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm exec nx run quant-engine:openapi` 后 `pnpm run sdk:generate` | 0 / 0 | 重新生成规范和 TypeScript。对比四份所有者合约，共用 DTO 的定义一致，事件接口声明 Bearer 和 SSE。 |
| `uv run --project python --locked pytest -q`，选择 `test_trading_read_api`、Testnet 状态、Demo 所有者和 Mainnet 所有者进程用例 | 0 | 9 项通过，1 项 PostgreSQL 用例在默认运行中跳过。覆盖 Paper 填单后重启、三个原生所有者的受保护读接口，以及 TCP 上新入账事件和断线恢复。 |
| 本机一次性 `postgres:17-bookworm`，启用 `BYBIT_TEST_POSTGRES_URL` 和 `BYBIT_QUANT_TESTNET_HOST_PROBE=1`，用锁定的 Psycopg 3.3.8 执行 `python -m pytest -q python/apps/quant-engine/tests/test_trading_read_api.py -k postgres` | 0 | PostgreSQL 实际读写与 SSE 重连 1 项通过。真实 Node 客户端通过该本机 HTTP 服务验证全部统一快照和事件序号。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` 第一轮 | 1 | 关闭客户端时，SDK 的读取和流取消竞速，可能先观察到正常结束。读取完成时重查取消信号后重跑。 |
| 同一命令复跑交易观察基线 | 0 | 990 项 Python 测试通过，44 项 PostgreSQL 用例由隔离 PostgreSQL 门运行。后续目录、回测和 Mainnet 路径使用最终候选复验。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` 最终候选 | 0 | 993 项 Python 测试通过，45 项 PostgreSQL 用例另跑。Bundle、TypeScript、Ruff、Pyright、生成合约、含真实本机 HTTP 的 SDK 测试、凭据扫描与依赖审计通过。npm 与 Python 审计未报告已知漏洞。 |
| `DSH_BIN=… pnpm --dir apps/dsh-plugin run bundle:lifecycle` | 0 | DSH 0.2.2-rc.5 在临时 Profile 中完成 1.4.6 安装、1.4.7 升级、坏 1.4.8 拒绝和回滚、降级与卸载。测试凭据、状态和托管 OAuth 授权按哈希保留。 |
| `pnpm run sbom` 和 `pnpm exec nx run quant-data:sbom --skip-nx-cache` | 0 / 0 | 重新生成 npm 和 Python 的 CycloneDX SBOM。 |
| `uv run --project python --locked python` 运行临时市场进程，用 Unix broker 和编译后的 SDK 读取 Bybit 公共 Testnet | 1 / 1 / 0 | 两次探测脚本先后因空迁移库及非规范的 broker 握手被拒绝。使用既有迁移初始化和 `read_local_capability` 后，SDK 读完 783 个现货和 827 个 USDT 永续，分别为 8 页和 9 页。策略目录两路径一致，匿名查询被拒绝。 |
| `uv run --project python --locked pytest -q`，选择持久化回测、市场服务、研究历史和品种目录测试 | 0 | 19 项通过，4 项 PostgreSQL 用例由隔离 PostgreSQL 门运行。 |
| `pnpm --dir packages/ts/quant-api-client exec vitest run` | 0 | 42 项通过。覆盖账户范围、失效游标、丢弃异常响应、流关闭、品种分页与比较 ID。 |
| `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_bybit_mainnet_control_process.py` | 0 | 1 项通过，2 项 PostgreSQL 用例由隔离 PostgreSQL 门运行。授权路径拒绝无凭据、观察凭据、订单凭据、浏览器跨源及无预览请求；撤销后旧回执不能重新授予。使用模拟 Mainnet。 |
| `UV_OFFLINE=1 uv build python --all-packages --wheel --out-dir …` | 0 | 六个 Python 工作区项目构建为 wheel。检查发行文件包含新增引擎路由和账本读取模块。 |
| `uv pip install --target … --offline --no-index --no-deps` 后以隔离目录中的 wheel 调用 `quant-engine-openapi --check` | 1 / 0 | 探测首次将 macOS `/tmp` 入口与解析后的目录直接比较，修正路径比较后，通过已安装 wheel 的五份合约核验。 |
| 从 `.github/workflows/ci.yml` 读取 37 个 PostgreSQL 选择器，在一次性 PostgreSQL 17 容器中执行 `python -m pytest -q` | 0 | 45 项全部通过，包含新增 SSE 续读和回测比较恢复测试。容器已清理。 |
| `git ls-remote --exit-code origin refs/heads/codex/bybit-ai-quant-sdd` 与 `git diff --check` | 0 / 0 | 本机提交与远端分支均为 `5253775`。工作区候选继续等待完整目标验收。 |
| `GIT_TERMINAL_PROMPT=0 git fetch --quiet origin codex/bybit-ai-quant-sdd` 后 `git rev-list --left-right --count HEAD...origin/codex/bybit-ai-quant-sdd` | 0 / 0 | 本机和远端分支均无额外提交。远端成功的 CI 对应基线 `5253775`。 |
| `dsh plugin --profile desktop list` | 0 | 桌面 Profile 使用已正式安装的 Bundle 1.4.6。本次候选在隔离 Profile 验证。 |

## 原始要求差异

在五份已生成规范中，原始 §16 的 21 条指定方法与路径共有 16 条精确匹配。尚需验收的统一路径是 `GET /api/v1/agents/status`、`GET /api/v1/decisions`、`POST /api/v1/bybit/connect`、`POST /api/v1/strategies/select` 和 `POST /api/v1/strategies/activate`。后续需核对 DSH 的 Agent 状态、Bybit OAuth 与策略审批的责任边界。现有专用入口见主验收记录。

Agent 状态可复用 DSH Host 的调度器状态，决策需从已提交研究或执行证据投影。Bybit 连接由 DSH 托管授权服务承载。策略选择产生研究建议，激活须走独立批准和所有者风控。全仓源码行数预检还识别出既有的 `reconciliation_store.py` 有 513 行。

交易观察端到端测试使用合成执行与持久化测试数据。真实 Testnet 签名订单仍取决于账户权限、IP 绑定与预检读取到的可用资金。 [主验收记录](../reviews/FINAL_ACCEPTANCE_AUDIT.md)
