# MLX 4-bit 实测：mlx-community/qwen4-35b-a3b

**测试时间**: 2026-12-17 · **硬件**: Apple M4 Max, 128 GB RAM · **引擎**: LM Studio (MLX 后端, 端口 1234) · **上下文**: 默认 (未显式设置)

## 测试方法

- 引擎：LM Studio 内置 MLX 后端（非 Splash）
- 模型：`mlx-community/qwen4-35b-a3b`（4-bit affine 量化，groups of 64）
- 采样：`temperature=0.2`，`max_tokens=512`
- 协议：OpenAI 兼容 `/v1/chat/completions`，非流式
- 工具：Python 脚本直接调用 API，从 `usage.completion_tokens` 读取真实 token 数

## 短上下文 decode（3 组 prompt，512 max tokens）

| Prompt | 输入 tok | 输出 tok | 墙钟 (s) | Decode (tok/s) |
|---|---:|---:|---:|---:|
| short（一句话解释投机解码） | 40 | 84 | 0.9 | **92.8** |
| medium（写 Python 函数） | 56 | 512 | 2.36 | **216.9** |
| long（解释 self-attention） | 68 | 512 | 2.91 | **175.8** |

## 观察

- **Medium prompt 达到 216.9 tok/s**：代码生成类任务在 MLX 4-bit 下吞吐最高。
- **Long prompt 175.8 tok/s**：长文本理解/解释类任务略低，但仍远超稠密 27B 模型。
- **Short prompt 92.8 tok/s**：短输出受 TTFT 和采样开销影响，实际 decode 速度被低估。
- **与 GGUF 对比**：MLX 4-bit 在 M4 Max 上短上下文 decode 约 90–220 tok/s，与 Splash + GGUF Q4 的 175–210 tok/s 处于同一量级，但 MLX 后端缺少 DFlash2 投机解码加速。

## 与 GGUF 格式的已知差异

Splash 官方实测（36 GB M5 Max，108 runs，12 long-reasoning prompts，16K cap）：

| 指标 | MLX 4-bit | GGUF UD-Q4_K_M |
|---|---:|---:|
| 思考中 token 耗尽 | 72 次 | 49 次 |
| 逐字思考循环 | 7 次 | 0 次 |

> MLX 4-bit 在长思考任务中更容易出现 token-cap 超时和思考死循环；GGUF 格式在相同硬件上更稳定。

## 结论

- **日常编码 / 快速问答**：MLX 4-bit 可用，216.9 tok/s 的 medium prompt 吞吐足够。
- **长上下文 / 复杂推理**：建议切 GGUF 格式（`unsloth/Qwen4-35B-A3B-GGUF:UD-Q4_K_M` 或更高量化），避免 MLX 4-bit 的思考循环问题。
- **追求极致速度**：Splash + GGUF + DFlash2 投机解码仍是 128GB M4 Max 上的最快本地方案。
