# Final Acceptance Audit — Bybit AI Quant

## 12 月 3 日验收

主网 OAuth 通过了余额、持仓、挂单、私有 WebSocket 和交易所保证金预演。权限预检仍保护实盘下单。独立审查发现的经济准入、旧报告哈希和观测时间绑定问题均有回归证据。历史选策组合在基础成本下平均每期 −0.895%，同预算固定做多为 +1.722%。本次安装包、模型、界面和工程结果以当日验收记录为准。[12 月 3 日验收](../reports/ACCEPTANCE_2026-12-03.md)

## December 2 release status

Bundle 1.4.13 passed installed dashboard and backup recovery checks and an exact-archive upgrade, rollback and removal. Its Host successfully read the Mainnet account, positions and open orders. The native Mainnet access check denied order submission due to transfer permissions. A real fill, its reduce-only close, post-fill recovery and final repository submission remain open. The active Desktop uses the operator's customized 1.4.10 installation. [1.4.13 release evidence](../reports/BUILD_REPORT_DSH_BACKUP_1_4_13_2026-12-02.md) · [Full dashboard interactions](../reports/BUILD_REPORT_DSH_DASHBOARD_1_4_12_2026-12-02.md)

## November 17 audit baseline

The following verdict, matrix and list of remaining gates record what had been verified on November 17. Later dated entries document subsequent acceptance results.
Audited revision: `f6e519d` (`codex/bybit-ai-quant-sdd`); current worktree also contains the uncommitted runtime-checkpoint follow-up reviewed below.
Scope: independent read-only acceptance audit of the pushed HEAD and current worktree evidence. No credentials, `.env`, DSH state, provider account data, or orders were accessed. No external network calls were made by this audit.

## Verdict

**Overall: PARTIAL / NOT READY for full product acceptance or production.** The current local TS/Python verification chain passes, the workspace is Nx-discoverable with meaningful edges, and scoped migration, backup, sandbox, and market-data components exist. Several MUST criteria are only local scaffolds or fake-backed tests; official Plugin Manager upgrade/state preservation, integrated durable service recovery, verified Testnet OAuth support, and Testnet order E2E remain unproven.

The repository search did not find a separate pasted-text architecture brief file (`find . ... | rg -i 'paste|架构|architecture|brief|requirements|design'`); the audit therefore used the supplied `AGENTS.md`, `BRAINSTORM`, `DEFINE`, `DESIGN`, handoff/build/verify/lifecycle reports, READMEs, and source. No source changes were made. The worktree was already dirty at audit start; the report distinguishes recorded HEAD from observed uncommitted follow-up files.

## Acceptance matrix

| Requirement | Status | Evidence and boundary |
|---|---|---|
| Nx + pnpm topology and real task graph | **Complete for current workspace structure** | `pnpm exec nx show projects --json` → exit 0: `@bybit-quant/quant-contracts`, `@bybit-quant/dsh-plugin`, `quant-data`, `quant-engine`. `pnpm exec nx graph --file=/tmp/bybit-quant-final-audit-graph.json` → exit 0; graph edges are plugin → TS contracts (static) and engine → quant-data (implicit). Does not prove a running cross-language service contract. |
| DSH Bundle metadata, Cordis patch, Host/Client entries | **Complete for static checks** | Current Verify Gate records `pnpm run verify` exit 0 including bundle check. README documents Bundle under `apps/dsh-plugin`. Static consistency does not establish every installed DSH-version compatibility behavior. |
| Official Plugin Manager install/enable/uninstall/reinstall | **Partial** | `PLUGIN_MANAGER_LIFECYCLE_2026-11-17.md` records official UI install, enable, uninstall, reinstall and re-enable. It used the active profile; only file sizes/timestamps were compared, not content hashes. |
| Official Plugin Manager upgrade + disposable-profile state preservation | **Missing / blocked** | Lifecycle report says no disposable profile or standalone manager was available; installed version remained 1.4.5. No upgrade receipt or before/after state hashes exist. |
| Python / TypeScript boundary and package ownership | **Partial** | Nx discovers separate TS plugin/contracts and Python engine/data projects. Graph has only the two edges above; no `quant-api-client`, localhost/OpenAPI service, or TS-to-Python contract consumer exists. `quant_engine` has lifecycle/adapter modules but no running service entrypoint. This falls short of the broader DESIGN diagram. |
| Alembic migration backup and failure protection | **Partial** | `quant_data.migrations.upgrade_sqlite` requires an explicit existing SQLite file, creates verified backup/candidate, checks integrity, and atomically replaces only after success; tests cover fixture preservation, failures, concurrency and downgrade refusal. Current receipts include 9 migration tests, exit 0. SQLite only; no production/target DB migration and no PostgreSQL backup contract. |
| Backup / restore and state recovery | **Partial** | Reports record checksum restore/tamper rejection, temporary SQLite restore, and a SIGKILL/reopen rehearsal. The backup regression is wired into Nx `test:unit` and passes the root Verify Gate. Python `EngineRuntime` now has a bounded versioned checkpoint for reconnect count only; queue depth and lifecycle timestamps are fresh process state on restart. Service supervision, order-state recovery, reconciliation and automatic restart remain absent. |
| Prompt-injection and untrusted-input boundary | **Partial** | Runtime decision prose is now normalized at the boundary, persisted as bounded strings, and returned through `{ kind: "untrusted-evidence", source: "agent", trusted: false, text }`; a local injection-like fixture proves prose alone cannot alter the numerical risk gate. This is a provenance/containment boundary, not proof of arbitrary LLM immunity; no news/GitHub connector exists and the model can still misread any tool result. |
| Generated algorithm isolation | **Partial** | `lib/sandbox.ts` runs Docker with no network, read-only root, dropped caps, non-root, CPU/memory/pid/time bounds, and an immutable image digest. The working tree captures stdout/stderr into fixed-capacity byte buffers; a flood regression retains only its configured 400 KB. Full supply-chain attestation and all failure modes remain outside this local smoke. |
| Monitoring: backlog, CPU/memory, WS, API/order latency, rejects | **Partial** | TS monitor exposes these counters/gauges, and Python adapter exposes queue/reconnect/event health. Host constructs monitor with `websocketEnabled: false`; adapter is not wired into a running engine/service, so production WS state and Python metrics do not feed the Host health surface. Metrics are process-local. |
| Graceful shutdown and automatic recovery | **Partial** | Python adapter `close()` closes socket, cancels and joins its worker; Host monitor effect returns timer cleanup. The runtime checkpoint restores only the reconnect counter after a graceful stop; queue depth and lifecycle timestamps reset with the new process. No engine signal handler/supervisor, order recovery or exchange reconciliation path exists. |
| TS/Python SBOM, dependency audit, secret scan | **Complete for recorded scope; partial coverage noted** | Current `VERIFY_GATE_2026-11-17.md` records TS and Python CycloneDX generation, `pnpm security:deps`, and gitleaks worktree/history scans, all exit 0. `pip-audit --skip-editable` excludes two editable workspace packages; no current independent rerun was made in this audit. |
| English and Chinese README alignment | **Partial** | Both README files describe REST-only operation and non-production status. The working tree narrows OAuth claims: provider support and real consent/revoke lifecycle are explicitly unverified, and the user is told to inspect the agent/scopes before authorizing. |
| OAuth: real/provider-backed Testnet support | **Missing / unverified** | `BUILD_REPORT_BYBIT_OAUTH_TESTS.md` records three fake-backed local cases, exit 0, with no outbound request. Verify Gate says official Testnet OAuth support is not confirmed; client has no revoke operation and no real consent/grant evidence. |
| Testnet order end-to-end | **Missing / unverified** | Corrected network receipt is public Testnet market-data only, read-only, no credentials/account access/orders. Build report says order E2E remains blocked by account identity/equity state. Safety guards must remain enabled; no order was sent by this audit. |
| Mainnet lock and code-side guards | **Partial, local tests only** | README and source document Mainnet disabled by default plus account/equity/instrument/notional/risk gates. Reports record mock/integration guard tests, but no live Mainnet or Testnet order request was attempted, appropriately. |
| Handwritten source size / strict TS checks | **Complete for recorded checks** | Current Verify Gate records maximum handwritten source 494 lines and strict typechecks exit 0. |

