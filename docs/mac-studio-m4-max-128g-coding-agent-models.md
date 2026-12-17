# Mac Studio M4 Max 128GB 本地 Coding Agent 模型选型与升级指南

> 适用硬件：**Mac Studio (Apple M4 Max · 128GB 统一内存 · 546 GB/s 带宽)**  
> 适用场景：**写代码 / 跑 Coding Agent**（`omp`、`OpenCode`、`Claude Code`、`Codex`、`Pi`）  
> 核心痛点：`Qwen4-35B-A3B` 在 Splash 下能跑 ~300 tok/s，但仅 ~3B 激活参数，复杂重构、跨文件调试与严格工具调用时智商上限明显不足。

---

## 1. 选型总览：速度 vs 编码智商矩阵

128GB 统一内存的瓶颈不在容量而在**内存带宽（546 GB/s）与每 Token 激活参数量**。下表按「改动成本从低到高、编码能力从弱到强」排列：

| 方案 / 模型 | 总参 / 激活 | 推荐量化与内存峰值 | 推理引擎 | 预期速度 (M4 Max) | Coding Agent 定位 |
| :--- | :--- | :--- | :--- | ---: | :--- |
| **Qwen4-35B-A3B（升级量化）** | 35B / 3B | `UD-Q6_K_XL` / `UD-Q8_K_XL` (~36–62 GB) | Splash + DFlash2 | ~220–280 tok/s | 极速日常 / `smol` 子代理；先榨干本体精度 |
| **Qwen3.8-Flash-Next（主力首选）** | 125B / 6B (+51B PLE) | `Q4-PLE8` (~81 GiB) / `Q5-PLE8` (~90 GiB) | **Splash + DFlash2** | **~100–130 tok/s** | **128GB 最佳平衡点**：原生 Splash + 245K 长上下文不掉速 |
| **Ornith-1.5-122B** (`Qwen3.5-122B-A10B`) | 122B / 10B | `UD-Q4_K_XL` / MLX 4-bit (~75–85 GiB) | Splash + DFlash2 | ~60–115 tok/s | Splash 内大激活备选，长文/重构风格不同，架构旧一代 |
| **MiniMax-M2.7（编码专项强项）** | 230B / 10B | `UD-IQ3_S` (~84 GB) / `UD-IQ4_XS` (~108 GB) | oMLX / llama.cpp | ~40–55 tok/s | **纯代码 / Agent 专项第一梯队**（SWE-Pro / Terminal-Bench 强），无视觉 |
| **DeepSeek-V4-Flash (`ds4f-q2`)** | 284B / 13B | `ds4f-q2` (~81 GiB) + DSpark | **ds4 (DwarfStar)** | ~35–45 tok/s | 见本仓库 [`ds4/README.md`](../ds4/README.md)，无需拉爆 125GB 内存上限 |
| **DeepSeek-V4.1-Flash (`STQ-1.75bpw`)** | 763B (552B+196B Engram) | `STQ-1.75bpw` (~108 GiB) + DSpark | **Sushi** | ~45–58 tok/s | 本地推理智商天花板（原版 AA Index ~40.6），≤2-bit 有量化损耗风险 |

> **不建议为“变聪明”而切换的 Splash 模型**
> - **`Qwen3.8-27B`（稠密）**：仅在少数百科/科学知识题（如 GPQA）略高，绝大多数 Coding / Agent 基准反而落后于 `Qwen4-35B-A3B`，且 64K+ 长上下文掉速严重。
> - **`Flint 1.1` / `Inkling-2-Mini`**：均为轻量小激活模型，主打极致速度而非复杂架构推理。

---

## 1.5 ≥100 tok/s 红线筛选（速度优先场景）

若把「**≥100 tok/s**」设为硬门槛（交互延迟敏感、Agent 高频工具调用、并发多会话），M4 Max 的 546 GB/s 带宽下能留下的只有 **1 个真正升级 + 1 个本体拉满**：

