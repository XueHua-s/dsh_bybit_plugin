# DSH alpha 渠道 Bundle 生命周期复验

2026-11-25。npm `latest` 和 `next` 均指向 `0.2.2-rc.5`，`alpha` 指向 `0.2.3-alpha.2`。后者要求 Node.js 24.22.3 或更高的 24.x，或至少 26.13.1。使用单独目录中的官方 npm 包和 Node.js 24.22.3，分别核对 npm SHA-512 完整性和 Node.js 官方 SHA-256。 [npm 渠道](https://registry.npmjs.org/-/package/@deepseek-ai%2Fdsh/dist-tags) · [官方发布说明](https://github.com/deepseek-ai/deepseek-harness/releases/tag/dsh-v0.2.3-alpha.2)

| 命令或检查 | 退出码 | 结果 |
| --- | --- | --- |
| 临时 npm 安装后的 `dsh --version` | 0 | `0.2.3-alpha.2`。 |
| `node apps/dsh-plugin/scripts/plugin-manager-smoke.ts`，`DSH_BIN` 指向临时官方 CLI，PATH 优先使用临时 Node 24.22.3 | 0 | CLI 安装 1.4.5、升到 1.4.6、降回 1.4.5 并卸载。官方 Host Plugin Manager 拒绝缺少 Bundle 声明的 1.4.7，恢复到 1.4.6，随后卸载。 |
| 活动和持久状态 | 0 | 验证 Host 注册的工具和六个 Skill、升级后的 Skill 内容，以及模拟的 Testnet 和 Live 凭证、OAuth、交易状态、观察列表与研究记录哈希。交易所请求数为 0。 |
| `pnpm --dir apps/dsh-plugin pack`、解包核验与 `gitleaks dir --redact=100 --no-banner` | 0 | 1.4.5 归档含 `dsh.bundle.patch` 指向的 patch 及 Host 和 Client 入口。未打入 `.env`、凭证、OAuth 或用户状态文件，扫描未发现泄漏。抽样归档 SHA-256 为 `0fc797388d0ee371c38b990947801e8d3dad2c6fb6c79aede81f4193fb6ee640`。 |

官方 alpha 文档继续使用 `dsh.bundle.patch` 声明，由管理器负责加载和 Profile 生命周期。本次使用临时 SDK Profile。真实账户操作和用户部署 Profile 的验收仍待完成。 [官方 Plugin Manager 文档](https://github.com/deepseek-ai/deepseek-harness/blob/dsh-v0.2.3-alpha.2/packages/boot/plugin-manager/README.md)