## November 17 verification

| Command | Exit | Result / limits |
|---|---:|---|
| `git rev-parse HEAD` | 0 | `5571a7dab2bb81a597c4505e4ab51950b8d744df`. |
| `pnpm exec nx show projects --json && pnpm exec nx graph --file=/tmp/bybit-quant-final-audit-graph.json` | 0 | Four projects discovered; graph written to `/tmp`; two meaningful edges listed above. |
| `pnpm run verify && pnpm typecheck:tests && pnpm python:lint && pnpm python:typecheck && pnpm python:test` | 0 | Build/lint/typecheck and bundle Nx tasks reported success; build/lint/typecheck were 100% cached. Nx unit-test target ran. Test sources typechecked; Ruff/format and Pyright passed; pytest: 15 passed. |
| `pnpm --filter @bybit-quant/dsh-plugin exec node test/backup.ts` | 0 | Explicit backup/restore + tamper-refusal case passed. |
| `git diff --check` | 0 | No whitespace errors in tracked diff. The new audit report is untracked and therefore not covered by Git's tracked diff check. |

## Material drift / evidence caveats

1. The root Verify Gate includes backup restore and sandbox bounded-output regressions in the Nx `test:unit` command. The sandbox unit exercises the byte-capacity capture helper; it does not launch Docker or establish image provenance.
2. The Verify Gate and Build Report label product acceptance PARTIAL. Do not promote a local green gate into a complete platform, Plugin Manager upgrade, durable recovery, official OAuth, or order-E2E claim.
3. `sdd/reports/BUILD_EVIDENCE_REVIEW.md` and `sdd/reviews/ARCHITECTURE_REVIEW.md` are historical snapshots. The newer Verify Gate supersedes old build failures for local checks, but does not supersede open acceptance gaps.
4. The DSH lifecycle receipt concerns the active profile and did not inspect credential contents, but it records file metadata for sensitive state. This audit made no DSH UI or state access.

## Remaining gates

- Provide an isolated disposable Harness profile and prove a real version upgrade with non-secret state hashes before/after.
- Integrate the Python adapter and runtime into a managed service lifecycle; expose connected health, bounded metrics, graceful stop, process supervision, order recovery and reconciliation tests. The current checkpoint is only a health-state slice.
- Re-run the recorded sandbox digest smoke in CI/release and broaden the trust boundary review across any future news/GitHub connectors.
- Establish authoritative evidence for Bybit Testnet OAuth support and real consent/revoke lifecycle.
- Complete a Testnet order E2E only after a valid Testnet account passes identity, balance and risk checks; no bypass.
- Keep Alembic application scoped to a confirmed target with backup/rollback evidence; current evidence is temporary SQLite only.

## Post-push follow-up — backup test integration

The follow-up change wires `apps/dsh-plugin/test/backup.ts` into both the package `test:unit` script and the Nx `@bybit-quant/dsh-plugin:test:unit` target. This resolves the test-wiring finding above: root `pnpm run verify` now invokes the backup regression through Nx, rather than relying only on a separately run test.

Fresh verification for this follow-up: `pnpm run verify && pnpm typecheck:tests && pnpm python:lint && pnpm python:typecheck && pnpm python:test` → exit 0; Nx unit target passed with the backup test included, Ruff/format passed (13 files formatted), Pyright reported 0 errors, and Python tests reported 21 passed. The acceptance verdict remains **PARTIAL / NOT READY**: the checks cover isolated TS state backup/restore and tamper refusal plus the bounded Python health checkpoint, but do not supply process supervision, order-state recovery, exchange reconciliation, production WebSocket durability, Plugin Manager upgrade proof, official OAuth confirmation, or Testnet order E2E. No credentials, OAuth state, target database or user state were accessed; no target migration or order was performed.

Timestamp-contract correction (current worktree): the Python runtime checkpoint now persists only reconnect count in v2. Queue depth and lifecycle timestamps are process-local; restart creates a fresh `started_at` and clears `stopped_at`. Legacy v1 timestamp and queue fields are validated then ignored. `pnpm run verify && pnpm typecheck:tests && pnpm python:lint && pnpm python:typecheck && pnpm python:test && git diff --check` exited 0 with 21 Python tests passed; this remains a health-state slice without service supervision, order recovery or exchange reconciliation.

Other open audit findings remain unchanged. In particular, the English and Chinese OAuth sections should be narrowed to describe an unverified local client flow until authoritative provider support and consent/revoke lifecycle are established.

## Working-tree follow-up — sandbox output, OAuth claims and trust boundary

The current working tree adds `BoundedOutputCapture` to retain at most a fixed byte budget while continuing to drain child stdout/stderr. `apps/dsh-plugin/test/sandbox-output.ts` floods the capture with 100 × 2 MB chunks and verifies the configured 400 KB bound; the test is included in Nx and package unit targets. The bilingual READMEs now say Testnet OAuth provider support and real consent/revoke lifecycle are unverified and require the user to inspect the agent and scopes before authorizing.

Fresh verification on 2026-11-17: `pnpm run verify && pnpm typecheck:tests && pnpm python:lint && pnpm python:typecheck && pnpm python:test && git diff --check` → exit 0. Nx build/lint/typecheck reported cache hits; unit target and Bundle check ran, test typecheck passed, Ruff/format passed (13 Python files), Pyright reported 0 diagnostics, and pytest reported 15 passed. The 2026-11-19 follow-up pins the sandbox image to an immutable digest and records a Docker smoke in `SANDBOX_DIGEST_PIN_2026-11-19.md`; full container failure-mode coverage remains open. Overall acceptance stays **PARTIAL / NOT READY**.

The trust-boundary increment also passed a fresh build, lint, unit target and test typecheck. It normalizes NFKC/control characters, rejects non-string/blank/oversize decision prose, and exposes agent text only as a `trusted:false` envelope in model-visible decision results. It preserves the existing persisted string shape and keeps code-owned action/risk fields authoritative; it does not claim to defeat arbitrary prompt injection.

