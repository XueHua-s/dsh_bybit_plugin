# 离线强化学习基线验收

实现表格 Double Q-learning。策略使用延迟可见的收益率分箱和上一目标敞口，每个窗口训练后冻结两套动作价值表，再通过现有 Nautilus 回放与空仓、固定敞口基线比较。训练代理使用开盘间收益、换仓成本和已结算资金费。评估使用原生模拟订单、费用和成交。报告保留训练截止时间、策略表、目标序列及完整原生轨迹。[设计](../features/DESIGN_OFFLINE_REINFORCEMENT_LEARNING.md) · [操作手册](../../docs/runbooks/strategy-research-approval.md#evaluate-a-reinforcement-learning-policy) · [Double Q-learning 论文](https://proceedings.neurips.cc/paper_files/paper/2010/hash/091d584fced301b442654dd8c23b3fc9-Abstract.html)

从已验收的真实 BTCUSDT／ETHUSDT 公共 Testnet 归档提取 BTCUSDT 小时行情及资金费。用默认参数对 400 根归档做七个窗口评估，结果如下。

| 窗口 | 策略模拟成交 | 策略净收益 | 空仓净收益 | 固定敞口净收益 |
| --- | ---: | ---: | ---: | ---: |
| 开发，90 小时 | 11 | −0.11155% | 0% | −0.02635% |
| 样本外，60 小时 | 4 | −0.52347% | 0% | −0.50024% |
| 滚动，4 × 30 小时 | 0 | 每窗 0% | 每窗 0% | −0.52209% 至 +0.38731% |
| 连续原生，270 小时 | 33 | +0.00518% | 0% | −0.46705% |

样本外表现低于两个基线。报告标为仅研究，不生成交易审批。两次离线输出字节一致。归档 SHA-256 为 `a1e47c00304b6e601b69068df70fed371afe51b123d87085dcfd0e0c1d2a3f0c`，报告文件 SHA-256 为 `c0fc25237af826459cd96c891c50aa2ec12f852a76dca864bb377e84f1f0d960`。

| 命令或验收 | 退出码 | 结果 |
| --- | ---: | --- |
| `uv run --project python --locked pytest -q -x --tb=short python/apps/quant-engine/tests/test_research_rl.py` | 0 | 2 项通过。测试核实成本与资金费影响、冻结训练截止时间，以及改动后段行情只影响之后的滚动拟合。 |
| `uv run --project python --locked ruff check python/apps/quant-engine python/packages` 和 `uv run --project python --locked pyright python/apps/quant-engine python/packages` | 0 | Ruff 通过，Pyright 无错误或警告。 |
| `uv sync --project python --locked --all-packages --all-groups --no-editable --offline`，安装版 `quant-engine-rl-study schema`、两次 `study` 及 `cmp` | 0 | 锁定 wheel 运行于临时 macOS 沙箱，使用空环境和临时主目录，文件白名单允许 wheel 和归档。独立探针确认网络连接及仓库内容读取均被拒绝。初次沙箱运行因解释器路径规则和系统启动权限被拒，修正后完整重跑。 |
| 安装版 `quant-engine-rl-study study`，4096 根 K 线合成边界探针 | 0 | 完成五个窗口，最长连续窗口为 3966 小时，报告约 1.60 MB。 |
| `NX_DAEMON=false NX_ISOLATE_PLUGINS=false pnpm run check && git diff --check` | 0 | 配对与强化学习切片验证，972 项通过，43 项 PostgreSQL 用例按配置跳过。另有 43 项 PostgreSQL 独立验收。 |

前向模拟盘和交易所验收另行验证。
