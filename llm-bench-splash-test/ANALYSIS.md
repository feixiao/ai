# 深度分析：为什么"慢"，以及如何拿到最佳性能

## 一、问题定位

你列出的模型配置：

```
Qwen3.8-27B      unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_M    mlx-community/Qwen3.8-27B-4bit
Qwen3.6-35B-A3B  unsloth/Qwen3.6-35B-A3B-GGUF:UD-Q4_K_M  mlx-community/Qwen3.6-35B-A3B-4bit
```

这是 llm-bench.io 网站上的模型对照表——**三列代表同一模型的不同推理格式**：
1. **GGUF 格式** (llama.cpp / Splash 都支持)
2. **MLX 4-bit 格式** (MLX 引擎专用)
3. **各引擎下的实际表现**

**如果跑出来的速度远低于文档预期，99% 的原因是：你在使用 LM Studio 时没有启用 Splash 引擎。**

## 二、速度对比矩阵 (同硬件，不同引擎)

以 M5 Pro (16-core GPU, 48GB) 为例：

| 引擎 | 后端 | Qwen3.8-27B | Qwen3.6-35B-A3B | 差距 |
| --- | --- | ---: | ---: | --- |
| llama.cpp | Metal 默认 | 16 tok/s | 66–69 tok/s | 基线 |
| llama.cpp | Metal + MTP | 27 tok/s | — | 27B 快 1.7× |
| **Splash** | **专用 Metal 内核** | **74 tok/s** | **175–210 tok/s** | **4.5× ~ 3.2×** |

### 同一硬件，不同代际的差距

| 模型 | M5 Pro (20-core) | M3 Max (40-core) |
| --- | ---: | ---: |
| 27B · llama.cpp | 16 | 17 |
| 27B · Splash | **74** | **92** |
| 35B · llama.cpp | 69 | 66 |
| 35B · Splash | **175** | **209** |

可以看到：**llama.cpp 在 M5 Pro 和 M3 Max 之间几乎没差别**（16→17），因为它是通用 Metal 实现。
**Splash 则在更强的硬件上显著提升**（74→92, 175→209），因为它的内核针对特定 GPU 核心数优化。

## 三、Splash 为什么快？

### 1. 专用 Metal 内核 (预编译)

Splash 不为每个模型做运行时编译。每个支持的模型对应一套 **预编译好的 Metal shader**，
加载时直接将权重转换为对应的内存布局——**零运行时编译开销**。

llama.cpp 的 Metal 后端是通用的，需要对任意模型形状做通用矩阵乘法实现，
有形状匹配的额外开销。

### 2. DFlash2 推测解码 (Speculative Decoding)

每个 Splash 支持的模型配有一个专用的 **DFlash2 draft 模型**。
Draft 模型更快但精度略低，负责"猜测"接下来几个 token，
主模型只验证这些猜测。猜对的 token 一次输出，节省计算量。

llama.cpp 默认不启用推测解码（MTP 需要额外下载 draft 模型，且效果有限）。

### 3. 自动内存规划

Splash 根据模型结构自动决定：
- 哪些层放 GPU
- 哪些放 Neural Engine
- KV cache 的精度 (INT8 vs BF16)
- 激活值的存储格式

llama.cpp 需要手动调参 (`-ngl`, `-np`, `-klm` 等)。

### 4. 前缀缓存复用

Splash 自动复用之前请求的 KV cache。同一篇 prompt 的第二遍处理，
**TTFT (Time To First Token) 从 282ms 降到 38ms** (Qwen3.8-27B, 32K)。

### 5. DFlash2 草稿模型对照表

如果你在 LM Studio 中使用 **Splash 引擎** 加载了 `-Splash` 专用模型，Splash 会自动拉取匹配的 DFlash2 draft 模型。
如果你自行使用 **GGUF** 或 **MLX (`safetensors`)** 主模型，需要手动下载并确保后端与格式严格对应：