## Current worktree delta — 2026-11-19

The earlier finding that the TypeScript Host retained a direct Bybit writer is
superseded for the current worktree by
[`BUILD_REPORT_TS_MUTATION_CLOSURE.md`](../reports/BUILD_REPORT_TS_MUTATION_CLOSURE.md):
the tool now returns local previews and denies write intent before exchange
access; the 98-case matrix and packed Bundle scan pass. This closes only that
alternate writer and does not implement the missing Nautilus Testnet writer.

The current DSH source panel explicitly reports conversation-triggered use,
not running in the background, exchange writes unavailable and account readiness
unknown. Local SSR checks pass; the active installed Harness still has the older
Bundle, so its updated UI remains unverified in place. Official Plugin Manager
upgrade/rollback and state-hash preservation are still open.

An offline-only Testnet profile/projection/preflight boundary was added under
[`DESIGN_TESTNET_READONLY_PREFLIGHT.md`](../features/DESIGN_TESTNET_READONLY_PREFLIGHT.md).
Its 317 Python tests use fixtures; it has no production credential provider,
signed HTTP transport, live preflight, order writer or order authorization. The
result `eligible_for_reconciliation` never allows submission.

Fresh commands on 2026-11-19: `pnpm run python:test` (exit 0, 317 passed),
`pnpm run python:lint` (exit 0), `pnpm run python:typecheck` (exit 0),
`NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run verify` (exit 0),
`gitleaks git --redact` (exit 0), `gitleaks dir --redact --no-banner
--ignore-gitleaks-allow .` (exit 0), and `git diff --check` (exit 0). The
overall verdict remains **PARTIAL / NOT READY** for full unattended trading.

## 2026-11-29 当前工作树验收复核