| 达标模型 | 引擎 | 速度 (M4 Max 128GB) | 结论 |
| :--- | :--- | ---: | :--- |
| **`Qwen3.8-Flash-Next`** (`Q4-PLE8` / `Q5-PLE8`) | **Splash + DFlash2** | **~100–130 tok/s**（245K 上下文仍 >100） | **唯一达标升级**：125B/6B 激活，智商高于 Qwen4-35B，且能守住 100+ tok/s |
| **`Qwen4-35B-A3B`** 升 `UD-Q6_K_XL` / `UD-Q8_K_XL` | **Splash + DFlash2** | **~220–280 tok/s** | 榨干本体精度 + `--kv-format bf16` + 开 reasoning |

**红线以下直接淘汰**（物理带宽决定过不了 100 tok/s）：

- `MiniMax-M2.7`（~40–55 tok/s）
- `DeepSeek-V4 / V4.1-Flash`（~35–58 tok/s）
- `Qwen3.8-27B` 稠密（Splash ~74–92 tok/s）
- `Ornith-1.5-122B`（~60–115 tok/s，只有高命中代码能压线破百，长上下文掉速，优先级不如 Flash-Next）

> **结论**：≥100 tok/s 约束下，128GB M4 Max 的本地智商天花板就是 **`Qwen3.8-Flash-Next` + Splash**。若它仍不够聪明，本地暂无解，只能靠 `omp` 角色路由把难题切云端（见 §3.3）。

---

## 2. 阶梯升级实操与启动参数

### 阶段 0：先排除 `Qwen4-35B-A3B` 自身被配置拖后腿（5 分钟验证）

128GB 机器跑 Q4_K_M / Q4_K_S 且开 INT8 KV Cache，会明显损失长上下文下的精确编辑能力（如 `oldString` 匹配失败、工具 JSON 漂移）：

1. **优先 GGUF 高量化，避免 4-bit MLX**：Splash 官方实测 `mlx-community/Qwen4-35B-A3B-4bit` 在长思考任务中更容易出现 token-cap 超时和思考死循环；推荐改用 Unsloth 高精度 GGUF（`UD-Q6_K_XL` / `UD-Q8_K_XL`）或 `RadixArk/Qwen4-35B-A3B-NVFP4`。
2. **强制 BF16 KV Cache**：Coding Agent 上下文很容易超过 32K，必须开启 `--kv-format bf16`。
3. **确保没关 Reasoning**：不要传 `"reasoning_effort": "none"`（此前基准脚本为测吞吐关闭了 thinking，实战写代码应开启）。

```bash
splash serve \
  --model unsloth/Qwen4-35B-A3B-GGUF:UD-Q6_K_XL \
  --kv-format bf16 \
  --max-context 128K \
  --idle-release 30m \
  --persistent-cache
```

---

### 阶段 1（推荐首选）：留在 Splash 升级 `Qwen3.8-Flash-Next`

`Qwen3.8-Flash-Next` 是目前 128GB 上**唯一同时满足「4–5 bit 低量化损耗 + 100+ tok/s + 原生 Splash/DFlash2 + 256K 长上下文」**的编码主力。Splash 会将 51B 的 N-gram PLE 查找表留在 SSD 按行流式读取，常驻内存只放主干专家权重。

