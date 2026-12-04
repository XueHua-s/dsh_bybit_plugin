# 原生进程测试夹具确认时序修正

2026-12-03。本轮依照独立回归回执，先记录 drift，再修改直接相关测试；只修夹具，不修改交易、对账、授权产品代码或包。沿用项目 SDD Build 和软件设计哲学的职责边界：`_until` 继续负责既有 JSON 行协议，冷启动入口显式传已有20秒界限，HTTP/工具操作期间用现有排空与关停夹具。

## 观察与最小设计

- `standalone-independent-verification.log`（旧版保留门）：operator order 首次 filled、替代 owner 的 `_until_recovered` 都从新进程启动便套用默认8秒；transport-loss 的 `communicate(timeout=8)` 也包括 Nautilus 导入和启动故障。这里尚未进入热进程动作等待。复用 `_COLD_START_TIMEOUT_SECONDS=20`，不改变 `_until` 默认、`bufsize=0` 或 JSON 读取协议。
- `postgres-021-full.log`（新包独立PG门）：候选审批 `_owner_plan` 首次 `equity_history_ready/connected` 等待默认8秒。显式用20秒；准备好后 HTTP 操作期间持续排空 stdout，沿用 `_drain_until_shutdown` 发送 SIGTERM 与原8秒关停界限，不用加时掩盖阻塞。
- 此前本实现者见到的 operator exit 首次filled/替代进程existing读取也是新进程入口；原8秒轮询失败保留。诊断中首个0.002 filled在5.233秒、admission距10秒业务授权截止4.887秒，说明“读取等待”与“业务期限”必须分开。直接入口同样用20秒，交易授权10秒不改，过期拒绝、成交数量和重放拒绝断言原样。
- `final-152-check.log` 完整 trace 已核实：夹具明确把0031降到0029，首次 readiness 处子进程已经 `returncode=1`，不是仍运行的进程等满8秒。结合现行 owner 的0031必需检查与临时SQL探针，这是独立的旧schema启动夹具问题；trace本身只给通用退出，并未输出底层原因文字。已改为现行 head owner 先生成真实 plan，在**另一临时0029数据夹具**写入保留计划，升级同一旧夹具并从现行owner验证恢复。不会让新 owner 在旧schema运行，也不会删除新的保护审计来强行降级。

修改入口计划：`test_bybit_owner_process.py`、`test_bybit_operator_order.py`、`test_bybit_operator_exit.py`、`test_candidate_strategy_approval.py`、`test_bybit_strategy_plan_process.py`。不扩大热进程轮询、HTTP请求、测试审批、业务过期、启动内部2秒或停机界限。不更改成功/拒绝条件。

## 验证状态

主门正在独立运行，本轮不启动 Native/PG进程或整套测试与之竞争。先做脚本语法、ruff、定点静态类型和 diff检查；修正准备好后交协调者按原命令独立正常验证。日志中的历史失败必须保留；新旧两个门分别记，不把尚未重跑的结果写为通过。

## 当前已做的轻量验证

- 五个修改夹具 `ast.parse` exit0；`git show HEAD` 对 `_until`、`_drain_until_shutdown`、order/exit `_approval` 的函数 AST 比较全部相同，验证读取/关停协议及10秒业务授权没有改动。
- `uv run --project python --locked ruff check`、`ruff format --check` 和 `pyright` 对上述五个完整路径均 exit0；类型检查0 errors/warnings，最大文件469行。`git diff --check` exit0。
- 临时 SQLite 纯迁移脚本复现原先夹具的 head→0029（不启动任何 owner）：读回 `0029_strategy_activation`、`revision_is_at_least(..., "0031_native_protection_history") == False`，exit0。该旧夹具不能满足当前 owner 门，不能通过延长轮询修正。

已实现的迁移夹具把现行 owner 产生的计划（有意保存旧版缺 `regime_evidence` 形状）、原 session/config 和 generation 写入另一临时0029账本，再升级**同一个旧账本**并实际启动新 owner。断言原计划字节、代次、初始保护历史为空；随后原信心过滤、cooldown/hysteresis、原 selected_at_ms 和无命令断言保留。没有在新owner启动旧schema，也没有删除审计记录来降级。

机器证据：[native-fixture-timing-2026-12-03.json](evidence/native-fixture-timing-2026-12-03.json)。历史旧门（3 failed/1103 passed/60 skipped）、新包PG门（1 failed/87 passed/2 skipped）分别保留失败。修正前现行全门已结束：**exit1，1 failed /1126 passed /77 skipped，788.86秒**，唯一失败是上述旧schema恢复夹具。该回执收集的是修正前夹具，不能当作修正后验证；完整trace已逐行检查。修正后 Native/PG正常运行结果由协调者独立追加；实现者未为此启动重型测试或改业务时间。源码二进制与策略数值不变。

## 协调者独立正常验证（单列）

协调者在普通 Host 探针环境实际运行修正后的 `test_native_strategy_plan_restores_the_incumbent_and_filters_low_confidence`，**exit0，1 passed in 3.18s**；真实回执 `T/fixture-152-upgrade-confirmation.log`。这覆盖0029→0030选择回填→0031→**同一旧账本**由新owner启动恢复，原代次/计划和信心过滤条件保留。该结果只归属于此定点验证，不把尚在运行的全门视为通过。

## 独立重跑入口与保留条件

协调者可按原回执正常命令先复验 `test_candidate_strategy_approval.py` 的 PG 参数和旧回执三项进程测试，再独占全门；实现者没有重复启动这些重型测试。历史 standalone 门若复验，只应用直接对应的 `test_bybit_owner_process.py` / `test_bybit_operator_order.py` 冷启动夹具修正；新0031迁移夹具属于新包门，不向旧包推定兼容。

原8秒 `_until` 默认仍保留；`_drain_until_shutdown` 的90秒捕获上限和8秒SIGTERM确认都未改；HTTP原2/5秒、业务授权10秒、内部 native startup 2秒、成功/拒绝与成交数量断言不变。新的20秒只在明确的新进程确认入口使用。无法在时限内满足原成功条件仍须失败，不能按“启动慢”自动重试通过。


协调者对相同的 47 个 CI 选择项使用另一个 PostgreSQL 17 实例复跑，退出 0，88 passed、2 skipped，耗时 303.89 秒。两个跳过属于 SQLite 上没有物理 PG 租约的测试。独立审查逐项核对五个夹具原有的 173 个断言和三个新增断言，测试审批的 10 秒有效期保留。六个 wheel 中的全部 334 个包文件（含迁移资源）与相应源码字节一致。
