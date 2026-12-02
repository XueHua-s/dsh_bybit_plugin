# DeepSeek Harness 的 Bybit Quant 插件

将归档保存在长期保留的目录，再从 DeepSeek Harness 的「插件」面板安装。Profile 会记录归档路径。打开「Bybit → 设置 → 使用 Bybit OAuth 连接」并选择子账户。新安装默认使用 Testnet。主网交易需要独立的原生执行进程和明确审批。

六项内置技能提供中英文使用说明。可以提出市场分析、策略假设、历史回测、组合风险、算法仓库审查或环境状态检查，也可以在 DSH 中按注册名称调用相应技能。

## 复核一项研究决策

打开「Bybit → AI 研究团队」，按任务 ID 查看结果。1.5.1 的普通研究先冻结组合经理的提案和七份分析报告，第九位研究员读取这份快照，写出反方理由、价格阈值和观测期限。后续有符合时间要求的观测时，可以从面板打开来源任务。这里展示的是价格毛变动。策略能否进入交易审批，由研究 CLI 另行核对原生成交、费用、资金费和相对现金及固定敞口的净收益。

## 备份仪表盘状态

在已安装的 Bundle 目录中运行以下命令，Node.js 版本需为 22.19 或更高。将 `STATE_FILE` 设为 Host 状态文件的绝对路径，将 `BACKUP_FILE` 设为备份文件的目标路径。

```sh
npm run backup -- create "$STATE_FILE" "$BACKUP_FILE"
npm run backup -- restore "${BACKUP_FILE}.manifest.json"
```

省略 `BACKUP_FILE` 会保存到 `$STATE_FILE.bak`。恢复命令会先校验内容，再替换清单中记录的状态文件。面板上一次保存的内容位于 `$STATE_FILE.previous`。如果备份中断，请将清单与旁边的 `.manifest.json.work` 目录一起保留，直到下一次备份成功。原生交易数据库使用单独的迁移和恢复流程。[平台使用手册](https://github.com/XueHua-s/dsh_bybit_plugin/blob/codex/bybit-ai-quant-sdd/README.zh-CN.md) · [English guide](README.md)
