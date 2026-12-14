# 常驻定期复核的进程验收

2026-11-29。定期研究进程的可选状态目录记录当前阶段、进程身份、RSS 和累计 CPU 时间。CLI 分别读取持久账簿的到期积压和当前进程观测。失败、退出和已过期的观测各有可检查的状态。签名反馈仍使用 Testnet 所有者的私有观察套接字。 [需求](../features/DEFINE_RESEARCH_WATCH_SERVICE.md) · [设计](../features/DESIGN_RESEARCH_WATCH_SERVICE.md) · [运维手册](../../docs/runbooks/strategy-research-approval.md#supervise-the-scheduled-worker)

首次公网试验读取行情成功，但旧模型的 `feature_code_sha256` 与本轮安装版不同，原有范围校验拒绝复核。当前版本的状态会直接显示这种不兼容，启动也会在读取行情前拒绝。使用同一份已封存的公共训练数据，在锁定环境及断网只读 Linux 容器中重新执行同一研究，输出逐字节一致。以新报告登记匹配版本，并保留原版本。训练报告字节摘要为 `7454c053a2a950bd3d93a82e1f8a161eab623894369059ad388ac4185978d2bd`。

安装版 LaunchAgent 使用独立的 SQLite 研究库和公开 BTCUSDT Testnet。前两轮提交后，用 `launchctl kill SIGKILL` 终止该临时进程。LaunchAgent 自动启动新的进程，恢复了原计划和下个窗口位置。第三个窗口在 07:00:05 UTC 自然到期，替代进程使用新收盘的行情完成提交。三个窗口各保留一份记录。`launchctl bootout` 后状态为 `stopped`，策略审批和订单数均为零。窗口时间均为 UTC。

| 复核结束时间 | 证据 SHA-256 |
| --- | --- |
| 2026-11-29 01:00 | `d4365823e9532bd36f053723550b784de5c48fedcbf02300c78d530a411d9a57` |
| 2026-11-29 02:00 | `f52d01afb23960c74bd59a3b444f808b47da5f9205b3d0230a4263c9173679e8` |
| 2026-11-29 03:00 | `7a7b155cb1d42211482a5c595507380f547d614e671bcf096460463a0ab21245` |

| 操作 | 退出码 | 证据 |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q` 选择调度、观察反馈和状态涉及的三份用例，排除 PostgreSQL | 0 | 8 项通过。真实子进程通过私有套接字读模拟签名账簿，覆盖观察端失联重试、拒绝重复进程、强杀后识别失效、顺序恢复、签名反馈结论及正常退出。另覆盖积压计数、版本不兼容、状态写入恢复和机密异常文本排除。 |
| `uv export --project python --locked --offline --no-dev --no-emit-workspace`、`uv build --project python --all-packages --wheel --offline`、`docker run --network none --read-only --user 65534:65534`、宿主 `model-study` 和 `cmp` | 0 / 0 / 0 / 0 / 0 | 隔离容器使用锁文件和六个工作区 wheel。第一次宿主临时目录绑定被 Colima 拒绝，退出 1。使用封存输入构建新的镜像层后，容器和宿主的报告字节一致。容器标识摘要为 `1c57946b05bb7aec8b7fad266842324f23827e1f7b1d1d584eb2ecd0ad68f051`。 |
| `uv sync --project python --locked --offline --all-packages --no-editable --no-dev`，通过 `model-record` 将匹配版本登记到隔离研究库 | 0 / 0 | 新版本和旧版本同时保留。登记后的首次检查使用了错误的数据库列名，调整验收探针后确认两份记录均在。 |
| 在断网只读容器用归档 wheel、原研究库副本和原窗口输入运行 `model-review` | 0 | 匹配原定期复核实现后，旧模型复跑得到原证据 `d1349ef4ccb92a85587a5fe16a0c8c59190082815c8222e36ebecf80a13deddf`。首次误用冻结研究阶段的 wheel，复核源码摘要和证据不同。 |
| `plutil -lint`、`launchctl bootstrap`、`launchctl kill SIGKILL`、`launchctl print` 与 `model-schedule --status` | 0 | 安装版子进程使用正式 macOS 监督入口，双窗写入后替换 PID，从相同账簿继续。 |
| 观察下一窗自然到期，并执行 `launchctl bootout` | 0 | 替代进程提交第三窗后正常退出，未再启动。 |
| `upgrade_sqlite` 备份、`restore_sqlite`、`model-schedule --input-at` 与安装版和断网容器的 `model-review` | 0 | 恢复全部三个窗口。第三窗输入摘要为 `780ff4980eba5b9d25c801f92791eeb4022ae3ae2414d42fdbcfc349d2f30f60`，两处复跑均得到第三窗同一证据摘要。 |
| `uv sync --project python --locked --offline --all-packages --all-groups --no-editable` 和安装版的常驻进程用例 | 0 / 0 | 四个相关模块从安装版 wheel 导入，4 项默认进程和边界用例通过。 |
| 隔离 PostgreSQL 17 执行 CI 的 43 个选择器并启用编译 DSH Host 探针 | 0 | 52 项通过，包含常驻复核的签名反馈、进程替换和幂等发布。 |
| `UV_OFFLINE=1 NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check` | 0 | 1,034 项默认 Python 测试通过。52 项 opt-in PostgreSQL 测试由独立容器覆盖。Bundle、SDK、OpenAPI、静态检查和依赖审计通过。Python 测试输出 893 条依赖弃用警告。 |
| `pnpm --dir apps/dsh-plugin run bundle:lifecycle`、`pnpm --dir apps/dsh-plugin pack`、`check-bundle.ts --archive` 及解包扫描 | 0 | 官方管理器在隔离 Profile 验证安装、升级、失败恢复、降级、卸载及合成用户状态保留。候选归档 SHA-256 为 `86eb27169e83a52240bb13dcfbeb53f595ad3301ef840ed3dc2e54bd7bcd83f7`。 |
| `pnpm run sbom`、`pnpm exec nx run quant-data:sbom --skip-nx-cache`、`uv lock --project python --check --offline`、`git diff --check` 及源码行数校验 | 0 | npm 和 Python 分别生成 234 和 107 个组件的 CycloneDX 清单，锁定 Python 工作区含 109 个包。检查 701 个产品源码和测试文件，最长 500 行。 |
| `gitleaks git` 与 `gitleaks dir`，均启用 `--redact=100 --no-banner --ignore-gitleaks-allow` | 0 / 0 | 扫描 37 个提交及约 89.16 MB 工作区文件，均无发现。 |

启用签名反馈的进程验收使用模拟签名账簿。此前实际 OAuth 子账户的账户预检仍需满足 IP 白名单、权限和可用保证金要求。现有桌面部署和真实交易验收通过独立的入口处理。 [账户预检](BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)
