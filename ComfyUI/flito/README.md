# ComfyUI-FLiTo Apple Silicon (MPS) 部署与测试

在 Apple Silicon（macOS + PyTorch MPS）上运行 [DenisKochetov/ComfyUI-FLiTo](https://github.com/DenisKochetov/ComfyUI-FLiTo) 的测试脚本与兼容性补丁。

## 文件说明

- `flito_test.py`：端到端测试脚本（支持 `--direct`、`--full`、`--sdf`），自动检查环境、按需启动本地 ComfyUI 服务并校验输出的 `.ply` / `.glb`。
- `patches/comfyui-flito-mps.patch`：针对 `ComfyUI-FLiTo`（基线提交 `6f40a10`）的 Apple MPS 适配补丁：
  - `__init__.py`：开启 `PYTORCH_ENABLE_MPS_FALLBACK=1`，允许 `mps` 设备，并将输入 image/mask 转 `float32` 避免 NumPy 遇 `bfloat16` 报错。
  - `flito.py`：`gaussians()` 转 NumPy 前显式 `.float()`。
  - `sdf.py`：修复 PyTorch MPS `torch.unique` 将超过 `2**31` 的 `int64` 键静默截断为 `int32` 导致的 FlexiCubes `NaN` 顶点问题；按设备调用 `torch.mps.empty_cache()`。
- `patches/comfyui-gaussian-splat-mps.patch`：针对 ComfyUI `v0.48.2`（基线提交 `d17e3b672`）中 `comfy_extras/nodes_gaussian_splat.py` 的 MPS 补丁，解决 `scatter_reduce` `amin/amax` 在 MPS 上不接受 `int64` 的问题。

## 应用补丁

```bash
# 1. ComfyUI-FLiTo 节点补丁
git -C ~/ComfyUI/custom_nodes/ComfyUI-FLiTo apply /Users/frank/wk/github/ai/ComfyUI/flito/patches/comfyui-flito-mps.patch

# 2. ComfyUI 核心 SplatToMesh MPS 补丁
git -C ~/ComfyUI-Installs/ComfyUI/ComfyUI apply /Users/frank/wk/github/ai/ComfyUI/flito/patches/comfyui-gaussian-splat-mps.patch
```

## 运行测试

使用 ComfyUI Desktop 对应的 `.venv`（Python 3.12 + PyTorch MPS）：

```bash
# 仅测 Gaussian PLY（FLiToSaveSplat）
/Users/frank/ComfyUI/.venv/bin/python ComfyUI/flito/flito_test.py

# Gaussian PLY + ComfyUI 原生 SplatToMesh 转 GLB
/Users/frank/ComfyUI/.venv/bin/python ComfyUI/flito/flito_test.py --full

# Apple 原生 SDF 解码（FLiToSaveSDFMesh，一次推理同时产出 PLY + GLB）
/Users/frank/ComfyUI/.venv/bin/python ComfyUI/flito/flito_test.py --sdf
```

## 实测结果

环境：macOS arm64 (Apple Silicon 128 GB), ComfyUI `0.48.2`, Python `3.12.12`, PyTorch `2.11.0` (MPS), 输入 `flito-example.png`, `seed=42`（模型已缓存）：

| 节点 | 耗时 | 输出校验 |
| --- | --- | --- |
| `FLiToSaveSplat` | `30.12s` | binary PLY，`1,100,736` 个高斯点（`272.98 MB`） |
| `FLiToSaveSDFMesh` | `36.24s` | binary PLY（`272.98 MB`）+ glTF v2 GLB（`42.80 MB`，`668,372` 顶点，`1,338,256` 三角面） |
