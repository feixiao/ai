# LM Studio DFlash2 推测解码与 Splash 引擎排障指南

> 本文总结在 **macOS Apple Silicon (M4 Max · 128GB)** + **LM Studio (`0.4.29+`)** 环境下配置 **Splash 引擎** 与 **DFlash2 块扩散推测解码（Speculative Decoding）** 的常见报错定位、模型配对规则与下载修复步骤。

---

## 1. 为什么会报错 `No compatible DFlash draft models are indexed for this model.`？

在 LM Studio 的加载参数（Load Parameters → Speculative Decoding → DFlash）中出现该提示，说明 **LM Studio 在本地模型索引（`~/.lmstudio/.internal/model-index-cache.json`）中，没有找到与当前主模型匹配且符合当前运行时要求的 DFlash 草稿模型**。

常见根因有四类：

### 1.1 本地尚未下载对应的 DFlash2 草稿模型（或下载中途失败）
* DFlash / DFlash2 不同于传统的自回归小模型草稿（如 `1B` 带 `8B`），它会读取主模型特定层的隐藏状态（hidden states）进行块并行预测，**必须使用针对同一基座架构与参数规模训练的专属 DFlash2 模型**。
* 若只下载了主模型（如 `mlx-community/Qwen3.6-35B-A3B-4bit`），或此前通过 LM Studio / `hf_xet` 拉取草稿模型时在 `.cache/huggingface/download/` 中断留下 `.incomplete` / `.lock` 残留，本地索引里就不会存在完整可用的草稿模型。

### 1.2 主模型格式、草稿格式与推理引擎不匹配（极易踩坑）
LM Studio 对 DFlash 候选模型的过滤逻辑取决于**主模型格式**和**当前选择的运行时（Runtime）**：
* **MLX / `safetensors` 主模型（如 `mlx-community/Qwen3.8-27B-4bit`、`mlx-community/Qwen3.6-35B-A3B-4bit`）**：
  * `omlx` / `mlx-llm` 默认运行时**不支持** DFlash 推测解码。
  * 必须在模型配置中选择 **Splash** 运行时（`splash-mac-arm64-apple-metal-advsimd`），LM Studio 才会放宽格式匹配，允许 `safetensors` 主模型配对 `safetensors` 格式的 DFlash2 草稿模型（如 `incoai/Qwen3.8-27B-DFlash2`、`incoai/Qwen3.6-35B-A3B-DFlash2`）。
  * **不能把 `.gguf` 格式的 DFlash 草稿模型挂载到 MLX `safetensors` 主模型上**。
* **GGUF 主模型（走 `llama.cpp` 或 Splash）**：
  * 走 `llama.cpp` 时，主模型和 DFlash 草稿模型**必须同为 GGUF 格式**（例如 `*-DFlash2-Q4_K_M.gguf`）。

### 1.3 架构与关键张量维度校验不通过
LM Studio 索引与前端过滤会严格校验以下字段是否一致：
* `embeddingLength`（主模型 `hidden_size` 与草稿模型一致，如 `27B` 为 `5120`，`35B-A3B` 为 `2048`）
* `numTargetLayers` / `executionDepth`（主模型总层数，如 `27B` 为 `64`，`35B-A3B` 为 `40`）
* `targetLayers`（草稿模型读取的隐藏层索引均须在主模型层数范围内）
* `maskTokenId` 与 `vocabSize`（词表大小须匹配，如 `248320`）

因此 **`Qwen3.8-27B`（`qwen3_5`，27B 稠密）与 `Qwen3.6-35B-A3B`（`qwen3_5_moe`，35B-A3B MoE）的 DFlash2 草稿模型绝对不能混用**。

### 1.4 刚放入本地目录但尚未刷新索引，或目录内混杂缓存文件
* 手动从 Hugging Face 下载模型到 LM Studio 模型目录（默认为 `~/.lmstudio/models`）后，若未重启 LM Studio（或在 **My Models** 页面手动刷新），`model-index-cache.json` 不会立刻更新。
* 模型目录内若残留下载器的 `.cache` 子目录，或 GGUF 目录混放不相关的 `mmproj` 文件，也可能干扰扫描与匹配。

---

## 2. 主模型与 DFlash2 草稿模型配对表

### 2.1 Apple Silicon Splash + MLX (`safetensors`) 路线

| 主模型 (`mlx-community`) | 架构 / 关键维度 | 对应 DFlash2 草稿模型 (`incoai`) | 草稿大小 |
|---|---|---|---|
| `mlx-community/Qwen3.8-27B-4bit` | `qwen3_5` (`hidden=5120`, `layers=64`) | `incoai/Qwen3.8-27B-DFlash2` | ~3.6 GB (`BF16 safetensors`) |
| `mlx-community/Qwen3.6-35B-A3B-4bit` | `qwen3_5_moe` (`hidden=2048`, `layers=40`) | `incoai/Qwen3.6-35B-A3B-DFlash2` | ~1.0 GB (`BF16 safetensors`) |