| 主模型 (架构) | 草稿模型 (HF) | 适用后端 / 格式 | 文件大小 | 说明 |
| --- | --- | --- | --- | --- |
| `Qwen3.8-27B` (`qwen3_5`, GGUF) | `incoai/Qwen3.8-27B-DFlash2-GGUF` | `llama.cpp` / Splash | ~1.06 GiB (Q4_K_M) | 稠密模型，27B 参数 |
| `Qwen3.8-27B` (`qwen3_5`, MLX) | `incoai/Qwen3.8-27B-DFlash2` | Splash (`safetensors`) | ~3.6 GB (BF16) | 需主模型运行时选 Splash |
| `Qwen3.6-35B-A3B` (`qwen3_5_moe`, GGUF) | `aminya/Qwen3.6-35B-A3B-DFlash2-GGUF` | `llama.cpp` / Splash | 视量化 | MoE 架构 (35B, A3B) |
| `Qwen3.6-35B-A3B` (`qwen3_5_moe`, MLX) | `incoai/Qwen3.6-35B-A3B-DFlash2` | Splash (`safetensors`) | ~1.0 GB (BF16) | 需主模型运行时选 Splash |

**使用方法**：Splash 引擎加载主模型后，在 LM Studio 侧边栏 **Speculative Decoding** 中选择对应的 Draft Model。

> ⚠️ 注意：
> 1. **架构匹配**：`qwen3.8-27b` (`qwen3_5`, `hidden_size=5120`, `layers=64`) 只能用 `Qwen3.8-27B-DFlash2`；`qwen3.6-35b-a3b` (`qwen3_5_moe`, `hidden_size=2048`, `layers=40`) 只能用 `Qwen3.6-35B-A3B-DFlash2`，**不能混用**。
> 2. **格式匹配**：不能将 GGUF 草稿模型配给 MLX (`safetensors`) 主模型；遇到 `No compatible DFlash draft models are indexed for this model.` 时，请参考 [LMStudio/DFlash2_Speculative_Decoding_指南.md](../LMStudio/DFlash2_Speculative_Decoding_指南.md) 排查。

## 四、你的机器上怎么测出真实速度

### 方案 A：LM Studio Bionic (推荐)

```
1. 安装 LM Studio Bionic (1.1.5+) → https://lmstudio.ai/download
2. Settings → Runtime → Download "Splash (Metal)"
3. Settings → Explore → 搜索 incoai/Qwen3.8-27B-Splash 或 incoai/Qwen3.6-35B-A3B-Splash
4. 下载模型 → 新建会话选择模型
5. 用 llm-bench.io 客户端连接 localhost 即可
```

### 方案 B：Splash CLI (不用 LM Studio)

```bash
brew install incoai/tap/splash

# 自动下载模型 + draft，监听 127.0.0.1:8000
splash serve --model unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_M

# 在另一个终端运行 llm-bench.io
curl -fsSL https://llm-bench.io/install.sh | bash
llm-bench --endpoint http://127.0.0.1:8000
```

### 方案 C：验证 llama.cpp 的速度

```bash
# 在 LM Studio 中选择不走 Splash 的普通 GGUF 模型
# 运行同样的 benchmark 对比速度
# 预期 27B ~ 16-17 tok/s, 35B ~ 66-69 tok/s
```

## 五、性能调优参数

如果速度仍不理想，尝试以下参数组合：

| 场景 | 推荐参数 | 说明 |
| --- | --- | --- |
| 日常使用 | 默认 | 自动最优 |
| 上下文 > 32K | `--kv-format bf16` | INT8 KV cache 在超长上下文精度下降 |
| 24GB Mac 跑 27B | `--language-only` | 跳过视觉模型省 2-3GB |
| 极致推理速度 | `--disable-ane` | 关闭 Neural Engine，纯 GPU |
| 多客户场景 | `--max-cache-disk 0` | 关闭 SSD 缓存，腾出上下文空间 |

## 六、结论

**"慢"不是模型的问题，而是引擎的问题。** 同一个 UD-Q4_K_M GGUF 文件：

- llama.cpp → ~16 tok/s (27B) / ~66 tok/s (35B)
- Splash → ~74 tok/s (27B) / ~175 tok/s (35B)

差距 4.5× (27B) 和 3.2× (35B)。LLM 文件的精度和质量完全相同——
区别只在于推理引擎是否针对这个模型做了深度优化。
