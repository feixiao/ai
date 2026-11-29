# Quick Checklist: 跑得快 vs 跑得慢

## 快速诊断

打开 LM Studio → 看你的模型名字：

| 模型选择 | 引擎 | 速度 (27B) | 速度 (35B) |
| --- | --- | ---: | ---: |
| `unsloth/...:UD-Q4_K_M` | llama.cpp ❌ | ~16 tok/s | ~66 tok/s |
| `incoai/...-Splash` | Splash ✅ | ~74 tok/s | ~175 tok/s |
| CLI: `splash serve` | Splash ✅ | ~74 tok/s | ~175 tok/s |

**模型名字里没有 `-Splash` 后缀 → 你在用 llama.cpp → 慢。**

## 修复步骤

```
1. 确认系统:    macOS ≥ 26.4 + Apple Silicon M3+ + 36GB+ RAM
2. 更新 LM Studio: Settings → About → 检查更新 (≥ 1.1.5)
3. 安装 Splash:   Settings → Runtime → 点 "Splash (Metal)" 旁的 Download
4. 下载模型:     Settings → Explore → 搜索 "incoai/Qwen3.8-27B-Splash"
5. 新建会话:     选择 Splash 格式模型
6. 跑 benchmark:  curl -fsSL https://llm-bench.io/install.sh | bash
```

## 命令行快速启动

```bash
# 一行搞定 (Splash CLI)
brew install incoai/tap/splash
splash serve --model unsloth/Qwen3.8-27B-GGUF:UD-Q4_K_M

# 然后另一个终端:
curl -fsSL https://llm-bench.io/install.sh | bash
llm-bench
```

## 如果还是慢

1. 确认 Splash 引擎已下载 (Settings → Runtime)
2. 确认用的是 Splash 格式模型 (不是 GGUF)
3. 确认模型已加载到内存 (RAM 够吗？)
4. 尝试 `--language-only` 跳过视觉模块 (省 2-3GB, 提升约 10%)
5. 大上下文 (> 32K) 加 `--kv-format bf16`
