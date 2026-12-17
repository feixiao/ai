# llm-bench-splash-test

## 为什么你的模型"慢"？

**核心原因：你用了 LM Studio 默认的 llama.cpp 引擎，而不是 Splash 引擎。**

| 引擎 | Qwen3.8-27B (UD-Q4_K_M) | Qwen3.6-35B-A3B (UD-Q4_K_M) |
|---|---:|---:|
| llama.cpp (LM Studio 默认) | **16–17 tok/s** | **66–69 tok/s** |
| Splash (LM Studio Bionic) | **74 tok/s** | **175–210 tok/s** |

LLM 文件（`unsloth/...:UD-Q4_K_M`）本身不是瓶颈——它们是同一个权重文件。Splash 针对这两个模型做了深度优化：
- 专用 Metal 内核（预编译，无需 Xcode）
- DFlash2 推测解码（专用的 draft 模型）
- 自动内存规划和 KV cache 布局
- 前缀缓存复用 + 并发请求调度

---

## 前置条件

- Mac with Apple Silicon M3 or newer
- macOS 26.4 or later
- Unified memory ≥ 36 GB (推荐 48 GB+)

---

## 快速启动

```bash
# 一行搞定 (Splash CLI)
brew install incoai/tap/splash
splash serve --model unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_M

# 另一个终端跑 benchmark (bench.sh 封装官方 llm-benchmark CLI)
curl -fsSL https://llm-bench.io/install.sh | bash
./llm-bench-splash-test/bench.sh [model_id] [context_option] [thinking_mode]
```

> **约定**: 本仓库的基准测试统一基于官方 `llm-benchmark` CLI（`bench.sh` 是其封装，
> 非交互地回答上下文/思考模式提示）。`bench_200k.py` 仅用于超长上下文吞吐加测。

---

## LM Studio GUI 方式

1. 安装 LM Studio Bionic (≥ 1.1.5) → https://lmstudio.ai/download
2. **Settings → Runtime** → 下载 "Splash (Metal)"
3. **Settings → Explore** → 搜索 `incoai/Qwen3.8-27B-Splash` 或 `incoai/Qwen3.6-35B-A3B-Splash`
4. 下载模型 → 新建会话 → 连接 `localhost` 跑 benchmark

> 这是 Splash 专用格式，不是 GGUF。Splash 会自动下载匹配的 DFlash2 draft 模型。

---

## DFlash2 草稿模型

如果你已使用 GGUF 或 MLX (`safetensors`) 格式，需要确保下载了与主模型及运行后端严格匹配的 DFlash2 草稿模型：

| 主模型 | 草稿模型 (HF) | 适用后端 / 格式 | 说明 |
|---|---|---|---|
| `Qwen3.8-27B` (GGUF) | `incoai/Qwen3.8-27B-DFlash2-GGUF` | `llama.cpp` / Splash (GGUF) | 稠密模型，Q4_K_M 约 1.06 GiB |
| `Qwen3.8-27B` (MLX `safetensors`) | `incoai/Qwen3.8-27B-DFlash2` | Splash (`safetensors`) | BF16 约 3.6 GB，需主模型启用 Splash 引擎 |
| `Qwen3.6-35B-A3B` (GGUF) | `aminya/Qwen3.6-35B-A3B-DFlash2-GGUF` | `llama.cpp` / Splash (GGUF) | MoE 模型 |
| `Qwen3.6-35B-A3B` (MLX `safetensors`) | `incoai/Qwen3.6-35B-A3B-DFlash2` | Splash (`safetensors`) | BF16 约 1.0 GB，需主模型启用 Splash 引擎 |

**使用方法**：
1. 确认草稿模型已完整放入 `~/.lmstudio/models/<owner>/<repo>` 并重启 LM Studio 刷新索引（若 `hf download` 卡住可加 `HF_HUB_DISABLE_XET=1`）。
2. Splash 引擎加载主模型后，在 LM Studio 侧边栏 **Speculative Decoding** 中选择对应的 DFlash Draft Model。
3. 常见报错 `No compatible DFlash draft models are indexed for this model.` 的详细排查见 [LMStudio/DFlash2_Speculative_Decoding_指南.md](../LMStudio/DFlash2_Speculative_Decoding_指南.md)。

---

## 关键参数参考

| 参数 | 默认值 | 作用 |
|---|---|---|
| `--max-memory` | 自动 | 限制 Metal 显存使用 |
| `--idle-release` | 10min | 空闲后释放模型 |
| `--max-context` | 自动 | 上下文长度上限 |
| `--kv-format` | INT8 | KV cache 精度 (INT8/bf16) |
| `--disable-ane` | 自动 | 关闭神经网络引擎 (仅 GPU) |
| `--max-cache-disk` | 自动 (32G) | SSD 缓存上限 (0 关闭) |
| `--persistent-cache` | off | 跨重启保持缓存 |

## 常见问题

### Q: 为什么 Splash 只支持这几个模型？

Splash 的设计理念是 **"为模型构建引擎"** 而非 **"通用引擎跑所有模型"**。每个模型对应专用的 Metal 内核 + 预编译 GPU 代码 + DFlash2 draft，换来的是 2.5-5.3 倍的 decode 速度提升。

### Q: 同一个 GGUF 文件，Splash 和 llama.cpp 能跑同一个模型吗？

能。Splash 直接加载 Unsloth 的 UD-Q4_K_M GGUF 文件，在内存中转换为专用布局，不与 llama.cpp 竞争文件锁。

### Q: Splash 在 LM Studio 里需要独立服务器吗？

不需要。LM Studio Bionic 1.1.5+ 内置了 Splash 后端，在 Settings > Runtime 中下载后直接选择模型即可使用。

---

## 延伸阅读

- [Mac Studio M4 Max 128GB Coding Agent 模型选型与升级指南](../docs/mac-studio-m4-max-128g-coding-agent-models.md)：128GB 内存上从 `Qwen4-35B-A3B` 升级至 `Qwen3.8-Flash-Next`、`MiniMax-M2.7`、`DeepSeek-V4/V4.1-Flash` 的实操启动参数与 Coding Agent 接入配置。
