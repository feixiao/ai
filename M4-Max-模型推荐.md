# Apple M4 Max LLM 模型推荐

> 数据来源: [llm-bench.io](https://llm-bench.io/benchmarks?gpu=Apple+M4+Max)
> 定期更新

## 硬件配置

- **芯片**: Apple M4 Max
- **内存**: 128GB 统一内存
- **CPU**: 16核, 4.4GHz

## LM Studio + splash 配置推荐

### 🏆 最佳选择

#### 1. ukisai/Swift-Qwen4-35B-A3B-GGUF:IQ3_XXS
- **质量**: 90.11 (最高)
- **速度**: 125 tok/s
- **场景表现**:
  - 研究分析: 154 tok/s
  - Agent 工作流: 143 tok/s
  - 角色扮演: 127 tok/s
  - 代码生成: 76 tok/s

#### 2. ukisai/Swift-Qwen4-35B-A3B-GGUF:Q4_K_M
- **质量**: 89.76
- **速度**: 107 tok/s
- **场景表现**:
  - 研究分析: 113 tok/s
  - 代码生成: 143 tok/s
  - Agent 工作流: 91 tok/s
  - 角色扮演: 81 tok/s

#### 3. ukisai/Swift-Qwen4-35B-A3B-GSQ-RCO-GGUF:IQ3_S
- **质量**: 88.69
- **速度**: 152 tok/s
- **场景表现**:
  - 代码生成: 179 tok/s
  - 研究分析: 166 tok/s
  - Agent 工作流: 145 tok/s
  - 角色扮演: 118 tok/s

### 💡 选择建议

- **追求最高质量**: 选择 `IQ3_XXS` (质量 90.1)
- **速度/质量平衡**: 选择 `IQ3_S` (质量 88.7, 速度 152 tok/s)
- **主要做代码生成**: 选择 `Q4_K_M` (代码生成 143 tok/s, 质量 89.8)

## LM Studio 配置推荐

### 🏆 最佳选择

#### qwen3.8-27b-splash (27B 参数)
- **质量**: 88.25 (最高)
- **速度**: 79 tok/s
- **场景表现**:
  - 代码生成: 102 tok/s
  - Agent 工作流: 85 tok/s
  - 研究分析: 78 tok/s
  - 角色扮演: 51 tok/s

### 💡 选择建议

- **追求质量**: 选择 `qwen3.8-27b-splash` (质量 88.25)
- **追求速度**: 选择 `mlx-community/qwen4-35b-a3b` (速度 169 tok/s, 质量 82.56)

## 模型对比总结

| 模型 | 质量 | 速度 | 代码生成 | 研究分析 | Agent 工作流 | 角色扮演 |
|------|------|------|----------|----------|--------------|----------|
| **splash 配置** | | | | | | |
| ukisai/Swift-Qwen4-35B-A3B-GGUF:IQ3_XXS | 90.11 | 125 tok/s | 76 tok/s | 154 tok/s | 143 tok/s | 127 tok/s |
| ukisai/Swift-Qwen4-35B-A3B-GGUF:Q4_K_M | 89.76 | 107 tok/s | 143 tok/s | 113 tok/s | 91 tok/s | 81 tok/s |
| ukisai/Swift-Qwen4-35B-A3B-GSQ-RCO-GGUF:IQ3_S | 88.69 | 152 tok/s | 179 tok/s | 166 tok/s | 145 tok/s | 118 tok/s |
| **LM Studio 配置** | | | | | | |
| qwen3.8-27b-splash | 88.25 | 79 tok/s | 102 tok/s | 78 tok/s | 85 tok/s | 51 tok/s |
| mlx-community/qwen4-35b-a3b | 82.56 | 169 tok/s | 231 tok/s | 176 tok/s | 151 tok/s | 118 tok/s |

## 技术说明

### 模型架构
- **Qwen4-35B-A3B**: 35B 参数，3B 活跃参数
- **Qwen3.8-27B**: 27B 参数

### 性能特点
- 在 M4 Max 上运行流畅
- 内存占用约 22-24GB
- 128GB 统一内存留有充足余量

---
*最后更新: 2026-12-18*