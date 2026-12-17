# AI 探索与实战工坊 (AI Practice & Engineering)

> 本仓库是一套面向开发者与创作者的 AI 工程化实战知识库与代码工作台，深度聚焦于 **Mac Studio (Apple M4 Max · 128GB 统一内存)** 极限生产力环境下的本地大模型推理、多模态音视频生成 (ComfyUI / DiT)、多智能体框架协同 (Agentic Workflows) 以及现代编码助手生态 (Coding Agent CLI)。

---

## 🖥️ 核心实验环境：Mac Studio (M4 Max · 128GB Unified Memory)

仓库内所有本地端侧模型、量化工程、DiT 图像/视频生成工作流，均以 **Apple Silicon (M4 Max, 128GB 统一内存)** 为标杆基准进行极限调优：

- **统一内存优势**：128GB 统一内存彻底打破了传统消费级 GPU 显存墙（24GB/32GB VRAM），可单机全量加载并常驻大参数量模型（Wan 2.2 14B、HunyuanVideo 1.5、Qwen-Image-2.1、DeepSeek-R1 量化版及 70B+ MoE）。
- **Metal / MPS 深度调优**：集成 Tiled VAE、分块切片编码、量化 GGUF/ExLlama 加速与原生 C/Metal 推理引擎（ds4, h3），保障高吞吐与零显存溢出（OOM）。
- **音视频短剧全自动化生产**：首创“脚本扩写 ➔ 参考图首帧生成 ➔ Wan 2.2 / Hunyuan I2V 镜头切片 ➔ 后期合成”的 Mac Studio 独占极速流水线。

---

## 目录索引

