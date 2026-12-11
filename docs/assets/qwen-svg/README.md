# Qwen-SVG 代码即媒体示例集

> 本目录收录 **Qwen-SVG**(阿里通义千问团队 2026 年 12 月发布)所倡导的
> "用纯代码统一生成图像、视频、文字与音频"范式的**可运行复现案例**。
> 每个文件都是标准 SVG,用浏览器直接打开即可预览;音频示例内置
> JavaScript 解码器,点击播放即可听到合成结果。

## 示例索引

| 文件 | 模态 | 演示要点 |
|------|------|----------|
| [`01-codeimage.svg`](./01-codeimage.svg) | **图像** | `<path>` 勾勒五瓣花轮廓,`<radialGradient>` 表现花瓣光影,`<g>` 按对象分组 |
| [`02-codevideo.svg`](./02-codevideo.svg) | **视频/动画** | `<animateTransform>` 控制蝴蝶翅膀扇动(scale)+ 漂移轨迹(translate) |
| [`03-codelanguage.svg`](./03-codelanguage.svg) | **文字** | `<text>` 排版英文诗歌;`<path>` 描摹汉字"永"的书法笔画(永字八法) |
| [`04-codeaudio.svg`](./04-codeaudio.svg) | **音频** | `<cosine>` 存量化余弦系数,JS 解码器用 Web Audio API 合成旋律并实时可视化(详见下文) |

---

## 音频示例详解:04-codeaudio.svg

这是四个模态中**信息最完整**的一个——它同时演示了"**数据存储 → 代码解码 →
实时可视化**"三个阶段,也是唯一能真正"发出声音"的示例。对应技术报告中
"107 行代码重建 73,168 个音频样本"的核心案例。

### 数据层:用 `<cosine>` 存"乐谱"

每个 `<cosine>` 元素代表一个**音符窗口**,携带三个属性:

| 属性 | 含义 | 示例 |
|------|------|------|
| `at` | 音符起始时间(秒) | `at="1.50s"` |
| `gainOffsetDb` | 相对块的增益偏移(dB),解码时按 `10^(dB/20)` 换算为线性振幅 | `gainOffsetDb="-3"` |
| `bins` | 空格分隔的"频率-bin:量化系数"对 | `bins="55:7"` |

本示例存储的是一段 **C 大调琶音**(7 个音符,3.5 秒):

```xml
<g id="score" display="none">
  <cosine at="0.00s" gainOffsetDb="0"  bins="48:9"/>  <!-- C4  261.63 Hz -->
  <cosine at="0.50s" gainOffsetDb="0"  bins="52:9"/>  <!-- E4  329.63 Hz -->
  <cosine at="1.00s" gainOffsetDb="0"  bins="55:9"/>  <!-- G4  392.00 Hz -->
  <cosine at="1.50s" gainOffsetDb="0"  bins="60:9"/>  <!-- C5  523.25 Hz -->
  <cosine at="2.00s" gainOffsetDb="-3" bins="55:7"/>  <!-- G4  弱奏 -->
  <cosine at="2.50s" gainOffsetDb="-3" bins="52:7"/>  <!-- E4  弱奏 -->
  <cosine at="3.00s" gainOffsetDb="0"  bins="48:9"/>  <!-- C4        -->
</g>
```

bin 到频率的映射是**十二平均律半音**:`freq = 16.35 × 2^(bin/12)`。即 bin 0 =
C0(16.35 Hz),每个 bin +1 升高一个半音;bin 48 = C4(261.63 Hz),bin 57 =
A4(440 Hz)。

### 解码层:Web Audio 加法合成

`<script>` 解码器分三步把"系数"还原成"声音":

**1. 读取乐谱** —— 用 `querySelectorAll('#score cosine')` 取回全部音符窗口,
解析 `at` / `gainOffsetDb` / `bins` 三个属性。

**2. 合成波形** —— 对每个频率-bin 累加一条正弦波,并用**汉宁包络**给音符加
淡入淡出,避免边界咔哒声,最后叠加进单声道 PCM 缓冲区:

```js
var freq = 16.35 * Math.pow(2, bin / 12);              // bin → 频率
var amp  = (coeff / 9) * gain * 0.25;                  // 量化系数 → 振幅
var env  = 0.5 * (1 - Math.cos(2 * Math.PI * local / NOTE_LEN));  // 汉宁包络
d[n] += env * amp * Math.sin(2 * Math.PI * freq * (n / SR));      // 叠加合成
```

**3. 播放** —— 把缓冲区交给 `AudioBufferSourceNode`,串接 `AnalyserNode`
(fftSize=256)后输出到 `AudioContext.destination`。

### 可视化层:实时频谱

- `AnalyserNode.getByteFrequencyData()` 每帧取回 128 个频点能量
- `requestAnimationFrame` 循环驱动 **64 根渐变柱**,高度正比于各频带能量
- 点击"播放"后,柱子随合成波形实时跳动

### 与技术报告的对照

| | 技术报告示例 | 本演示 |
|---|---|---|
| 采样率 | 16 kHz | 16 kHz |
| 窗口长度 | 64 ms | 500 ms(每音一窗) |
| 步进(hop) | 32 ms | 无重叠,音符窗直接相接 |
| 变换 | C-DCT(基于 MDCT) | 直接加法合成(正弦叠加) |
| 样本数 | 73,168(≈4.6 s) | 56,000(3.5 s) |
| 代码量 | 107 行 | 约 90 行 |

技术报告用 **C-DCT** 编码自然语音(带噪声包络的 `<band>` 元素),本演示用更直观
的"每音一条正弦"加法合成。两者共享同一底层思想:**声音 = 加窗余弦分量的加权
组合**——调整一个系数,波形随时间改变,这正是"可控创作"的基础。

### 如何改自己的旋律

1. **改音高**:修改 `bins` 中的 bin 值。反推公式 `bin = 12 × log₂(freq / 16.35)`,
   例如 A4(440 Hz)→ bin 57,中央 C(C4,261.63 Hz)→ bin 48
2. **改节奏**:修改 `at` 起始时间;每个音符时长固定为 `NOTE_LEN = 0.5s`
   (可在脚本里调小做短音符,或调大做长音)
3. **改音量**:修改 `gainOffsetDb`(每 −6 dB 振幅减半;`bins` 里的系数 0–9 控制
   单频分量强度)

---

## 快速预览

```bash
# macOS:用默认浏览器打开
open docs/assets/qwen-svg/04-codeaudio.svg

# 或用 Python 起本地服务后访问
python3 -m http.server 8000
# 浏览器打开 http://localhost:8000/docs/assets/qwen-svg/
```

> 音频示例依赖浏览器的 Web Audio API,需通过 `file://` 或本地服务打开均可播放;
> 首次点击"播放"前浏览器可能要求用户手势(点击即视为手势)。

## 核心思想

传统多模态生成模型输出**像素/波形**(隐式、不可编辑);Qwen-SVG 输出**代码**
(显式、可编辑、可版本管理):

- **可编辑**:生成的是代码,可直接修改路径控制点、余弦系数、关键帧
- **可解释**:每个参数都有明确语义(控制点 → 形状,频率 → 音高,增益 → 音量)
- **可控**:从"黑盒采样"变成"可控创作"

## 参考

- 官方仓库:https://github.com/QwenLM/Qwen-SVG
- 技术报告:https://github.com/QwenLM/Qwen-SVG/blob/main/Qwen-SVG-tech-report.pdf
- 完整介绍见:[`../../qwen-svg-guide.md`](../../qwen-svg-guide.md)