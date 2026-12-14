# 定期研究进程状态与服务恢复

`ModelReviewSchedule` 仍拥有窗口时序和发布事务。循环可向 `ScheduleWorkerStatus` 报告当前阶段。状态模块绑定 CLI 指定的私有目录和已有计划摘要，用单次原子替换记录最近进展。记录包括相同 PID 的启动时间，用于检测进程消失及 PID 复用。状态的读取验证有界 JSON、计划摘要、时钟新鲜度和本机进程身份。阶段采样同时提供进程 RSS 与累计 CPU 时间。文件只用于显示当前运行状态。窗口执行及恢复的依据仍为数据库中不可改写的提交记录。

`model-schedule --watch` 和 `--status` 接受相同的可选 `--status-directory`。前者在等待、采集、复核、重试及退出时更新观测。后者将当前进程观测附在既有的数据库进度旁。状态不可写时，进程输出固定的诊断并继续已授权的研究工作。SIGTERM 复用既有停止事件与提前退出检查。账簿的既有 SQLite 或 PostgreSQL 排他锁仍先于本次进程开始发出状态。

macOS LaunchAgent 使用锁定环境的绝对入口、私有目录和有限重启频率。异常退出时重启同一个计划。正常停止后可分别检查当前进程记录和持久报告。公共行情和签名反馈的已有运行参数保持兼容，启用签名反馈时复用本机用户的观察套接字。

首次公网试验发现，历史训练记录的特征代码摘要与当前版本不同，进程在取完一窗后才因现有复核校验退出。把原有运行环境比较提为两条路径共用的检查。状态报告明确显示版本兼容性，复核进程在发起公网查询前就核对特征、拟合代码和回放引擎。复验用现有隔离登记流程创建匹配的新研究版本，历史版本可在同版本锁定环境继续使用。

复用原调度 CLI 可避免在服务管理器、第二个 Python 命令和数据库间重复定义恢复规则。单独的状态模块隐藏文件格式、进程探测和刷新细节。服务定义留在既有运维手册中，随同实际安装版验证。

## File Manifest

| 路径 | 职责 |
| --- | --- |
| `python/apps/quant-engine/src/quant_engine/research_model_schedule_status.py` | 当前进程状态的写入、读取和新鲜度检查。 |
| `python/apps/quant-engine/src/quant_engine/research_model_schedule.py` | 记录阶段和到期窗口数，沿用原子发布及正常退出。 |
| `python/apps/quant-engine/src/quant_engine/research_model_review.py` | 复用既有运行环境匹配条件，支持调度启动前检查。 |
| `python/apps/quant-engine/src/quant_engine/research_model_schedule_cli.py` | 可选的状态目录及检查入口。 |
| `python/apps/quant-engine/tests/test_research_model_schedule_service.py` | 进程级故障、恢复及边界验收。 |
| `.github/workflows/ci.yml` | 在 PostgreSQL 组运行同一进程验收。 |
| `docs/runbooks/strategy-research-approval.md`、`README.md`、`README.zh-CN.md` | 常驻服务配置和状态说明。 |
| `sdd/reports/BUILD_REPORT_RESEARCH_WATCH_SERVICE.md`、`sdd/reviews/FINAL_ACCEPTANCE_AUDIT.md` | 验收证据和待办。 |
