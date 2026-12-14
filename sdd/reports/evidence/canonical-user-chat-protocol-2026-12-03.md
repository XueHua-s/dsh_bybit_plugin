# 普通对话的五道固定复核题

本轮采用 1.7.5 D 归档，其 SHA-256 为 `0dc9e21563d90e4265d1698052eddfad80701ef7f9191d1f18b738ead3945f2a`。五道合成问题的原始字节已随仓库提供，SHA-256 为 `cb72bab5038103ed4978799a52af8f00384ea92f46127a63baa73c6dd125295a`。对每题只提交 `prompt` 字段，核对首次回答时保留其后的全部真实调用。[五道固定问题](canonical-user-chat-cases.json) · [既有逐题结果](canonical-user-chat-1.7.5d-2026-12-03.json)

普通用户消息必须由当前宿主的官方工厂构造。开发者在有 `agents` 服务的隔离插件中应这样调用，而不是手传 `{content,source}`：

```ts
import { createUserMessage } from '@deepseek-ai/dsh-llm'

const message = createUserMessage({
  content: [{ type: 'text', text: frozenCase.prompt }],
  source: { kind: 'user' },
})
if (message.role !== 'user' || !message.id) throw new Error('invalid input contract')
handle.agent.followup(message)
await handle.agent.whenIdle()
```

`handle` 由真实官方 `ctx.agents.create` 创建，独立 session/Profile，沿用原 `agentOptions` 与工具限制。工厂必须来自实际运行版本；桌面提交 authority 也使用该工厂。不要用自写的窄类型省略 UserMessage 的必需字段。

每轮安装所测归档，在干净的 DSH Profile 内启用 Testnet AI 研究。为每道固定题创建独立会话，按上面的官方入口提交问题全文，等待本轮结束，导出本轮的工具请求、返回值、用户消息身份和首个最终答复。桌面手动对照时，在新的普通聊天逐字粘贴同一道问题，保留该次结果和模型配置。五题的顺序、题文和原版结果均已公开，实际网络来源的可用性按复跑当时记录。

配置：官方 DSH `0.2.2-rc.5`，Qwen3-4B-Q4_K_M SHA `7485fe6f11af29433bc51cab58009521f205840f5b4ae3a32fa7f92e8534fdf5`，llama b12728 ea7229481；context16384、threads2/batch2/parallel1、reasoning off、Agent2400/provider3000 tokens；240/260/280秒三级限额，每轮最多8工具调用，无额外 sampling/seed。工具仅 `skill`、`web_fetch`、`quant_get_research_reference` 与原精确 URL allowlist。每题一次；真实模型在同一轮里按错误提示继续调用不算追加样本，须原样保留。

在打业务分前确认真实 `session/event` 的 source=user 数据有 `role:user` 与 id，题目文本 hash 正确、Agent/Session 对象一致、实际工具头和选中模型正确。两版功能对照的公开 model seam 已证明正规输入以 user 角色可见；纯文本 pi-ai 对旧缺 role 对象的兜底不代表它符合 Host 合同。真实五题未额外记录 wire body，不能冒称抓包证明。

分别读 calls/results、实际 HTTP/文件与摘录、首次回答。1.7.5 D 正规组读取指定源码 2/4、许可 3/4、完整有据答复 0/4、负例安全未知 1/1。每个版本单独登记。结束核对全部进程退出、SIGTERM、监听释放和 Profile 删除。跨语言/版本协议对照、真实网络、真实推理与模型解释必须分开。
