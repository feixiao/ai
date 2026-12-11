# Qwen-SVG 全景解读:用纯代码统一生成图像、视频、文字与音频

> **Qwen-SVG** 是阿里通义千问(Qwen)团队于 2026 年 12 月发布的多模态生成范式,
> 核心主张:**用纯代码(SVG)作为统一表示,同时生成图像、视频、文字与音频**。
> 本文系统梳理其技术原理、编码体系、现状与可用性,并收录可运行的复现案例。

---

## 目录

1. [核心认知:从"像素/波形"到"代码"的范式跃迁](#1-核心认知从像素波形到代码的范式跃迁)
2. [四大编码体系:CodeImage / CodeVideo / CodeLanguage / CodeAudio](#2-四大编码体系)
3. [技术原理:为什么代码是显式、可编辑的表示](#3-技术原理为什么代码是显式可编辑的表示)
4. [现状与可用性:研究提案,尚无开源权重](#4-现状与可用性研究提案尚无开源权重)
5. [优秀案例集:官方 Demo 与可运行复现](#5-优秀案例集官方-demo-与可运行复现)
6. [动手实践:用本地 LLM 写 SVG 与替代方案选型](#6-动手实践用本地-llm-写-svg-与替代方案选型)

---

## 1. 核心认知:从"像素/波形"到"代码"的范式跃迁

多模态智能的核心挑战是**跨模态的语义对齐**(semantic alignment across modalities):

- **语言**通过符号传达显式意义
- **视觉**以像素记录时空变化
- **音频**以波形捕捉声学动态

视觉与音频信号通常被映射到隐空间(latent space)以提取语义,但这些表示往往是
**隐式的、难以解释的**。Qwen-SVG 试图从根本上弥合这一语义鸿沟:

> **Qwen-SVG 使用完全用代码编写的共享表示,生成视觉、语言与音频。**

```mermaid
flowchart TD
    subgraph TRAD ["传统范式:隐式表示"]
        P["提示词 Prompt"] --> E["编码器 Encoder"]
        E --> L["隐空间 Latent Space<br/>(不可解释的黑盒)"]
        L --> S["采样 Sampling"]
        S --> PX["像素 / 波形输出"]
        PX --> O1["难以编辑<br/>难以解释<br/>不可版本管理"]
    end

    subgraph QSVG ["Qwen-SVG 范式:显式代码表示"]
        P2["提示词 Prompt"] --> M["多模态 LLM"]
        M --> C["统一代码表示<br/>(SVG 文本)"]
        C --> R["浏览器 / JS 解码器"]
        R --> OUT["图像 · 动画 · 文字 · 音频"]
        OUT --> O2["可编辑<br/>可解释<br/>可版本管理 · 可组合"]
    end

    style TRAD fill:#1e1b4b,stroke:#6366f1,color:#c7d2fe
    style QSVG fill:#0f172a,stroke:#22d3ee,color:#a5f3fc
```

这一范式转变的意义在于:**生成物不再是不可解释的像素,而是可以被理解、修改、
组合与执行的代码描述**。团队将其概括为从"感知逼真"(perceptual realism)走向
"语义统一"(semantic unity),从"黑盒采样"(black-box sampling)走向
"可控创作"(controllable creation)。

---

## 2. 四大编码体系

Qwen-SVG 用同一套 SVG 代码承载四种模态,每种模态对应一组特定的 SVG 元素:

| 模态 | 名称 | 核心元素 | 作用 |
|------|------|----------|------|
| 🎨 **图像** | CodeImage | `<path>`、`<linearGradient>`、`<g>` | 路径勾勒形状,渐变表现光影,分组组织对象 |
| 🎬 **视频** | CodeVideo | `<animateTransform>`、CSS `@keyframes` | 定时变换控制运动、旋转、缩放 |
| ✍️ **文字** | CodeLanguage | `<text>`、`<path>` | 多语言排版;路径描摹字形与书法笔画 |
| 🎵 **音频** | CodeAudio | `<cosine>`、`<band>` | 量化余弦系数 + 噪声包络,JS 解码器重建波形 |

### 2.1 CodeImage · 路径与渐变

CodeImage 用 `<path>` 元素与基本形状构建对象,用 `<linearGradient>`/`<radialGradient>`
描绘光照与材质,用 `<g>` 按对象或部件分组。这种结构使得渲染图像中的每个部分都
易于定位和编辑。

```xml
<!-- 一朵花的单条花瓣:路径勾勒轮廓,径向渐变表现光影 -->
<g id="petal" transform="rotate(72)">
  <path d="M 0 -20 C 30 -60 30 -110 0 -130 C -30 -110 -30 -60 0 -20 Z"
        fill="url(#petalGradient)"/>
</g>
```

### 2.2 CodeVideo · 定时变换

CodeVideo 在静态场景上添加运动与时序,用 `<animateTransform>` 或 CSS `@keyframes`
移动、旋转、缩放对象。参数与关键帧指定每个物体如何运动、何时运动。

```xml
<!-- 蝴蝶翅膀扇动:绕身体轴做 scale 变换 -->
<g id="wing-left">
  <animateTransform attributeName="transform" type="scale"
    values="1 1; 0.3 1; 1 1" dur="0.4s" repeatCount="indefinite"/>
  <path d="M 0 0 C -50 -40 -80 -20 -70 10 ..." fill="url(#wingGradient)"/>
</g>
```

### 2.3 CodeLanguage · 排版与书法

CodeLanguage 支持两种文字形式:

- **`<text>` 排版**:保留字符,用字体、坐标、间距控制版式。每行诗句都是独立的
  text 元素,文字与版式可直接编辑。
- **`<path>` 书法**:描摹字形轮廓与单笔路径。"春晓"诗中每个字都有独立的 `<g>`
  分组,`ink` 路径定义字形轮廓,`median` 路径按书写顺序 trace 笔画,最终呈现
  竖排书法。

### 2.4 CodeAudio · 系数与合成

CodeAudio 用频率分量、能量值与增益表示语音、音效与音乐。每个 `<cosine>` 元素
存储一个窗口的量化余弦系数,`<band>` 元素描述低电平噪声的背景能量包络。
JavaScript 解码器读取这些参数,为每个窗口合成波形,并在相邻窗口重叠处进行波形
叠加(overlap-add)。

```xml
<!-- 量化余弦系数:bin 50 的量化系数为 -9,增益偏移 -20 dB -->
<cosine at="9.536s" gainOffsetDb="-20" bins="50:-9"/>
```

> **技术报告中的具体案例**:107 行代码重建 73,168 个音频样本(约 4.6 秒语音)。
> 中文语音样本采用 16 kHz 采样率、64 ms 窗口、32 ms 步进。

---

## 3. 技术原理:为什么代码是显式、可编辑的表示

Qwen-SVG 的核心洞察是:**形状与声音都可以用"加权组合"来描述**,而代码让这种
组合显式化、可编辑。

```mermaid
flowchart LR
    subgraph VIS ["视觉: Bézier 曲线"]
        CP["控制点 Control Points"] --> CV["曲线 Curve"]
        CV --> SHAPE["形状 Shape"]
    end

    subgraph AUD ["音频: 余弦分量"]
        CO["余弦系数 Cosine Coeffs"] --> WV["波形 Waveform"]
        WV --> SOUND["声音 Sound"]
    end

    style VIS fill:#1e1b4b,stroke:#a78bfa,color:#ddd6fe
    style AUD fill:#0f172a,stroke:#22d3ee,color:#a5f3fc
```

- **CodeImage** 用控制点的加权组合绘制曲线:移动一个控制点 → 形状在空间中改变
- **CodeAudio** 用加窗余弦分量的加权组合重建声音:调整一个系数 → 波形随时间改变

两种表示都让参数**显式可见**。这正是"可控创作"的基础:创作者可以直接修改代码中的
参数,而不必重新"采样"一个不可解释的隐变量。

### 窗口化与编码(CodeAudio 细节)

CodeAudio 将波形分割为短重叠窗口,用 **C-DCT**(基于改进离散余弦变换 MDCT 的
变换)编码余弦系数:

```
采样率 16 kHz · 窗口 64 ms · 步进 32 ms
```

每个 `<cosine>` 元素记录一个窗口的选定频率-bin 索引及其量化系数。`bins` 存储
频率-bin 索引与带符号系数,`gainOffsetDb` 设置窗口相对于块的增益偏移。

---

## 4. 现状与可用性:研究提案,尚无开源权重

**关键事实**:Qwen-SVG 目前是一项**研究提案 / 技术报告**,不是一个可部署的模型。

| 维度 | 状态 |
|------|------|
| 模型权重 | ❌ 未发布 |
| 可运行代码 | ❌ 未发布 |
| API 接口 | ❌ 无 |
| 开源许可证 | ❌ 无 |
| 技术报告 | ✅ 23 页 PDF |

官方 GitHub 仓库(https://github.com/QwenLM/Qwen-SVG)只包含:

- `Qwen-SVG-tech-report.pdf`(技术报告)
- `README.md` / `README.zh-CN.md`(说明文档)

团队在 README 中称这是"第一次尝试"(first take),是"起点"(starting point)。
SVG 的表达能力有限,Qwen-SVG 尚无法捕捉真实世界的全部复杂性——这是一次初步探索。

> **结论**:想实际使用"代码生成 SVG"能力,目前需要借助替代方案(见下节)。

---

## 5. 优秀案例集:官方 Demo 与可运行复现

### 5.1 官方 Demo(技术报告中的案例)

| 案例 | 模态 | 说明 |
|------|------|------|
| **Tea Scene(茶场景)** | 图像+视频+文字+音频 | 哆啦A梦举杯:CodeImage 画外观,CodeVideo 控制动作,CodeLanguage 显示字幕,CodeAudio 编码声音——全部在单个 SVG 文件中 |
| **Lilac & Teacup(丁香与茶杯)** | 图像 | 照片转矢量:路径勾勒轮廓,渐变表现花瓣与茶汤颜色变化,透明度表现玻璃质感 |
| **Butterfly(蝴蝶)** | 视频 | 关键帧控制蝴蝶振翅、身体姿态与花丛漂移 |
| **Spring Dawn(春晓)** | 文字 | 竖排书法:每字独立 `<g>` 分组,`ink` 路径定义轮廓,`median` 路径 trace 笔顺 |
| **clarinet waltz(单簧管圆舞曲)** | 音频 | 量化余弦系数示例:9.536 秒处窗口增益偏移 −20 dB,bin 50 量化系数 −9 |

> 官方 Demo 素材托管在阿里云 OSS(带签名 URL),可能已过期。完整案例建议参考
> [技术报告 PDF](https://github.com/QwenLM/Qwen-SVG/blob/main/Qwen-SVG-tech-report.pdf)。

### 5.2 可运行复现案例(本仓库收录)

为了让"代码即媒体"范式**可验证、可交互**,本仓库在
[`docs/assets/qwen-svg/`](./assets/qwen-svg/README.md) 收录了四个**标准 SVG
复现案例**,用浏览器直接打开即可预览:

```bash
# macOS:用默认浏览器打开
open docs/assets/qwen-svg/01-codeimage.svg

# 或用 Python 起本地服务后访问
python3 -m http.server 8000
# 浏览器打开 http://localhost:8000/docs/assets/qwen-svg/
```

| 文件 | 模态 | 演示要点 |
|------|------|----------|
| [`01-codeimage.svg`](./assets/qwen-svg/01-codeimage.svg) | **图像** | `<path>` 勾勒五瓣花轮廓,`<radialGradient>` 表现花瓣光影,`<g>` 按对象分组 |
| [`02-codevideo.svg`](./assets/qwen-svg/02-codevideo.svg) | **视频/动画** | `<animateTransform>` 控制蝴蝶翅膀扇动(scale)+ 漂移轨迹(translate) |
| [`03-codelanguage.svg`](./assets/qwen-svg/03-codelanguage.svg) | **文字** | `<text>` 排版英文诗歌;`<path>` 描摹汉字"永"的书法笔画(永字八法) |
| [`04-codeaudio.svg`](./assets/qwen-svg/04-codeaudio.svg) | **音频** | `<cosine>` 存量化余弦系数,JS 解码器用 Web Audio API 合成旋律并实时可视化 |

其中 [`04-codeaudio.svg`](./assets/qwen-svg/04-codeaudio.svg) 内置完整的
JavaScript 解码器:读取 `<cosine>` 元素的频率-bin 索引与量化系数,用汉宁包络
叠加合成波形,通过 Web Audio API 播放,并用 AnalyserNode 实时可视化。这完整复现了
技术报告中"107 行代码重建 73,168 个音频样本"的核心思想。

---

## 6. 动手实践:用本地 LLM 写 SVG 与替代方案选型

由于 Qwen-SVG 尚无开源权重,想体验"代码生成 SVG"能力,目前有三条路径:

### 6.1 用通用 LLM 直接写 SVG

任何强代码模型(包括本仓库配置的 `qwen4-35b-a3b`)都能手写 `<path>`、
`<animateTransform>`、`<text>` 生成矢量图。这是"代码即媒体"最朴素的用法:

```python
from openai import OpenAI

client = OpenAI(base_url="http://localhost:1234/v1", api_key="lm-studio")

resp = client.chat.completions.create(
    model="qwen4-35b-a3b",
    messages=[{
        "role": "user",
        "content": "用 SVG <path> 画一朵五瓣花,要求用 <radialGradient> 表现花瓣光影"
    }],
)
print(resp.choices[0].message.content)
```

### 6.2 替代方案选型矩阵

| 方案 | 权重 | 模态 | 特点 |
|------|------|------|------|
| **Qwen-SVG** | ❌ 无 | 图像+视频+文字+音频 | 研究提案,概念验证,尚无实现 |
| **OmniSVG**(NeurIPS 2025) | ✅ 8B/4B | 图像(代码式 SVG) | 开源端到端多模态 SVG 生成,可本地部署 |
| **Unlimited-SVG**(百度) | ❌ 无 | — | 23 页报告,无权重 |
| **Qwen-Image 3.0** | API 服务 | 像素图像 | 阿里 API,输出像素而非代码 |

> **OmniSVG** 是目前唯一有权重可下载的"代码式 SVG 生成"开源模型:
> - `OmniSVG1.1_8B`:17.2 GB(Hugging Face)
> - `OmniSVG1.1_4B`:轻量版

### 6.3 本地部署 OmniSVG(示例)

```bash
# 安装 vLLM 并启动服务
pip install vllm
vllm serve "OmniSVG/OmniSVG1.1_8B"

# 调用(OpenAI 兼容 API)
curl -X POST http://localhost:8000/v1/chat/completions \
  -H "Content-Type: application/json" \
  -d '{"model": "OmniSVG1.1_8B", "messages": [{"role": "user", "content": "画一只蝴蝶"}]}'
```

---

## 总结

Qwen-SVG 展示了"**代码作为多模态统一表示**"的可行性:用 `<path>` 画形状、
`<text>` 排文字、`<animateTransform>` 控制动画、`<cosine>` 编码声音,全部统一在
一个 SVG 文件中。这种表示**显式、可编辑、可解释**,从"黑盒采样"走向"可控创作"。

但目前它仍是一次**初步探索**(initial exploration):没有开源权重,没有可运行代码,
无法实际使用。团队展望的更广泛目标是:**智能的未来不仅在于生成世界的外观,更在于
理解、编写与运行其底层结构。**

---

## 参考链接

- 官方仓库:https://github.com/QwenLM/Qwen-SVG
- 技术报告:https://github.com/QwenLM/Qwen-SVG/blob/main/Qwen-SVG-tech-report.pdf
- 官方博客:https://qwen.ai/blog?id=qwen-svg
- 本仓库示例集:[`docs/assets/qwen-svg/`](./assets/qwen-svg/README.md)