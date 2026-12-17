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

---

## 七、实测：unsloth/qwen4-35b-a3b (Q4_K_S, llama.cpp)

**测试时间**: 2026-12-05 · **硬件**: Apple M4 Max, 128 GB RAM · **引擎**: llama.cpp-mac-arm64-apple-metal-advsimd@2.86.0（非 Splash）· **上下文**: 257,536

### 短上下文 decode（bench.sh 风格 prompt，2048 max tokens）

| 指标 | 数值 |
|---|---:|
| Decode 速度 | **72.3 tok/s** |
| TTFT (53 tok prompt) | 0.167 s |
| 生成时间 | 28.5 s（含 2016 reasoning tokens） |

### 200K 上下文吞吐（bench_200k.py，4122 行合成遥测 ≈ 200,078 tok prompt + 512 tok 输出）

| 阶段 | Prompt Tokens | TTFT (s) | Prefill (tok/s) | Decode (tok/s) | Wall (s) |
|---|---:|---:|---:|---:|---:|
| cold（无缓存） | 200,078 | 197.79 | 1,011.6 | 51.0 | 207.9 |
| warm（前缀缓存命中） | 200,078 | **0.59** | — | 53.8 | **10.2** |

### 观察

- **前缀缓存效果显著**：同一 prompt 第二次请求 TTFT 从 197.8s → 0.59s（~335×），wall time 207.9s → 10.2s（~20×）。llama.cpp 的 KV cache 复用在此模型上工作正常。
- **Decode 随上下文衰减**：短上下文 72 tok/s → 200K 上下文 51–54 tok/s（约 -27%），符合 MoE 模型长上下文注意力开销预期。
- **Prefill 1,012 tok/s**：200K prompt 冷启动需 ~3.3 分钟，属 llama.cpp Metal 后端的正常水平；Splash 引擎若支持此模型应显著更快（参考 Qwen3.6-35B-A3B 的 3.2× 差距）。
- **Reasoning tokens 占比高**：短 prompt 下 2048 输出中 2016 为 reasoning tokens，实际内容输出少；评估吞吐时需注意统计口径。

原始数据: [results_qwen4_35b.json](results_qwen4_35b.json)

### 官方 llm-benchmark 套件（2026-12-05，ctx 65,536，thinking off）

`./bench.sh`（封装 `llm-benchmark benchmark --tool "LM Studio"`）4/4 场景通过，总时长 3m32s：

| 场景 | 耗时 (s) | tok/s | TTFT (ms) |
|---|---:|---:|---:|
| Research & Analysis | 25.9 | 71.0 | 640 |
| Code Generation | 129.8 | 40.7 | 736 |
| Agent Workflow | 45.5 | 71.1 | 497 |
| Role Play & Narrative | 7.0 | 71.4 | 432 |
| **聚合** | — | **63.6**（prompt=generation） | **576** |

- 峰值内存 36,970 MB（llama-server 进程实测）。
- 首次以默认 8K ctx 运行时套件中止：模型把 6,022 tokens 全部用于 thinking 而未产出答案；bench.sh 默认改为 64K ctx + thinking off 后通过，且工具确认 "Thinking off confirmed"。
- 结果已提交平台: https://llm-bench.io/benchmarks/cmx9uild3065k01lmofalruic

---

## 八、实测：mlx-community/qwen4-35b-a3b (MLX 4-bit, LM Studio)

**测试时间**: 2026-12-17 · **硬件**: Apple M4 Max, 128 GB RAM · **引擎**: LM Studio (MLX 后端, 端口 1234) · **上下文**: 默认 (未显式设置)

### 短上下文 decode（3 组 prompt，512 max tokens）

| Prompt | 输入 tok | 输出 tok | 墙钟 (s) | Decode (tok/s) |
|---|---:|---:|---:|---:|
| short（一句话解释投机解码） | 40 | 84 | 0.9 | **92.8** |
| medium（写 Python 函数） | 56 | 512 | 2.36 | **216.9** |
| long（解释 self-attention） | 68 | 512 | 2.91 | **175.8** |

### 观察

- **Medium prompt 达到 216.9 tok/s**：代码生成类任务在 MLX 4-bit 下吞吐最高。
- **Long prompt 175.8 tok/s**：长文本理解/解释类任务略低，但仍远超稠密 27B 模型。
- **Short prompt 92.8 tok/s**：短输出受 TTFT 和采样开销影响，实际 decode 速度被低估。
- **与 GGUF 对比**：MLX 4-bit 在 M4 Max 上短上下文 decode 约 90–220 tok/s，与 Splash + GGUF Q4 的 175–210 tok/s 处于同一量级，但 MLX 后端缺少 DFlash2 投机解码加速。

### 与 GGUF 格式的已知差异

Splash 官方实测（36 GB M5 Max，108 runs，12 long-reasoning prompts，16K cap）：

| 指标 | MLX 4-bit | GGUF UD-Q4_K_M |
|---|---:|---:|
| 思考中 token 耗尽 | 72 次 | 49 次 |
| 逐字思考循环 | 7 次 | 0 次 |

> MLX 4-bit 在长思考任务中更容易出现 token-cap 超时和思考死循环；GGUF 格式在相同硬件上更稳定。

### 结论

- **日常编码 / 快速问答**：MLX 4-bit 可用，216.9 tok/s 的 medium prompt 吞吐足够。
- **长上下文 / 复杂推理**：建议切 GGUF 格式（`unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M` 或更高量化），避免 MLX 4-bit 的思考循环问题。
- **追求极致速度**：Splash + GGUF + DFlash2 投机解码仍是 128GB M4 Max 上的最快本地方案。