- [1. 多模态生成与音视频落地 (Mac Studio 128G 实战)](#1-多模态生成与音视频落地-mac-studio-128g-实战)
- [2. 多 Agent 框架与智能体实战 (Agentic Workflows)](#2-多-agent-框架与智能体实战-agentic-workflows)
- [3. 智能编码助手与 CLI 演进生态 (Coding Agent CLI Ecosystem)](#3-智能编码助手与-cli-演进生态-coding-agent-cli-ecosystem)
- [4. 高性能端侧与本地推理引擎 (Local LLM & Native Inference)](#4-高性能端侧与本地推理引擎-local-llm--native-inference)
- [5. Prompt 工程、评估与协议规范 (Prompt & MCP)](#5-prompt-工程评估与协议规范-prompt--mcp)

---

### 1. 多模态生成与音视频落地 (Mac Studio 128G 实战)

依托 128GB 统一内存的大容量与高带宽特性，沉淀端到端生图、生视频与数字人流水线：
- **[短剧/短视频 Mac Studio 落地方案](./ComfyUI/短剧短视频_MacStudio_落地方案.md)**：利用 Wan 2.2 I2V + T2V 分镜式镜头生成，结合 Lightning LoRA 与 Tiled VAE 解码，构建 15~30s 商业短剧全流程。
- **[HunyuanVideo 1.5 腾讯混元视频生成](./ComfyUI/hunyuan_video_1.5/README.md)**：针对 M4 Max 128GB 调优的原生 ComfyUI 节点链与 API 自动化调用测试。
- **[Wan 2.2 ComfyUI Mac Studio 部署与测试](./ComfyUI/Wan2.2_ComfyUI_MacStudio_安装测试指南.md)**：Wan 2.2 14B GGUF 高低噪分段架构与统一内存防溢出配置。
- **[Qwen-Image-2.1 高画质生图](./ComfyUI/qwen_image_2.1/README.md)**：阿里通义文生图/图生图原生架构，黄金档与顶配超精度档部署指南。
- **[Qwen-SVG 代码即媒体指南](./docs/qwen-svg-guide.md)**：用纯 SVG 代码统一生成图像、视频、文字与音频的范式解读，附 4 个可运行复现案例。
- **[Z-Image-Turbo GGUF 极速出图](./ComfyUI/Z-Image-Turbo_ComfyUI_GGUF_部署指南.md)**：超低步数出图与双流工作流设计。
- **[Flux.1 on Apple Silicon 部署](./ComfyUI/FLUX_ComfyUI_Apple_Silicon_部署指南.md)**：Mac 平台 MPS 硬件加速下的 Flux.1 最佳实践。
- **[ComfyUI 工作流合集与性能 Benchmark](./ComfyUI/工作流.md)**：含基准跑分脚本 `comfyui_benchmark.py`。
- **[多媒体处理工具集](./media/readme.md)**：包含 [TTS 语音合成](./media/TTS.md) 与 [SadTalker 唇形同步数字人](./media/sadtalker.md)。

---

### 2. 多 Agent 框架与智能体实战 (Agentic Workflows)

- **[helloagents](./helloagent/ReadMe.md)**：基于 [hello-agents](https://github.com/datawhalechina/hello-agents) 的轻量级核心智能体原理与实践。
- **[CrewAI](./crewai/ReadMe.md)**：基于角色设定（Role-playing）与团队协作的自动化 Agent 工作流。
- **[LangChain 进阶范例](./LangChain/ReadMe.md)**：从基础问答（ex01）到复杂并行执行与结构化输出解析（ex06）。
- **[Go 语言 Agent 生态]**：[adk-go](https://github.com/google/adk-go) 现代化代码优先 Go Agent 工具包。

---

### 3. 智能编码助手与 CLI 演进生态 (Coding Agent CLI Ecosystem)

涵盖主流 AI 辅助编程命令行、Agent 技能（Skills）一键迁移与配置集成：

- **[Coding Agent CLI 统一配置与单源生态总览](./coding-agents/README.md)**：整机单源 Skills/Agents 同步脚本（`sync-shared.py`）与唯一共享清单（[Skills](./coding-agents/RECOMMENDED_SKILLS.md) · [Agents](./coding-agents/RECOMMENDED_AGENTS.md)）。
  - **[omp (oh-my-pi)](./coding-agents/omp/ReadMe.md)**：Bun + Rust 加速，多角色模型分档 (`smol`/`default`/`slow`/`plan`)、`modelPresets` 与 Magpie 网关配置。
  - **[Claude Code](./coding-agents/ClaudeCode/ReadMe.md)**：Anthropic 官方 CLI 架构、LM Studio 本地桥接脚本与 Session 跨端同步。
  - **[OpenCode](./coding-agents/OpenCode/ReadMe.md)**：开源 Coding Agent，一键部署本地大模型与远程穿透。
  - **[Pi Agent (`pi`)](./coding-agents/PiAgent/ReadMe.md)**：极简多 Provider 架构，支持反向代理/中转网关与 Google Gemini Pro 集成。
  - **[CodeBuddy](./coding-agents/CodeBuddy/ReadMe.md)**：腾讯 CodeBuddy CLI 的技能系统对齐与角色配置一键部署。
  - **[Google Antigravity (`agy`)](./coding-agents/Antigravity/ReadMe.md)**：对齐 Gemini 体系的前沿 Coding CLI 与 Agent 运行环境。
- **[Google Gemini 生态实战矩阵](./Gemini/README.md)**：覆盖百万 Token 超长上下文、Deep Research、NotebookLM Pro、Jules 代码 Agent 与 Veo 视频生成。


---

### 4. 高性能端侧与本地推理引擎 (Local LLM & Native Inference)

在 128GB 内存上实现极速纯端侧模型吞吐与调度：
- **[Mac Studio M4 Max 128GB Coding Agent 模型选型与升级指南](./docs/mac-studio-m4-max-128g-coding-agent-models.md)**：从 `Qwen4-35B-A3B` 升级到 `Qwen3.8-Flash-Next`（Splash）、`MiniMax-M2.7`（oMLX/llama.cpp）与 `DeepSeek-V4/V4.1-Flash`（ds4/Sushi）的量化参数、`sysctl` 显存调优及 `omp`/`OpenCode`/`Claude Code` 接入配置。
- **[LM Studio Splash & DFlash2 排障指南](./LMStudio/DFlash2_Speculative_Decoding_指南.md)**：Apple Silicon Splash 引擎与 DFlash2 推测解码配对规则、`No compatible DFlash draft models are indexed` 定位修复、Hugging Face Xet 下载卡顿处理与模型分片校验（另见 [LM Studio 远程访问指南](./LMStudio/ReadMe.md) 与 [Splash 性能评测](./llm-bench-splash-test/README.md)）。
- **[ds4 (DwarfStar)](./ds4/README.md)**：antirez 开源的高性能原生 C 推理引擎与 Coding Agent，支持 DeepSeek V4 Flash/PRO、GLM 5.2 等长上下文模型。
- **[h3 (MiniMax-H3)](./h3/README.md)**：antirez 开源的原生 C/Metal 音视频 DiT 推理引擎，专为 Mac 统一内存优化。
- **[Ollama 本地模型矩阵与部署](./ollama/ReadMe.md)**：DeepSeek-R1 系列、Qwen2.5 部署优化及 ModelScope 国内镜像加速。

---

### 5. Prompt 工程、评估与协议规范 (Prompt & MCP)

- **MCP (Model Context Protocol)**：
  - [MCP 中文入门指南](https://github.com/feixiao/MCP-Chinese-Getting-Started-Guide)
  - [FastMCP (Pythonic 构建)](https://github.com/jlowin/fastmcp)
  - [mcp-zero (Go-Zero 框架)](https://github.com/zeromicro/mcp-zero)
  - [modelcontextprotocol/go-sdk](https://github.com/modelcontextprotocol/go-sdk)
- **评测与可观测性**：
  - [Promptfoo](https://github.com/promptfoo/promptfoo)：基于 YAML 的自动化 Prompt/模型对比与评估。
  - [DeepEval](https://github.com/confident-ai/deepeval)：单元测试级 LLM 应用评估框架。
  - [Ragas](https://github.com/vibrantlabsai/ragas)：RAG 应用全面评估体系。

