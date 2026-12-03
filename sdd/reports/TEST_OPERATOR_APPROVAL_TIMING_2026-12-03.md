# 独立测试夹具：逐轮创建原 10 秒操作授权

2026-12-03，selection_study；仅 W `python/apps/quant-engine/tests/test_bybit_operator_order.py` 的一个 for 与本记录，不改产品、版本、wheel、CI、账户权限或资金。

改前 tuple 在进入第一轮前就调用两次 `_approval()`，第二份 10 秒授权因此承受第一轮 existing 进程的启动、观察与退出耗时。该构造时序可由代码直接证明；原失败日志没有逐份签发/消费时间，不能据此断定它就是原失败的唯一原因，也不能排他归为环境负载或产品问题。

最小设计：遍历原 `(limit, result)` 两对，在各自 `_process` 前新调用 `_approval(limit=limit)`。价格仍为 `10000` / `10000.1`，期望仍为 existing / refused；10 秒授权、20 秒观察、IOC/原生成交/稳定单据/保护/停机与最终唯一 filled 记录等断言全部保留。自身启动仍消耗本轮原 10 秒有效期，不加业务时限或重试。

实际验证（正常 W repo cwd）：

- `python/.venv/bin/python -m pytest -q python/apps/quant-engine/tests/test_bybit_operator_order.py::test_operator_order_fills_through_native_owner_and_cannot_replay`：exit 0，`1 passed in 19.89s`。该时长是三个原生进程轮次合计，不能与单份授权的 10 秒业务有效期等同；原各轮保护、成交、单据和最终唯一 filled 记录断言均真实执行。
- `python/.venv/bin/ruff check`、`ruff format --check` 仅此文件及 `git diff --check`：各 exit 0。
- 对当前文件与 HEAD 原件作精确替换比较，差异仅 for 的值 tuple 与循环内签发一行；其余源码和期限原字节保留。

原始日志在 `$EVIDENCE/operator-approval-fixture/`。机器回执 `sdd/reports/evidence/operator-approval-fixture-timing-2026-12-03.json` 记录命令、exit、日志/source SHA 和因果限制。

独立复核由另一人负责。未启动 PG、模型、Chrome、真实账户或全门，没有并行 build、产品/归档/wheel/版本变更或提交推送；此定点通过不追改原失败回执。