推荐直接使用社区为 128GB Mac + Splash 定制分包的 [`Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF`](https://huggingface.co/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF)（自动拉取匹配草稿 `incoai/Qwen3.8-Flash-Next-DFlash2`）：

#### 方案 1A：`Q4-PLE8`（默认推荐，免改系统内存上限）
- 峰值 Metal 内存：~80.9 GiB（下载 136.9 GB，4-bit 主干 + Q8 PLE 表）
- 适合日常边跑 Coding Agent 边开 IDE / Docker / 浏览器

```bash
splash serve \
  --model Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q4-PLE8 \
  --kv-format bf16 \
  --max-context 128K \
  --idle-release 30m \
  --persistent-cache
```

#### 方案 1B：`Q5-PLE8`（更高代码精度，KLD 比 Q4 降低约 1/3）
- 峰值 Metal 内存：~90.3 GiB（下载 147.0 GB，5-bit 主干 + Q8 PLE 表）
- 需调高 macOS GPU 显存锁定上限（重启后失效）：

```bash
# 查看当前上限
sysctl iogpu.wired_limit_mb

# 调高至 108 GB (110592 MB)
sudo sysctl iogpu.wired_limit_mb=110592

# 启动服务（纯写代码可加 --language-only 省去视觉投影器）
splash serve \
  --model Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q5-PLE8 \
  --kv-format bf16 \
  --max-context 128K \
  --language-only \
  --idle-release 30m \
  --persistent-cache
```

> **提示（oMLX 联动）**：如果习惯用 oMLX 管理模型列表和监控面板，可在 oMLX 的 **Settings → Integrations → External engines** 中指向 Homebrew 安装的 `splash` 可执行文件，并对 GGUF 模型开启 `Use external engine`，即可同时享受 oMLX 面板与 Splash DFlash2 速度。

---

### 阶段 2（纯代码/Agent 专项）：`MiniMax-M2.7`（230B / 10B 激活）

当 `Qwen3.8-Flash-Next` 在多步工具链、跨仓库定位 Bug 时仍力不从心，且你不需要视觉输入，可以切到 `MiniMax-M2.7`（Apache 2.0，SWE-Pro 56.2% / Terminal-Bench 2 57%）。Splash 暂不支持该架构，需使用 **llama.cpp (`llama-server`)** 或 **oMLX**。

#### 方案 2A：`UD-IQ3_S`（~83.6 GB，稳定留余量，推荐起步）
```bash
# 使用 llama.cpp 启动 OpenAI 兼容服务（端口 8081，避免与 Splash 8000 冲突）
llama-server \
  -hf unsloth/MiniMax-M2.7-GGUF:UD-IQ3_S \
  --host 127.0.0.1 --port 8081 \
  --ctx-size 65536 \
  --flash-attn on \
  --cache-type-k q8_0 --cache-type-v q8_0 \
  --jinja \
  -ngl 99
```

#### 方案 2B：`UD-IQ4_XS`（~108 GB，4-bit 更高精度，极限压榨 128GB）
```bash
# 需关闭重型桌面软件并调高 wired limit
sudo sysctl iogpu.wired_limit_mb=115000

llama-server \
  -hf unsloth/MiniMax-M2.7-GGUF:UD-IQ4_XS \
  --host 127.0.0.1 --port 8081 \
  --ctx-size 32768 \
  --flash-attn on \
  --cache-type-k q8_0 --cache-type-v q8_0 \
  --jinja \
  -ngl 99
```

> 若使用 **oMLX**，可直接拉取 4-bit MLX 版（如 `MiniMax-M2.7-ConfigI-MLX`）并在界面中将上下文设在 `65536` 以内。

---

### 阶段 3（重度架构/复杂 Debug 天花板）：DeepSeek V4 / V4.1 Flash

适合需要更强全局推理的复杂排障场景，提供两条已验证路径：

1. **保守稳妥路线 — `ds4` (DwarfStar) + `DeepSeek-V4-Flash (ds4f-q2)`**
   - 内存占用 ~81 GiB，生成 ~35–45 tok/s，完整编译、按需启停脚本、`claude-ds4` 与 `ds4-agent` 接入已收录于本仓库 [`ds4/README.md`](../ds4/README.md)。
2. **极限性能路线 — `Sushi` + `DeepSeek-V4.1-Flash (STQ-1.75bpw)`**
   - 利用 1.75-bit Trellis 量化 + DSpark 投机采样，代码实测 ~45–58 tok/s，99.6% 专家命中内存，但需要吃满 108+ GB 内存且存在极低比特量化幻觉风险：

```bash
brew install beamivalice/tap/sushi
sushi pull deepseek-v4.1-flash

# 必须调高 GPU 与用户态锁定内存上限（重启失效）
sudo sysctl iogpu.wired_limit_mb=125000 \
  vm.global_user_wire_limit=131072000000 \
  vm.user_wire_limit=131072000000

sushi serve \
  --model ~/.sushi/models/beamster/DeepSeek-V4.1-Flash-1017-Sushi-STQ-1.75bpw \
  --ssd-budget-gb 108
```

---

## 3. Coding Agent 接入与调优配置

### 3.1 Splash 一键拉起主流 Coding Agent（零配置）

启动 `splash serve`（默认监听 `http://127.0.0.1:8000`，同时提供 OpenAI 与 Anthropic 协议）后，另开终端直接运行：

```bash
splash opencode   # OpenCode
splash claude     # Claude Code (走 Splash 原生 Anthropic Messages 接口)
splash codex      # OpenAI Codex CLI
splash pi         # Pi Agent
```

若服务端改了端口，附带 `--port <PORT>` 即可。

---

### 3.2 接入 OpenCode（`~/.config/opencode/opencode.json`）

> **关键坑点**：务必显式配置 `limit.input` 与 `limit.context` 一致，否则 OpenCode 可能在 ~49K tokens 就提前触发压缩（compaction），白白丢弃代码上下文。

```json
{
  "$schema": "https://opencode.ai/config.json",
  "model": "splash/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q4-PLE8",
  "provider": {
    "splash": {
      "name": "Splash Local (M4 Max 128GB)",
      "npm": "@ai-sdk/openai-compatible",
      "options": {
        "baseURL": "http://127.0.0.1:8000/v1",
        "apiKey": "splash-local"
      },
      "models": {
        "Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q4-PLE8": {
          "name": "Qwen3.8-Flash-Next Q4-PLE8 (Splash)",
          "tool_call": true,
          "reasoning": true,
          "limit": {
            "context": 131072,
            "input": 131072,
            "output": 32768
          }
        }
      }
    }
  }
}
```

> 模型 ID 需与 `curl http://127.0.0.1:8000/v1/models` 返回的 `id` 字段严格一致；如需切到 `llama-server`（MiniMax-M2.7），将 `baseURL` 改为 `http://127.0.0.1:8081/v1` 并替换对应 `model id`。

---

### 3.3 接入 `omp`（`~/.omp/agent/models.yml` + `config.yml`）

结合本仓库 [`coding-agents/omp/ReadMe.md`](../coding-agents/omp/ReadMe.md) 的多角色路由体系，最推荐**本地 + 云端混合分工**，避免在 128GB 内存里强行常驻两个 80GB+ 模型导致 OOM：

- `default` / `smol`：跑本地 **Splash**（`Qwen3.8-Flash-Next` 或 `Qwen4-35B-A3B`），负责日常编码、仓库检索（`scout`）、高频小修改，零 API 成本且 100–250+ tok/s。
- `slow` / `plan`：保留云端旗舰（如 Claude / GPT / Gemini）或按需切本地重型模型（MiniMax-M2.7 / DeepSeek V4.1），专门处理架构拆解与疑难 Bug。

**`~/.omp/agent/models.yml` 片段**：
```yaml
providers:
  splash:
    baseUrl: http://127.0.0.1:8000/v1
    api: openai-completions
    auth: none
    models:
      - id: Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q4-PLE8
        name: Qwen3.8-Flash-Next Q4-PLE8 · Splash
        reasoning: true
        contextWindow: 131072
        maxTokens: 32768
        input: [text, image]
```

**`~/.omp/agent/config.yml` 角色映射示例**：
```yaml
modelRoles:
  default: splash/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q4-PLE8
  smol: splash/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q4-PLE8
  slow: magpie/codex/gpt-6-luna   # 复杂架构/疑难排障走云端；纯离线可改指向本地 llama-server/ds4
  plan: magpie/codex/gpt-6-luna
defaultThinkingLevel: high
```

---

### 3.4 接入 Claude Code（独立隔离脚本）

如果不用 `splash claude`，也可以复用 [`ds4/README.md`](../ds4/README.md) 的独立配置目录模式，避免污染官方 OAuth 登录态：

```bash
export CLAUDE_CONFIG_DIR="$HOME/.splash/claude_config"
export NO_PROXY="127.0.0.1,localhost,$NO_PROXY"
unset ANTHROPIC_AUTH_TOKEN
export ANTHROPIC_API_KEY="splash-local"
export ANTHROPIC_BASE_URL="http://127.0.0.1:8000"
export ANTHROPIC_MODEL="Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q4-PLE8"
export CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC=1
export CLAUDE_STREAM_IDLE_TIMEOUT_MS=600000
claude "$@"
```

---

## 4. 128GB 内存管理与防坑清单

| 维度 | 实践建议 | 原因 |
| :--- | :--- | :--- |
| **GPU 显存上限 (`sysctl`)** | 默认 ~96 GB；跑 `Q5-PLE8` 设 `110592`；跑 `MiniMax IQ4` 设 `115000`；跑 `Sushi 1.75bpw` 设 `125000` | `sysctl` 重启后重置；未调高直接加载 90GB+ 模型会 OOM 或触发严重 Swap 掉速 |
| **禁止双大模型常驻** | 不要同时让 Splash (81GB) 与 ds4/llama-server (81GB) 驻留内存 | 建议用 `--idle-release 10m` 或启停脚本按需释放 |
| **长上下文 KV 精度** | Splash 上务必加 `--kv-format bf16`；`llama-server` 至少 `q8_0` | INT8/Q4 KV 在 64K+ 代码上下文中容易导致精准 patch (`oldString`) 失败 |
| **采样参数** | Coding Agent 推荐 `temperature=0.2~0.6`（思考模型按官方推荐 `1.0 / top_p=0.95 / top_k=20` 并开 reasoning） | 盲目贪婪 (`temp=0`) 在部分推理模型上易诱发重复循环 |
| **离线 / 异地调用** | 配合 `caffeinate -dis &` + Tailscale 远程接入 | 参考 [`LMStudio/ReadMe.md`](../LMStudio/ReadMe.md) |

---

## 5. 推荐落地路径

1. **第一步（马上试）**：在 Splash 上切 `Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF:Q4-PLE8` + `--kv-format bf16`，用 `splash opencode` / `splash claude` 或接入 `omp` 跑一天真实任务。
2. **第二步（嫌 Q4 细节还不够稳）**：调 `iogpu.wired_limit_mb=110592` 升级到 `Q5-PLE8`。
3. **第三步（需要更强纯代码代理能力）**：切 `llama-server` / `oMLX` 试 `MiniMax-M2.7` (`UD-IQ3_S`)，或直接启用本仓库已配好的 [`ds4`](../ds4/README.md) 跑 `DeepSeek-V4-Flash`。
4. **终局体验**：**本地主力 (`Qwen3.8-Flash-Next`) 处理 80% 高频编码 + 云端旗舰兜底 20% 架构设计与硬核排障**（通过 `omp` 的 `default`/`slow` 角色路由自动分流）。

---

## 参考链接与本仓库关联文档

- 本仓库 Splash 性能实测与排障：[`llm-bench-splash-test/ANALYSIS.md`](../llm-bench-splash-test/ANALYSIS.md) · [`LMStudio/DFlash2_Speculative_Decoding_指南.md`](../LMStudio/DFlash2_Speculative_Decoding_指南.md)
- 本仓库 DeepSeek V4 Flash (`ds4`) 完整部署：[`ds4/README.md`](../ds4/README.md)
- 本仓库 Coding Agent 配置：[`coding-agents/`](../coding-agents/README.md)（[`omp`](../coding-agents/omp/ReadMe.md) · [`OpenCode`](../coding-agents/OpenCode/ReadMe.md) · [`ClaudeCode`](../coding-agents/ClaudeCode/ReadMe.md)）
- 上游项目：[incoai/splash](https://github.com/incoai/splash) · [Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF](https://huggingface.co/Vardaan97/Qwen3.8-Flash-Next-Splash-GGUF) · [antirez/ds4](https://github.com/antirez/ds4) · [beamivalice/sushi](https://github.com/beamivalice/sushi)