### 2.2 GGUF (`llama.cpp` / Splash GGUF) 路线

| 主模型 | 对应 DFlash2 GGUF 仓库 (HF) | 常见量化 |
|---|---|---|
| `Qwen3.8-27B` (GGUF) | `incoai/Qwen3.8-27B-DFlash2-GGUF` | `BF16` / `Q8_0` / `Q4_K_M` (~1.06 GiB) |
| `Qwen3.6-35B-A3B` (GGUF) | `aminya/Qwen3.6-35B-A3B-DFlash2-GGUF` | `BF16` / `Q8_0` / `Q6_K` / `Q4_K_M` 等 |

---

## 3. 下载卡顿与本地模型库修复实操

### 3.1 解决 Hugging Face `hf_xet` 下载卡死

使用 `hf download` 拉取大模型或 DFlash2 权重时，如果遇到进度条停在几百 KB / 1 MB 长时间不动，通常是 Xet 传输通道在当前网络下卡住。建议显式关闭 Xet，回退到标准 HTTPS CDN：

```bash
# 查看 LM Studio 实际模型目录（settings.json 中的 downloadsFolder，例如软链指向 /Users/Shared/LLM_Models）
ls -ld ~/.lmstudio/models

# 禁用 Xet 稳定下载 DFlash2（以 Qwen3.6-35B-A3B-DFlash2 为例）
HF_HUB_DISABLE_XET=1 hf download incoai/Qwen3.6-35B-A3B-DFlash2 \
  --local-dir ~/.lmstudio/models/incoai/Qwen3.6-35B-A3B-DFlash2

# 下载完成后清理目录内临时 .cache，避免干扰 LM Studio 扫描
rm -rf ~/.lmstudio/models/incoai/Qwen3.6-35B-A3B-DFlash2/.cache
```

### 3.2 清理未完成的下载缓存

如果此前在 LM Studio 或旧版缓存路径下下载中断，可能残留 `.incomplete` 与 `.lock` 文件，可以按需清理：

```bash
# 检查默认缓存路径下的残余中断文件
ls -la ~/.cache/lm-studio/models/.cache/huggingface/download/ 2>/dev/null

# 清理未完成的临时分片与锁文件
rm -rf ~/.cache/lm-studio/models/.cache
```

### 3.3 校验本地模型分片完整性

对于多 shard 的 MLX / `safetensors` 模型，可用如下脚本快速巡检本地所有模型目录，确认没有缺失权重分片（避免出现“只有 `config.json` 和 `tokenizer.json` 但缺 `model*.safetensors`”的半成品目录）：

```bash
python3 - <<'EOF'
import glob, json, os

models_root = os.path.expanduser("~/.lmstudio/models")
for model_dir in sorted(glob.glob(f"{models_root}/*/*")):
    if not os.path.isdir(model_dir):
        continue
    idx_file = os.path.join(model_dir, "model.safetensors.index.json")
    st_file = os.path.join(model_dir, "model.safetensors")
    ggufs = glob.glob(os.path.join(model_dir, "*.gguf"))

    if os.path.exists(idx_file):
        with open(idx_file) as f:
            weight_map = json.load(f).get("weight_map", {})
        needed = sorted(set(weight_map.values()))
        missing = [x for x in needed if not os.path.exists(os.path.join(model_dir, x))]
        status = f"MISSING {missing}" if missing else "OK"
        print(f"[index] {model_dir}: {len(needed)-len(missing)}/{len(needed)} -> {status}")
    elif os.path.exists(st_file):
        print(f"[single] {model_dir}: {os.path.getsize(st_file):,} bytes")
    elif ggufs:
        for g in ggufs:
            print(f"[gguf] {g}: {os.path.getsize(g):,} bytes")
    else:
        print(f"[empty/incomplete] {model_dir}")
EOF
```

> 注：部分社区重分片后的 MLX 模型（如 `Qwen3-VL-*-MLX-4bit`）沿用了上游的 `model.safetensors.index.json`，文件名可能显示未对齐，可结合目录实际存在的 `model-0000x-of-0000N.safetensors` 文件数量核对。

---

## 4. LM Studio 启用检查清单

1. **确认目录位置**：确保模型位于 LM Studio 设置的 `downloadsFolder`（`~/.lmstudio/models`）下，目录结构为 `<owner>/<repo>/`。
2. **重启刷新索引**：放好 DFlash2 模型后，完全退出并重启 LM Studio，或在 **My Models** 页面刷新，确认索引已更新。
3. **选择正确的 Runtime**：若主模型为 `mlx-community/*-4bit`（`safetensors`），需将引擎/运行时切换为 **Splash**（`splash-mac-arm64-apple-metal-advsimd`），再进入 **Speculative Decoding → DFlash** 选择对应草稿模型。
4. **延伸基准测试**：关于 Splash 与 `llama.cpp` 的实测性能对比与压测脚本，可参考 [llm-bench-splash-test](../llm-bench-splash-test/README.md)。
