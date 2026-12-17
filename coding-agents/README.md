# Coding Agent CLI 统一配置与共享生态

本目录整合了 6 个主流终端 Coding Agent CLI 的配置模板、部署脚本与最佳实践，并将原先分散重复的推荐清单收口为**唯一一份共享文档**与**整机单源同步脚本**：

```text
coding-agents/
├── README.md                  # 本总览：目录导航与整机单源架构
├── RECOMMENDED_SKILLS.md      # 唯一一份精选 Skills 清单（覆盖所有 CLI 差异）
├── RECOMMENDED_AGENTS.md      # 唯一一份精选 Agents 清单（覆盖所有 CLI 差异）
├── sync-shared.py             # Skills / Agents 整机单源软链 + Codex .toml 同步脚本
├── omp/                       # oh-my-pi：多角色分档、预设、Magpie/本地网关配置
├── ClaudeCode/                # Claude Code：本地模型桥接、Session 同步与深度实践
├── OpenCode/                  # OpenCode：LM Studio 配置与远程穿透脚本
├── PiAgent/                   # Pi Agent：多 Provider 与 Gemini Pro 集成
├── CodeBuddy/                 # 腾讯 CodeBuddy：一键适配与安装脚本
└── Antigravity/               # Google Antigravity (agy)：Gemini CLI 适配脚本
```

---

## 1. 各 CLI 子目录入口

| CLI | 子目录 | 适用定位 |
| :--- | :--- | :--- |
| **omp (oh-my-pi)** | [`omp/ReadMe.md`](./omp/ReadMe.md) | Bun + Rust 驱动，原生多角色模型分档（`smol`/`default`/`slow`/`plan`）、`modelPresets` 与并发子 Agent |
| **Claude Code** | [`ClaudeCode/ReadMe.md`](./ClaudeCode/ReadMe.md) | Anthropic 官方 CLI，含 [`TOP_1_PERCENT_CLAUDE_CODE_GUIDE.md`](./ClaudeCode/TOP_1_PERCENT_CLAUDE_CODE_GUIDE.md)、LM Studio 桥接与会话同步 |
| **OpenCode** | [`OpenCode/ReadMe.md`](./OpenCode/ReadMe.md) | 开源 Coding Agent，含 LM Studio 双梯队配置与移动端远程穿透 |
| **Pi Agent** | [`PiAgent/ReadMe.md`](./PiAgent/ReadMe.md) | 极简多 Provider Coding Agent，支持反代网关与 Gemini Pro |
| **CodeBuddy** | [`CodeBuddy/ReadMe.md`](./CodeBuddy/ReadMe.md) | 腾讯 CodeBuddy CLI，一键将通用 Skills/Agents 转为 `.codebuddy/` 格式 |
| **Antigravity (`agy`)** | [`Antigravity/ReadMe.md`](./Antigravity/ReadMe.md) | Google Antigravity / Gemini CLI，适配 1M+ 超长上下文与 MCP |

---

## 2. 整机只维护一份 Skills & Agents

无需在 `~/.claude/`、`~/.codex/`、`~/.omp/`、`~/.agents/` 里反复拷贝维护多份：

```text
Skills 统一汇聚源: ~/.config/magpie/library/skills/ (聚合本地技能与 ~/.agents/skills 等源)
  ├── ~/.claude/skills/*      ── symlink (Magpie 管理)
  ├── ~/.codex/skills/*       ── symlink (Magpie 管理)
  └── ~/.omp/agent/config.yml ── skills.customDirectories 直接挂载 (enableAgentsUser: false)


Agents 唯一真源: ~/.agents/agents/*.md
  ├── ~/.claude/agents        ── symlink
  ├── ~/.omp/agent/agents     ── symlink (OMP 忽略多余字段，模型分档由 config.yml 控制)
  └── ~/.codex/agents/*.toml  ── python3 coding-agents/sync-shared.py 单向生成
```

新增或编辑 `~/.agents/agents/*.md` 后，运行一次即可同步到 Codex 并校验软链与 TOML 语法：

```bash
python3 coding-agents/sync-shared.py --prune
```

---

## 3. 共享精选清单

- **Skills 总表（全栈 / PM / 投资 + 多 CLI 适配）**：[`RECOMMENDED_SKILLS.md`](./RECOMMENDED_SKILLS.md)
- **Agents 总表（全栈 / PM / 投资 + 多 CLI 适配）**：[`RECOMMENDED_AGENTS.md`](./RECOMMENDED_AGENTS.md)