以原始附件第 16 和 25 节核对当前工作树。远端成功的 CI 对应 `5253775`，本轮工作树包含后续研究、OAuth 交接和签名预检修正。 [远端基线 CI](https://github.com/XueHua-s/dsh_bybit_plugin/actions/runs/46172078886)

| 要求 | 当前证据与剩余工作 |
| --- | --- |
| 正式 DSH Bundle、用户状态保留和 OAuth | 本机 DSH 0.2.2-rc.5 的官方管理器验证升级、失败回滚、降级和卸载。已安装的临时 Web Profile 与独立 Python CLI 完成一次性 Testnet OAuth 凭证交接，原生预检仍核查账户和权限。新入口使用模拟提供方完成验收。 [验收](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md) |
| 现货与 USDT 永续目录 | 编译后的目录直接读取公开 Testnet，返回 783 项现货和 827 项 USDT 永续。验证分页及每类两个动态标的的可选状态。 [网络验收](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检) |
| 真实 Testnet 执行闭环 | 当前已选子账户的签名预检读到了身份和余额状态，IP 绑定与权限未达到条件，也没有读到正可用保证金。原生订单的部分成交、停止和恢复有沙箱证据。实际订单与签名对账待合格账户。 [账户及启动器验收](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检) |
| 第 16 节定义的 REST 路径 | 对六份生成规范比较方法与路径，21 条全部精确匹配。新增的 OAuth、Agent 状态和决策已由实际安装的 DSH Web Profile 验证。Testnet 策略选择和激活由原生所有者的进程验收覆盖。 [控制与 Agent 验收](../reports/BUILD_REPORT_CONTROL_AND_AGENT_API.md) · [交易观察验收](../reports/BUILD_REPORT_TRADING_OBSERVATION_API.md) |
| 实时状态与交易事件 | 四个所有者的 `/api/v1/events` 提供经鉴权的 JSON 分页和可续读 SSE。模拟 Testnet 账簿已在 SQLite 与 PostgreSQL 验证连接后提交、按顺序送达和断线补读。TypeScript SDK 接真实本机 HTTP 套接字读到了同一条事件。 [交易观察验收](../reports/BUILD_REPORT_TRADING_OBSERVATION_API.md) |
| 策略与研究 | 策略中心回放双合约并可在重启后读取记录。强化学习有离线双 Q-learning 与原生回放对照。Testnet 原生选择器保留切换时间，按授权范围、置信度、冷却和分数门槛评估，并在策略中心展示当前指定版本。策略的验证、审批和上线状态需要继续按第 7 节逐项验收。 [策略切换](../reports/BUILD_REPORT_TESTNET_SELECTION_HISTORY.md) · [统计套利](../reports/BUILD_REPORT_STATISTICAL_ARBITRAGE.md) · [离线强化学习](../reports/BUILD_REPORT_OFFLINE_REINFORCEMENT_LEARNING.md) |
| 第 15 节杠杆与强平回测 | 独立研究命令使用封存的小时标记价格和当前风险档位比较 1 倍与指定杠杆。BTCUSDT 的真实公开 Testnet 证据覆盖 386 个标记及 35 档风险限额。合成多空测试通过实际 Nautilus 订单验证部分减仓和残余仓位。该模型覆盖单一 USDT 合约及已观察的标记时点。 [杠杆强平回放](../reports/BUILD_REPORT_HISTORICAL_MARGIN_REPLAY.md) |
| 发布 | 中英文 README、依赖锁定文件和 npm/Python SBOM 已更新。最终本地 `pnpm run check` 通过 1003 项 Python 测试，隔离 PostgreSQL 另通过 46 项。官方 Bundle 管理器已验证隔离 Profile 的安装、升级、失败回滚和卸载。本机桌面已安装 1.4.6。当前候选仍需通过真实 Testnet 订单验收后提交推送。 [全仓验收](../reports/BUILD_REPORT_HISTORICAL_MARGIN_REPLAY.md) · [Bundle 验收](../reports/BUILD_REPORT_TESTNET_SELECTION_HISTORY.md) |

## 2026-11-29 市场状态和策略库增量验收

| 要求 | 当前证据与待验收项 |
| --- | --- |
| 第 8 节市场状态与调度 | 八类状态进入 Testnet 原生策略计划。新的盘口和标记价证据已加到计划。SQLite、PostgreSQL 和编译 DSH Host 验证异常行情观望、保留原因和零委托。固定阈值与样本覆盖仍需跨时段校准。 [市场状态验收](../reports/BUILD_REPORT_TESTNET_MARKET_REGIMES.md) |
| 第 7 节初始策略库 | 19 个小时策略在 BTCUSDT 与 ETHUSDT 上运行了 38 次公共历史数据回放。逐类登记市场事件、网格、做市、配对、机器学习和强化学习的独立证据及前向验证缺口。 [策略库验证矩阵](../reports/STRATEGY_VALIDATION_MATRIX_2026-11-29.md) |
| 候选包与全仓回归 | 本轮最终 `pnpm run check` 通过，1014 项默认 Python 测试及 47 项隔离 PostgreSQL 用例通过。复验官方 Plugin Manager 生命周期并生成候选归档。Linux 安装版隔离复放的 38 份研究报告与宿主逐字节一致。 [验证命令与归档摘要](../reports/BUILD_REPORT_TESTNET_MARKET_REGIMES.md) |
| 真实 Testnet 订单 | 已选 OAuth 子账户的签名预检仍待满足 IP 白名单、权限范围和可用保证金要求。 [账户预检](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检) |

## 2026-11-29 策略成交反馈验收

第 23 节要求的原生运行反馈已能按策略请求读到完整签名终态成交、明确以 USDT 收取的费用、信号资金费率和相对决策中价的滑点。业务入口、SDK、DSH 策略中心及旧账簿读取在模拟 Testnet 的 SQLite 和 PostgreSQL 上通过。下一阶段需要闭合仓位级损益、实收资金费与回撤的归因，并将原生反馈接入定期复核。 [成交反馈验收](../reports/BUILD_REPORT_TESTNET_STRATEGY_EXECUTION_EVIDENCE.md) · [模型复核证据](../reports/BUILD_REPORT_SCHEDULED_MODEL_EVOLUTION.md)

本轮最终全仓检查通过，包含 1015 项默认 Python 回归与独立 PostgreSQL 的 47 项。安装版 wheel 和官方 Plugin Manager 候选归档均完成独立验收。 [命令与归档摘要](../reports/BUILD_REPORT_TESTNET_STRATEGY_EXECUTION_EVIDENCE.md)

## 2026-11-29 策略持仓绩效

策略中心可查询 24 小时范围内完整开平且归属唯一策略的 Testnet 持仓。已实现损益纳入签名结算资金费与手续费。回撤使用对应持仓的签名标记价样本，页面显示明细覆盖和无法归属的平仓。SQLite 备份恢复、PostgreSQL、编译后的 DSH Host 和隔离 Profile 的官方 Bundle 生命周期均通过。原生反馈接入定期复核和受限参数调节是第 23 节的剩余项。实际订单仍需通过 Testnet 账户验收。 [持仓绩效验收](../reports/BUILD_REPORT_TESTNET_POSITION_OUTCOMES.md)

最终本地检查通过 1,019 项默认 Python 测试及 48 项独立 PostgreSQL 测试。候选包已完成隔离环境验收，最终提交和推送待全目标验收后执行。 [命令和候选包摘要](../reports/BUILD_REPORT_TESTNET_POSITION_OUTCOMES.md)

## 2026-11-29 定期复核接入签名反馈

第 23 节的定期复核已将签名持仓来源与冻结模型预测结论保存在同一份不可变报告中。复核按策略版本、评审及开仓市场状态比较相邻周期。签名持仓可回溯前一日的开仓并按平仓时间纳入周期。安装版 CLI、SQLite 恢复、编译 DSH Host 和隔离 PostgreSQL 已验证。自动应用已批准的权重和参数仍待实现及验收。实际 Testnet 执行仍待当前 OAuth 子账户通过账户预检。 [复核验收](../reports/BUILD_REPORT_TESTNET_SCHEDULED_FEEDBACK.md) · [受限调整边界](../features/DESIGN_TESTNET_BOUNDED_ADAPTATION.md)

最终本地检查通过 1,021 项默认 Python 测试和 49 项独立 PostgreSQL 测试。最新候选通过隔离 Profile 的官方 Bundle 生命周期与解包扫描。提交与远端推送待整体验收后执行。 [命令和候选包摘要](../reports/BUILD_REPORT_TESTNET_SCHEDULED_FEEDBACK.md)

## 2026-11-29 Testnet 策略受限调整

第 23 节的定期反馈已接入原生 Testnet 计划。私有启动授权绑定当前审批修订和反馈周期，可限制组合分配完成后的指定增仓，并可选用明列的历史已审批参数。模拟执行覆盖按签名数据重算、人工指定优先、其它标的目标不因调整放大、参数回滚与旧授权拒绝。审计历史及策略中心记录实际采用的行为。 [受限调整验收](../reports/BUILD_REPORT_TESTNET_BOUNDED_ADAPTATION.md)

全仓检查通过 1,030 项默认 Python 测试，隔离 PostgreSQL 通过 51 项。安装版 wheel、编译 Host 观察路径和官方 Plugin Manager 隔离生命周期均有实测。已选 OAuth 子账户最近一次签名预检仍待满足 IP 白名单、权限范围和可用保证金，实际 Testnet 下单和签名对账验收尚未完成。候选归档的测试范围限于隔离 Profile。 [账户预检](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)

## 2026-11-29 常驻复核与原版本恢复

安装版研究进程通过正式 macOS LaunchAgent 连续使用公开 BTCUSDT Testnet 数据。受监督进程写完两窗后被强杀，新进程从同一账簿等到第三窗自然到期，再完成提交及优雅退出。备份恢复保留全部三个窗口，第三窗用安装版及断网容器复跑得到同一摘要。历史模型用其对应的归档 wheel 单独复验。CLI 已能查询进程状态、资源使用、运行时兼容性及到期积压。 [证据及复验命令](../reports/BUILD_REPORT_RESEARCH_WATCH_SERVICE.md)

本轮全仓通过 1,034 项默认 Python 回归，另有 52 项隔离 PostgreSQL 测试通过。真实账户的签名下单与对账仍待验收。公开数据使用独立研究库，签名反馈的常驻进程用例使用模拟签名账簿。 [账户预检](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)

## 2026-11-29 DSH 定期研究复核

市场观察服务可为已配置的标的读取最新密封复核。显式开启自动研究后，DSH 对每个有效摘要只认领一次。过期报告、重启后的重复认领和中断终态有回归证据。策略报告由 Host 写入已核验的原始证据摘要，面板保留报告窗口。 [设计与验收](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md)

真实公开 BTCUSDT 报告经安装版观察服务进入已安装的官方 DSH SDK Profile。环回 Qwen3-4B 完成七个分析报告和组合经理的观望提交，共八个受限会话。同一 Profile 重启后的两次鉴权轮询均未触发新推理，官方卸载后保留原研究记录。报告标明缺少签名反馈，策略摘要未逐项比较预测基线。独立 PostgreSQL 通过 53 项测试，签名数据投影使用模拟账簿。 [本地推理记录](../reports/evidence/dsh-scheduled-research-model-2026-11-29.json)

现有 OAuth 授权的只读签名复验仍显示 IP 绑定缺失、权限校验未通过及可用保证金不足以通过准入。实际 Testnet 下单、签名对账、最终提交和远端推送待整体验收。最终候选通过官方隔离生命周期。 [部署及账户验收](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md)

最终 `pnpm run check` 退出 0，默认 Python 回归 1,036 项通过、53 项跳过。隔离 PostgreSQL 的 53 项另行通过。候选包与源码、双语 README、SBOM 及扫描记录均已核验。 [全仓命令与结果](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md)

## 2026-11-29 真实 Testnet OAuth 设置诊断

官方安装的隔离 Web Profile 使用已选 OAuth 凭证，真实签名读取密钥与统一账户余额。两项读取固定在同一份凭证，浏览器只收到状态。实际页面显示 IP 未绑定，有合约委托权限和其它权限，可用余额为零或负值。独立安装的原生预检仍拒绝通过账户准入。同一授权文件前后校验一致。签名下单、对账和最终发布待交易所侧条件满足。 [设置验收和证据](../reports/BUILD_REPORT_DSH_SETTINGS_DASHBOARD.md#2026-11-29-真实-testnet-oauth-权限诊断)

此轮 `pnpm run check` 退出 0，默认 Python 回归 1,036 项通过。新候选包在隔离环境通过官方生命周期、浏览器验收及凭据扫描。 [验证记录](../reports/BUILD_REPORT_DSH_SETTINGS_DASHBOARD.md#2026-11-29-真实-testnet-oauth-权限诊断)

## 2026-11-29 兼容账户读取与凭证边界

`bybit_account` 四个视图已接入封闭投影。密钥视图、供应方原文及底层错误由测试核对隔离。官方安装的隔离 Bundle 复用现有 Testnet OAuth 授权，成功签名读取密钥状态、统一账户余额、BTCUSDT 仓位与挂单。该标的两份列表为空，钱包仍未观察到正可用余额。IP 绑定仍未配置。实际下单、签名对账和最终发布待账户通过准入。 [工具与安装验收](../reports/BUILD_REPORT_DSH_BYBIT_READ_TOOLS.md#2026-11-29-兼容账户工具与错误隔离)

三个模拟交易进程用例修正启动等待和输出读取后，定向复跑通过。最终 `pnpm run check` 退出 0，默认 Python 回归 1,036 项通过、53 项跳过。隔离候选的官方生命周期以及工作区和解包凭据扫描均通过。 [全仓验证记录](../reports/BUILD_REPORT_DSH_BYBIT_READ_TOOLS.md#2026-11-29-兼容账户工具与错误隔离)

## 2026-11-29 定期复核的预测基线比较

策略回执和研究面板已显示同一窗口内模型和训练均值基线的精确误差比较及配对样本数。官方 SDK 安装版使用三个真实公开 Testnet 新窗口中的最新报告，复跑完成八个本地模型会话，策略角色确认模型误差较低，组合经理给出零敞口。该样本仍缺签名反馈，策略摘要的可量化后续检查待验收。实际签名委托和对账仍待账户预检。 [策略报告证据](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md#2026-11-29-定期策略报告的模型与基线比较)

最终 `pnpm run check` 退出 0，默认 Python 回归 1,036 项通过、53 项跳过。候选包通过隔离官方生命周期，两份 SBOM 重新生成，依赖审计及仓库和归档扫描通过。 [命令及验收范围](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md#2026-11-29-定期策略报告的模型与基线比较)

## 2026-11-29 定期复核的后续研究检查

安装版策略角色为 BTCUSDT 选择后续验证并提交理由。Host 核对已冻结的模型版本、47 条配对预测、训练均值基线及非重叠起点并封存。组合经理提交零敞口。两类签名检查均有模拟反馈测试，覆盖完整性、同组评审与收益门槛。选中的未来预测窗口尚待成熟。真实签名反馈和委托验收仍待账户预检。 [实测及门槛](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md#2026-11-29-可量化的后续研究检查)

最终 `pnpm run check` 退出 0，默认 Python 回归 1,036 项通过、53 项跳过。候选通过官方隔离生命周期，已重新生成双语文档所列依赖清单。工作区与归档扫描无命中。 [命令与验收范围](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md#2026-11-29-可量化的后续研究检查)

## 2026-11-29 后续研究结果核验

安装版候选包已从轮询将真实公开 BTCUSDT Testnet 后窗与隔离环境预置的前窗计划匹配，封存通过结果及两份证据摘要。两份数据相隔 52 小时，且保持同一冻结版本和 47 条配对预测。观察、通过与未通过、数据不足、重复轮询、并发和重启有回归覆盖，签名分支使用模拟反馈。实际 12 月 1 日的计划尚待窗口和标签成熟。真实签名反馈及委托仍待账户准入。最终 `pnpm run check` 退出 0，官方 Bundle 生命周期、SBOM、依赖审计与凭据扫描通过。 [验收报告](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md#2026-11-29-后续研究结果核验)

## 2026-11-29 已核验结果进入下一轮研究

隔离安装版以真实公开前后窗口和预置计划重放完整流程。Host 封存并投影同计划的核验结果，实际策略角色提交正确摘要和分类，说明其对同模型下一次预测检查的影响。组合经理完成零敞口观望回执。跨计划、超出观察时间、重复证据以及签名组的场景由回归测试覆盖。真实签名反馈和执行验收仍待账户准入。 [实际模型记录](../reports/evidence/dsh-reviewed-follow-up-evidence-2026-11-29.json)

最终 `pnpm run check` 退出 0，默认 Python 回归 1,036 项通过、53 项跳过，依赖审计未报告已知漏洞。候选通过官方隔离生命周期，重新生成 SBOM，并通过源码与归档凭据扫描。 [命令与验收范围](../reports/BUILD_REPORT_DSH_SCHEDULED_RESEARCH.md#2026-11-29-已核验结果进入下一轮研究)

## 2026-11-29 OAuth 与真实 Testnet 只读恢复

隔离安装的设置页使用模拟 Bybit 提供方验证 OAuth 选账后可直接执行权限检查，独立引擎交接默认折叠。在真实 Testnet 中，既有 OAuth 授权完成私有 WebSocket 认证、订单与成交订阅、签名 REST 对账和两次优雅关闭。同一临时数据库重启后推进会话世代和对账修订，全程保持交易保护。真实开仓预检仍因 IP、凭证权限和可用保证金被拒，订单、成交后签名对账和发布待此账户达到准入。 [验收记录](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-11-29-oauth-连接说明与签名复验)

`pnpm run check` 退出 0，Python 1,036 项通过、53 项跳过。候选归档通过官方管理器生命周期、依赖审计和凭证扫描。

## 2026-11-29 Testnet 私有流断线恢复与就绪上报

真实 Testnet 私有流在主动断开本进程 TCP 连接后重新认证和订阅。同一所有者进程世代从 1 进到 2，对账修订从 1 进到 2。编译 Host 的只读账簿在断线时不可用，完成对账后恢复。补齐的 OTLP 就绪指标按 `1 → 0 → 1` 切换并在 SIGTERM 时归零。复查的账户准入仍待 IP 绑定、权限和可用保证金。 [实测与回归](../reports/BUILD_REPORT_TESTNET_PRIVATE_STREAM.md#2026-11-29-live-disconnect-in-process-recovery-and-readiness)

隔离 Compose 的 Collector 与 Prometheus 读到四个阶段的实测指标。独立 Nautilus Testnet 观察进程也已连接实际行情、私有流及委托传输连接，完成签名对账并正常关闭。真实委托和成交后的对账等待交易准入。 [原生运行记录](../reports/BUILD_REPORT_TESTNET_NATIVE_OWNER.md)

本轮 `pnpm run check` 退出 0，Python 1,036 项通过、53 项跳过。隔离 PostgreSQL 另有 13 项通过，覆盖迁移、执行所有权和遥测。官方 Bundle 生命周期、双 SBOM、依赖审计和凭证扫描通过。

## 2026-11-29 VectorBT 初筛与 Nautilus 留出验证

原始第 6.3 和 15 节的批量筛选已接入锁定的 VectorBT 1.2.2。真实公开 BTCUSDT 归档每轮筛选 9 组参数，每轮校准有 3 组进入 Nautilus。独立留出段只验证选中参数与已安装的默认基线。修改留出数据的回归用例确认初筛和原生校准保持独立。断网 Linux 和本机报告逐字节相同。候选研究依赖已纳入 Python SBOM 与依赖扫描。 [验收记录](../reports/BUILD_REPORT_RESEARCH_PARAMETER_SENSITIVITY.md#vectorbt-calibration-screening-on-2026-11-29)

`pnpm run check` 退出 0，默认 Python 回归 1,036 项通过、54 项跳过。另行运行的参数实验 10 项及隔离 PostgreSQL 的 CI 选择项 53 项均通过。官方 Bundle 生命周期与归档凭证扫描通过。真实 Testnet 开仓复查仍待 IP 绑定、权限和可用保证金。

## 2026-11-29 Qlib 因子与模型实测

锁定的 Qlib 0.9.7 在 314 根公开 BTCUSDT Testnet 小时 K 线上计算源版 Alpha158 因子并拟合岭回归。两轮开发验证选定惩罚参数，Nautilus 回放 47 个留出段预测。修改留出段首个信号截止时点开始的 K 线后，开发结果、锁定拟合及首个预测均一致。macOS 沙箱和 Linux x86-64 容器均复现了各自平台的报告。跨平台的预测差值至多 `1.1e-11` bps，仓位目标和原生执行轨迹完全相同。 [研究、实测指标与命令](../reports/BUILD_REPORT_RESEARCH_QLIB.md)

全仓检查退出 0，默认 Python 回归 1,036 项通过、57 项跳过，另有 7 项模型实验回归通过。Qlib 依赖纳入 SBOM 和漏洞审计。候选 Bundle 经官方管理器验证，归档凭证扫描通过。真实 Testnet 委托、成交后的签名对账及发布仍待账户准入。 [账户预检](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#本机-testnet-进程交接与真实-testnet-预检)

## 2026-11-29 多标的研究样本冻结

从公开 Testnet 分页目录封存 827 个交易中 USDT 永续合约及预先确定的 BTCUSDT、ETHUSDT、策略、成本与分窗。CLI 对实际旧归档拒绝提前回放，模拟回归验证缺失或替换任一入组标的会拒绝整次研究。安装版断网回放与源码版逐字节一致。首个信号截止后读到两标的各 128 根闭合 K 线及资金费。完整前向样本等待 2026-12-04 17:00 UTC 收盘。 [实测与封存记录](../reports/BUILD_REPORT_RESEARCH_FROZEN_COHORT.md)

全仓检查退出 0，默认 Python 1,039 项通过、57 项跳过。候选包官方管理器生命周期、候选归档凭证检查及双 SBOM 均已复验。真实 OAuth 的签名重检仍拒绝 Testnet 委托，原因涉及 IP 绑定、权限范围和可用保证金。成交后对账与发布继续等待账户准入。 [签名复查](../reports/BUILD_REPORT_RESEARCH_FROZEN_COHORT.md#verification)

## 2026-11-29 REST 限流及账户观察恢复

Python Bybit 读取层按文档区分 HTTP 限流与 V5 路径限流并应用冷却。Demo 模拟交易所验收覆盖签名读取、账簿不可用、冷却后重新对账与可用。隔离 Collector 和 Prometheus 收到 3 次限流响应及 41 次本地抑制，实际请求时延独立计量。 [运行与遥测证据](../reports/BUILD_REPORT_BYBIT_READ_LIMITS.md)

全仓检查退出 0，默认 Python 1,043 项通过、57 项跳过。候选包官方生命周期、归档凭证扫描、Prometheus 配置和双 SBOM 复验通过。本轮用打包版复测现有 Testnet OAuth 的实际签名预检，IP 绑定、权限范围和可用保证金仍未通过开仓准入。真实成交、成交后对账及发布等待账户条件。 [签名结果及验收命令](../reports/BUILD_REPORT_BYBIT_READ_LIMITS.md)

## 2026-11-29 DSH Host 读取限流

DSH Host 现按 Bybit API 域名暂停受 HTTP 429、V5 429 和 HTTP 403 频率封禁影响的读取。V5 10006 冷却按路由和签名凭证绑定。已编译的工具验证冷却到期后恢复，健康接口分开统计交易所限流和本地拦截。官方 Plugin Manager 在临时 SDK Profile 验证归档的生命周期及托管 OAuth 状态保留。归档中的公开工具收到模拟 429 后，签名工具在同域名冷却期内直接返回 `cooldown`。 [验收报告](../reports/BUILD_REPORT_DSH_BYBIT_READ_LIMITS.md)

全仓检查退出 0，Python 1,043 项通过、57 项跳过。两份 SBOM、依赖漏洞扫描及候选归档凭证扫描已复验。真实 Testnet 成交、成交后签名对账和发布仍待账户准入。 [最近的真实预检](../reports/BUILD_REPORT_BYBIT_READ_LIMITS.md)

## 2026-11-30 Bybit 私有 WebSocket 握手限流

私有 WebSocket 保留 HTTP 握手的限流语义，等待交易所冷却和本机退避中较长的一段。短订阅反复断开时继续延长退避。通过真实本机套接字验证 HTTP 429、频率封禁 403、重连和关闭。在安装版引擎连接的真实 Testnet 私有流上注入一次 4 秒冷却，6.889 秒后才发起下一次连接。签名对账从修订 1 恢复到 2，账本记录零执行命令。新的签名预检仍拒绝真实开仓，发布待成交及成交后对账。 [验收报告](../reports/BUILD_REPORT_BYBIT_PRIVATE_WS_LIMITS.md)

全仓检查退出 0，Python 1,046 项通过、57 项跳过。六个 Python wheel 已构建和解包扫描，归档内的私有流和限流模块与源码逐字节一致。npm 和 Python SBOM 以及依赖漏洞扫描通过。

## 2026-11-30 公共行情盘口就绪与恢复

公共引擎就绪需要每个配置标的的当前 Ticker 和新鲜双边盘口。独立截止时间防止其他频道或重放数据掩盖过期。安装版服务运行真实公开 Testnet 连接，屏蔽盘口频道时 Ticker 仍可读取，健康与盘口 HTTP 状态同时从 200 降为 503。一次 WebSocket 重连取得新盘口后恢复 200。接收方实测 OpenTelemetry 就绪为 `1 → 0 → 1`。 [验收报告](../reports/BUILD_REPORT_PUBLIC_MARKET_DEPTH_RECOVERY.md)

从候选 Bundle 中加载的 DSH Host 经真实隔离代理调用注册工具，正常、退化、恢复三阶段与引擎状态一致，三个阶段的 Ticker 均可读。 [归档 Host 验收](../reports/BUILD_REPORT_PUBLIC_MARKET_DEPTH_RECOVERY.md#实测)

全仓检查退出 0，Python 1,050 项通过、57 项跳过。两份 SBOM、依赖漏洞扫描和六份 Python wheel 的解包凭证扫描通过。真实 Testnet 成交与成交后签名对账仍待账户准入。 [最近的签名预检](../reports/BUILD_REPORT_BYBIT_PRIVATE_WS_LIMITS.md#testnet-范围)

## 2026-11-30 公共 WebSocket 限流与研究录制

公共行情、研究录制和私有流复用固定连接及进程内限流判定。连续行情在冷却期间报告 `rate_limited`，短连反复断开时按指数退避。安装版引擎收到本机 429 后等待 6.002 秒再连接真实 Testnet，随后通过实际权限代理让归档版 DSH Host 恢复就绪，OTLP 就绪值从 0 变为 1。研究录制器成功封存并复读一份五秒真实公开 Testnet 样本。 [验收报告](../reports/BUILD_REPORT_PUBLIC_WEBSOCKET_LIMITS.md)

本轮真实签名预检在首个密钥信息查询处遇到传输失败。同源公开服务器时间返回 200。权限和资金记为未核验，真实下单及发布准入仍等待 Testnet 的签名读取和账户条件。 [预检证据](../reports/BUILD_REPORT_PUBLIC_WEBSOCKET_LIMITS.md#真实-testnet-开仓准入)

全仓检查退出 0，Python 1,055 项通过、57 项跳过。归档验证、npm 和 Python SBOM、依赖漏洞扫描、Python wheel 解包凭证扫描均通过。远端分支仍指向 `5253775`，当前候选的托管 CI 待提交。 [构建与验收](../reports/BUILD_REPORT_PUBLIC_WEBSOCKET_LIMITS.md#安装版实测)

## 2026-11-30 桌面升级与 Testnet 接入

| 要求 | 最新证据与剩余工作 |
| --- | --- |
| 正式 Bundle 与数据保留 | 官方 Desktop Plugins 面板启用实际 1.4.7 归档和既有行情配置层。重启后仪表盘运行，安装的入口和补丁与归档一致。四份用户状态及桌面基础配置通过哈希比较。隔离演练用相同归档验证了有效配置的升级与回滚。 [桌面部署](../reports/BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md#2026-11-30-desktop-upgrade-to-147) |
| 已选账户与公开行情 | 真正安装的客户端打开设置即显示正可用测试资金和权限提示，IP 绑定标记为可选。经认证的行情引擎报告 `ready · running`。最近签名预检通过交易所读取并只因额外权限拒绝开仓。 [签名预检](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-11-30-testnet-接入简化) |
| 当前版本验收 | 接入改动的全仓检查为 1,056 项 Python 通过、57 项跳过。1.4.7 补丁的 TypeScript Verify Gate、分数时钟回归、真实 Plugin Manager 生命周期、归档和凭证扫描均已通过。中英文 README 更新到桌面实测版本。 |
| 真实签名交易和发布 | 当时的签名预检仅因密钥权限范围拒绝开仓。用户随后确认 OAuth 权限固定。Testnet 下单、成交和成交后对账尚未验收。远端所见为 `5253775`。 |

## 2026-11-30 桌面部署库恢复

桌面行情数据库的一致快照已在独立 PostgreSQL 实例中恢复，42 张表的内容指纹一致。恢复库从 `0026_candidate_validation` 迁移到 `0030_strategy_selection`，原有业务表数据匹配。安装版引擎以受限角色写入两个真实 Testnet 标的的行情和品种数据，并通过同用户认证读取两个标的的五十档盘口。临时进程已清理，受限归档保留，原桌面行情进程复查就绪。 [恢复及运行证据](../reports/BUILD_REPORT_POSTGRESQL_RUNTIME.md#2026-11-30-桌面部署库恢复)

安装版再次读到正可用资金。签名预检的唯一拒绝项是 OAuth 权限范围，远端发布待签名下单及成交对账验证。 [账户预检](../reports/BUILD_REPORT_POSTGRESQL_RUNTIME.md#2026-11-30-桌面部署库恢复)

## 2026-11-30 候选交付验收

重新读取原始需求第 2、4、12、14、19–22、25 和 26 节，以当前产物及运行结果核对发布门槛。整体仍为部分验收。

| 要求 | 当前证据与待验收项 |
| --- | --- |
| 工作区与工程门禁 | `nx show projects --json` 和 `nx graph --file` 退出 0。9 个项目的配置与工作区清单对应，插件连到 SDK 与契约，引擎连到执行、行情数据、策略、组合和风控。当前 `pnpm run check` 退出 0，Python 1,057 项通过，57 项按配置跳过。 [全仓结果](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-11-30-固定-oauth-权限与-testnet-执行边界) |
| 受影响构建 | Nx 首次拒绝同时传入 `--uncommitted` 和 `--untracked`。改用 `pnpm exec nx affected -t build --base=5253775 --skip-nx-cache` 后退出 0，执行五项实际构建。无缓存重建的 Host 与 Client 入口均和已验候选归档逐字节一致。 |
| PostgreSQL、原生执行所有权与恢复 | 在独立的 PostgreSQL 17.12 实例用安装版 wheel 执行 CI 定义的 44 个选择器。首轮通过标准输入执行 pytest，原生子进程无法重建 `<stdin>`，47 通过、6 失败，退出 1。改用 `python -I -m pytest` 后 53 项全部通过，退出 0，包括模拟成交后的所有权恢复、派发围栏和策略审批回滚。临时数据库已清理。 [CI 定义](../../.github/workflows/ci.yml#L99) |
| 研究可选依赖 | 独立锁定环境的 VectorBT 初筛和 Nautilus 留出测试通过 1 项。Qlib 首轮缺 OpenMP，退出 1。加载本机已有的 OpenMP 后，因子计算、防未来数据泄漏和 CLI 原生回放用例共 3 项通过，退出 0。 [Qlib 运行要求](../../docs/runbooks/strategy-research-approval.md#run-the-qlib-factor-and-model-study) |
| 已安装 Bundle 与可回滚升级 | 实际 Desktop 依赖仍指向官方管理器安装的 1.4.7 归档。当前候选的 manifest、补丁和 Host 入口与安装版逐字节一致，Client 更新属于独立验收的候选归档。官方隔离安装、升级、失败恢复、降级和卸载已通过。 [桌面验收](../reports/BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md#2026-11-30-desktop-upgrade-to-147) · [候选归档](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#2026-11-30-固定-oauth-权限与-testnet-执行边界) |
| DSH 预发行兼容 | 官方 npm `@deepseek-ai/dsh@0.2.3-alpha.3` 在 Node 22 下报运行时范围不符，安装退出 1。恢复下载并校验官方 SHA-256 后，在独立的 Node 24.22.3 下完成安装及 `DSH_BIN=<隔离 CLI> pnpm --dir apps/dsh-plugin run bundle:lifecycle`，两项退出 0。隔离 Profile 验证候选安装、升级、失败回滚、卸载、工具和 Skills 加载、模拟用户数据及托管 OAuth 保留。探针未请求交易所。实际 Desktop CLI 仍报告 `0.2.2-rc.5`。 [上游预发行说明](https://github.com/deepseek-ai/deepseek-harness/releases/tag/dsh-v0.2.3-alpha.3) · [CLI 运行时范围](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.3-alpha.3/apps/cli/package.json#L192-L194) |
| 数据库与常驻行情 | 实际部署库的 42 张表已恢复到独立实例并迁移至 `0030_strategy_selection`。本轮用桌面部署自身的 `quant-engine-health` 接入同用户观察套接字，Testnet 返回 `ready`。 [迁移恢复](../reports/BUILD_REPORT_POSTGRESQL_RUNTIME.md#2026-11-30-桌面部署库恢复) |
| SBOM 和开源发布 | Python 锁文件离线检查退出 0。两份 CycloneDX 清单分别有 234 个 npm 和 252 个 Python 组件。Python 清单与隔离锁定环境的 252 个已安装分发包名称和版本逐项一致，包含 PostgreSQL、VectorBT 和 Qlib。中英文 README 说明 OAuth 账户查询与下单准入条件。GitHub API 确认远端分支仍指向 `5253775`。候选提交和托管 CI 待执行。 |
| 真实 Testnet 与资金接口 | 当前 OAuth 已经能查询账户和正可用资金。候选 Testnet SDK 只开放账户读取和经审批的订单操作，拦截划转和提现。原要求第 14 节拒绝带划转权限的凭证；这份 OAuth 的 Testnet 准入例外、实际成交和签名对账待验收。 [授权与执行证据](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md) |

`git diff --check` 与 `pnpm run security:secrets` 退出 0。公开行情复查和隔离验收均未触发真实订单。

## 2026-11-30 桌面 1.4.8

实际 Desktop Profile 通过官方管理器升级到 1.4.8。新 Host 与上轮候选的差异只有嵌入版本号，Client 入口字节一致。先保留 1.4.7 和配置归档，隔离环境用相同产物验证升级及回滚后再切换。重启后现有侧栏入口、签名账户读取和公开行情就绪通过验收，4 份 Bybit 状态、DSH 凭证存储及桌面基础配置与切换前一致。当前构建的 TypeScript 门禁、归档和 npm SBOM 通过。部署后重跑签名预检，资金为正，权限范围仍是唯一拒绝项。Testnet 下单、成交后签名对账、提交推送和候选托管 CI 待完成。 [桌面升级验证](../reports/BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md#2026-11-30-desktop-upgrade-to-148)

## 2026-11-30 桌面 1.4.9 与 Testnet 签名验收

官方桌面管理器安装并启用 1.4.9，重新应用既有公共行情配置。重启后已连接的 OAuth 账户通过自动资金检查，公共行情引擎显示就绪。隔离 Profile 验证实际归档升级与回滚。全部四份 Bybit 状态和 DSH 凭证库逐字节校验通过。 [桌面验收](../reports/BUILD_REPORT_DESKTOP_BUNDLE_DEPLOYMENT.md#2026-11-30-desktop-upgrade-to-149)

用户批准的 Testnet OAuth 权限兼容通过身份、资金、签名权限、品种与风险检查。真实 IOC 经原生 SDK 提交后观察到 `OrderRejected`。官方签名预检查返回 `10024`，交易所定义为触发合规规则。最终签名查询覆盖两次本地交接，均无交易所订单和成交，USDT 永续挂单及持仓为零。两份原始账本以受限权限留存。真实成交、只减仓平仓、成交后恢复和后续提交推送仍待此项验收。 [执行验收记录](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#已批准的-testnet-oauth-验收) · [脱敏结果](../reports/evidence/testnet-venue-denial-2026-11-30.json)

最终工作区 `pnpm run check` 退出 0。默认 Python 1,072 项通过，57 项按环境跳过。另跑隔离 PostgreSQL 53 项和 Qlib、VectorBT 4 项，全数通过。SBOM、凭证检查、依赖审计和 Nx 九项目依赖图通过。本地工作保留在现有草稿 PR 的分支上，远端仍为 `5253775`。 [全量及隔离回归](../reports/BUILD_REPORT_DSH_BYBIT_AUTHORIZATION.md#已批准的-testnet-oauth-验收) · [草稿 PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

## 2026-12-02 Bundle 1.4.10 与依赖安全修复

官方 Desktop Plugins 面板完成了 1.4.10 归档升级和重启确认。后续复核时，已安装的 Host 带本机 HTTP 代理改动，其余 284 个归档文件一致，归档 Host 与工作区构建一致。`minimatch` 升级到 11.0.8，修复 CI 发现的一项高危和一项中危公告。[桌面验收](../reports/DSH_DESKTOP_BUNDLE_UPGRADE_2026-12-02.md)

1.4.10 在 DSH 0.2.2-rc.5 和上游 0.2.3-alpha.3 的临时 Profile 中通过官方安装、升级、失败回滚、降级和卸载。全仓检查退出 0，Python 1,075 项通过，57 项默认跳过。独立 PostgreSQL 53 项及 Qlib、VectorBT 4 项通过，SBOM、依赖审计和凭证扫描通过。中英文 README 已同步。[工作区与 Bundle 验收](../reports/BUILD_REPORT_MAINNET_OWNER_LIVE_GATE_2026-12-02.md#verification)

## 2026-12-02 主网签名验证

Bybit 主网签名身份查询返回成功。当前本机凭证含资金划转权限，原生启动器实测返回 `permissions_unknown_or_excessive`，下单权限为关闭。延续验收需要绑定获准的主网子账户与符合主网权限约束的凭证，再执行订单确认、成交、只减仓平仓和成交后恢复。远端草稿 PR 的最新提交为 `127aabc`，候选改动待真实订单验收后提交推送。[主网记录](../reports/BUILD_REPORT_MAINNET_OWNER_LIVE_GATE_2026-12-02.md#real-account-gate) · [草稿 PR](https://github.com/XueHua-s/dsh_bybit_plugin/pull/1)

## 2026-12-02 Bundle 1.4.11

在正式安装目录中复现并修复了四个命令的加载错误。用官方管理器安装保留的 1.4.11 归档后，366 个文件全部匹配，实际验证了 OAuth 本机回调、状态备份恢复及 Docker 沙箱。独立 Profile 用实际 1.4.10 归档完成回滚。用户选择保留桌面 1.4.10 的本机代理设置。1.4.11 的干净 Host 完成三项主网签名读取，真实成交、减仓和平仓后恢复仍待主网权限准入。[命令与实测结果](../reports/BUILD_REPORT_BUNDLE_OPERATOR_COMMANDS_2026-12-02.md)

## 2026-12-02 Bundle 1.4.12 交互验收

实际打开保留代理定制的桌面 1.4.10 并刷新行情，24 小时指标正常显示。独立 Profile 通过官方管理器安装 1.4.12 后，在 Chrome 验证了行情切换及断线恢复、观察列表持久化、原生策略回测、八角色研究报告、账户账簿与交易历史、风控草稿、OAuth 发起及取消，以及中英文和窄屏布局。实测 DSH 0.2.2-rc.5 在 Host 重启后可能需要刷新网页。工作区全量检查与两版官方管理器生命周期验收均已通过。实盘成交与成交后对账仍待有效主网准入。[界面验收记录](../reports/BUILD_REPORT_DSH_DASHBOARD_1_4_12_2026-12-02.md)
