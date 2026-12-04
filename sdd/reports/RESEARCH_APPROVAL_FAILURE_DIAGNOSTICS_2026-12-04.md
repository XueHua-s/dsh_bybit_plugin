# 审批进程夹具失败诊断

2026-12-04。范围仅本地合成测试与诊断，不改生产保护、经济门槛、超时或重试，不使用账户或外网。

## 原现场与归因边界

预推日志 `evidence/push-final-ssh-keepalive.log` 实测1187 pass / 1 fail：审批回滚测试的第二次 `_forward_report` 返回 protected；pytest将作为断言消息的整个dict缩略，reason未显示。日志started_at_ns对应2026-12-03 16:37:26.735599 UTC，非整点边界。保留的pytest主SQLite有3条evaluation、1条approval、0条paper events；真正的forward proof使用另外的TemporaryDirectory，进程退出后已清理。没有原reason/journal，故**原单次失败根因未知**；不能将时钟、CPU或原生进程时限假设写成已证原因。

协调者原样单项实跑1 passed / 23.63s。本作者保持产品和夹具代码原样，使用只读pytest诊断插件并禁外网实跑同一单项，退出0 / 24.955s，没有保护事件。插件仅观察该测试文件的protect_trial，保存既有领域status和无locals的异常类型/栈；没有替换返回或改变控制流。这两次独立通过不能证明故障已消除。

## 最小诊断修正

已证缺口是失败信息被缩略且临时proof不能复查。仅在测试helper不为complete时，显式显示state / reason / market_issue。仅当调用目标是本用例Path时，将该合成proof SQLite以read-only backup保留到同一pytest私有目录，文件owner-only；备份错误显示类型，不能遮蔽原领域原因。PostgreSQL服务名调用只显示文本，不解析或复制服务资料。成功路径不新增保留文件，既有临时proof生命周期不变。

使用已有stale市场夹具制造真正过期样本，要求保护状态及准确原因、没有封存收益/执行审批，并核对留存SQLite完整性和原journal。原正常审批/拒绝/回滚用例继续执行。该构造反例验证诊断能力，原现场根因仍未知。

## 实测与独立复核

首次诊断修改后，整文件3 passed / 120 warnings / 46.36s，外层退出0。协调者独立审查指出：创建文件后若源打开或backup失败，会遗留空或不完整归档。已采纳，仅用NamedTemporaryFile在本用例目录独占创建0600文件；失败只清理本次取得的文件，保留原reason，清理失败也只显示错误类型。缺失proof源真实触发SQLite OperationalError，现有完整归档保持原样、没有新增损坏文件；服务名调用只生成文本。

最终在禁外网、私有HOME下运行（没有启用私有诊断插件）：

```sh
python/.venv/bin/python -m pytest -q -p no:cacheprovider \
  python/apps/quant-engine/tests/test_research_approval_process.py \
  --basetemp "$PRIVATE_TEST_ROOT/pytest-final-diagnostics" --tb=long
```

**退出0；3 passed / 120 warnings / 31.19s，外层32.469s。** warnings来自原上游Pandas Timestamp.utcnow弃用。新反例实际得到 `state=protected`、`reason=research_market_sample_unavailable`、`market_issue=paper_sample_nonadvancing`；保存的合成SQLite integrity_check为ok，只有原始1条历史evaluation、0条execution command、0条approval，terminal没有forward收益/封存摘要。正常审批、拒绝、恢复和回滚保持通过，成功用例无新增failed-paper-trial归档。

其他实际检查：`python/.venv/bin/ruff check`与`ruff format --check`该测试文件均0；`python/.venv/bin/pyright --project python --pythonpath python/.venv/bin/python`该文件0（0 errors/warnings）；`git diff --check`0；文件359行。最初从根直接运行pyright未指定项目/解释器，退出1、报18项环境/导入错误；使用上述真实Python项目和解释器重跑0，没有为其改代码或放宽类型检查。

私有原始命令/日志位于当轮交付的 `evidence/approval-process-diagnostics-x93lizoe/`；合成SQLite只留在该次测试的私有tmp_path，未复制到交付目录。只读诊断插件及首轮通过日志一并保留，便于协调者在原门复查。没有运行全套、提交、推送或重建包；后续全门和独立复验由协调者执行。

实际改动仅 `python/apps/quant-engine/tests/test_research_approval_process.py` 与本审计工件。**完成的是失败可诊断性修正；原偶发protected的根因没有复现或证实。**

独立复核者检查了 SQLite 备份失败时的清理逻辑，并对最终测试文件重新执行 `uv run --project python --locked pytest -q python/apps/quant-engine/tests/test_research_approval_process.py`。文件 SHA-256 为 `4b9ca189abb1d65310c8f9f5a087ed16fd8180f13357d064d15799b22fb857c0`。3 项通过，120 条上游警告，40.55 秒，退出码 0。对应记录为 `evidence/approval-fence-independent-final.log`。
