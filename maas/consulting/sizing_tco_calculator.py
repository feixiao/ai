#!/usr/bin/env python3
"""Enterprise MaaS Sizing & 3-Year TCO Calculator (zero external dependencies).

Estimates GPU VRAM (weights + KV Cache + overhead), replica count (with HA),
and compares 3-year Total Cost of Ownership across:
  1. Pure Public Cloud API
  2. Cloud GPU Rental
  3. On-Premises GPU Purchase

All numbers are planning estimates for initial consulting & PoC scoping;
always validate final concurrency/KV-cache behavior via real PoC benchmarks.
"""

from __future__ import annotations

import argparse
import math
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelPreset:
    name: str
    total_params_b: float
    active_params_b: float
    default_quant_bits: float
    # Approximate KV cache bytes per token at FP16/BF16 (per request).
    # For standard GQA: 2 * layers * kv_heads * head_dim * 2.
    # For hybrid linear+sparse (e.g., Qwen4-35B-A3B) or MLA (DeepSeek),
    # effective per-token KV growth is significantly lower than dense GQA.
    kv_bytes_per_token_fp16: float
    # Fixed per-request recurrent/state buffer in MB (non-zero for hybrid linear attn).
    fixed_state_mb_per_req: float
    arch_note: str


@dataclass(frozen=True)
class GpuPreset:
    name: str
    vram_gb: float
    mem_bw_gbs: float
    capex_cny: float          # Hardware purchase price per GPU (incl. prorated server share)
    monthly_rent_cny: float   # Cloud rental per GPU per month
    power_kw: float           # Prorated system power per GPU (incl. PUE ~1.3)
    note: str


MODEL_PRESETS: dict[str, ModelPreset] = {
    "qwen4-35b-a3b": ModelPreset(
        name="Qwen4-35B-A3B (Hybrid Linear+Sparse MoE)",
        total_params_b=35.0,
        active_params_b=3.0,
        default_quant_bits=4.5,  # Q4_K_M / Q4_K_S ~4.5 bits incl. overhead
        kv_bytes_per_token_fp16=32_768,  # ~32 KB/tok est. (only sparse layers keep KV)
        fixed_state_mb_per_req=128.0,
        arch_note="Hybrid linear+sparse MoE; low active params & compact KV cache",
    ),
    "qwen3-32b": ModelPreset(
        name="Qwen3-32B (Dense GQA)",
        total_params_b=32.8,
        active_params_b=32.8,
        default_quant_bits=8.0,
        kv_bytes_per_token_fp16=262_144,  # 2 * 64L * 8kv * 128d * 2B = 256 KB/tok
        fixed_state_mb_per_req=0.0,
        arch_note="Dense 32B GQA; strong quality, higher KV growth than MoE/MLA",
    ),
    "llama-70b": ModelPreset(
        name="70B Dense GQA (e.g., Llama-3.3-70B)",
        total_params_b=70.6,
        active_params_b=70.6,
        default_quant_bits=4.5,
        kv_bytes_per_token_fp16=327_680,  # 2 * 80L * 8kv * 128d * 2B = 320 KB/tok
        fixed_state_mb_per_req=0.0,
        arch_note="Classic 70B dense GQA baseline",
    ),
    "deepseek-671b": ModelPreset(
        name="DeepSeek-V3/R1 671B (MoE + MLA)",
        total_params_b=671.0,
        active_params_b=37.0,
        default_quant_bits=8.0,  # Native FP8
        kv_bytes_per_token_fp16=70_272,  # 61L * 576 compressed MLA latent * 2B ≈ 68.6 KB/tok
        fixed_state_mb_per_req=0.0,
        arch_note="671B MoE with MLA; huge weight footprint, compact KV cache",
    ),
}

GPU_PRESETS: dict[str, GpuPreset] = {
    "m4-max-128g": GpuPreset(
        name="Apple Mac Studio M4 Max 128GB",
        vram_gb=96.0,   # Default wired GPU limit (~75% of 128GB; tunable up to ~108GB)
        mem_bw_gbs=546.0,
        capex_cny=38_000,
        monthly_rent_cny=0,
        power_kw=0.15,
        note="Dev / PoC / small-team offline only; NOT for high-concurrency prod",
    ),
    "rtx4090-24g": GpuPreset(
        name="NVIDIA RTX 4090 24GB",
        vram_gb=24.0,
        mem_bw_gbs=1008.0,
        capex_cny=22_000,
        monthly_rent_cny=1_800,
        power_kw=0.55,
        note="Budget dev/PoC; no NVLink, limited enterprise rack warranty",
    ),
    "l40s-48g": GpuPreset(
        name="NVIDIA L40S 48GB",
        vram_gb=48.0,
        mem_bw_gbs=864.0,
        capex_cny=75_000,
        monthly_rent_cny=4_500,
        power_kw=0.50,
        note="Cost-effective enterprise inference card (FP8 support)",
    ),
    "h20-96g": GpuPreset(
        name="NVIDIA H20 96GB",
        vram_gb=96.0,
        mem_bw_gbs=4000.0,
        capex_cny=125_000,
        monthly_rent_cny=7_500,
        power_kw=0.65,
        note="High VRAM + 4 TB/s bandwidth; strong for MoE & long-context decode",
    ),
    "h200-141g": GpuPreset(
        name="NVIDIA H200 141GB",
        vram_gb=141.0,
        mem_bw_gbs=4800.0,
        capex_cny=280_000,
        monthly_rent_cny=18_000,
        power_kw=1.10,
        note="Flagship throughput & VRAM; best utilized under sustained high load",
    ),
    "ascend-910b-64g": GpuPreset(
        name="Huawei Ascend 910B 64GB",
        vram_gb=64.0,
        mem_bw_gbs=1600.0,
        capex_cny=110_000,
        monthly_rent_cny=6_500,
        power_kw=0.65,
        note="Domestic compliance (Xinchuang); verify MindIE/vLLM-Ascend operator matrix",
    ),
}


def next_tp_size(raw_gpus: int) -> int:
    """Round GPU count per replica up to a standard tensor-parallel degree."""
    if raw_gpus <= 1:
        return 1
    for tp in (2, 4, 8, 16, 32):
        if raw_gpus <= tp:
            return tp
    return raw_gpus


def calculate(args: argparse.Namespace) -> None:
    model = MODEL_PRESETS[args.model]
    gpu = GPU_PRESETS[args.gpu]

    quant_bits = args.quant_bits if args.quant_bits is not None else model.default_quant_bits
    kv_scale = 0.5 if args.kv_dtype == "fp8" else 1.0

    # 1. VRAM estimation for one replica handling target concurrency (or slice)
    weights_gb = model.total_params_b * (quant_bits / 8.0) * 1.05
    kv_per_req_gb = (
        (model.kv_bytes_per_token_fp16 * kv_scale * args.ctx_len) / (1024**3)
        + (model.fixed_state_mb_per_req / 1024.0)
    )
    kv_total_gb = kv_per_req_gb * args.concurrency
    required_vram_gb = (weights_gb + kv_total_gb) * (1.0 + args.overhead)

    usable_vram_per_gpu = gpu.vram_gb * args.gpu_util
    raw_gpus_per_replica = math.ceil(required_vram_gb / usable_vram_per_gpu)
    gpus_per_replica = next_tp_size(raw_gpus_per_replica)

    replicas = args.replicas
    total_gpus = gpus_per_replica * replicas

    # Rough bandwidth-bound single-stream decode speed upper bound (active weights)
    active_weights_gb = model.active_params_b * (quant_bits / 8.0)
    est_single_tok_s = (gpu.mem_bw_gbs * gpus_per_replica * 0.65) / max(active_weights_gb, 0.5)

    # 2. 3-Year TCO comparison (CNY)
    years = args.years
    annual_reqs = args.daily_reqs * 365
    uncached_in_tokens = args.avg_in * (1.0 - args.cache_hit)
    cached_in_tokens = args.avg_in * args.cache_hit

    # Route 1: Public Cloud API
    api_cost_per_req = (
        (uncached_in_tokens / 1e6) * args.api_in_price
        + (cached_in_tokens / 1e6) * args.api_cached_in_price
        + (args.avg_out / 1e6) * args.api_out_price
    )
    api_annual = api_cost_per_req * annual_reqs
    api_tco = api_annual * years

    # Route 2: Cloud GPU Rental
    if gpu.monthly_rent_cny > 0:
        rent_annual = total_gpus * gpu.monthly_rent_cny * 12 + args.ops_annual * 0.5
        rent_tco = rent_annual * years
    else:
        rent_annual = None
        rent_tco = None

    # Route 3: On-Prem Purchase
    capex_total = total_gpus * gpu.capex_cny
    elec_annual = total_gpus * gpu.power_kw * 24 * 365 * args.elec_price
    onprem_opex_annual = elec_annual + args.ops_annual
    onprem_tco = capex_total + onprem_opex_annual * years

    # Break-even daily requests (On-Prem vs API over N years)
    breakeven_daily_reqs = (
        (onprem_tco / (years * 365)) / api_cost_per_req if api_cost_per_req > 0 else float("inf")
    )

    print(f"# MaaS 算力与 {years} 年 TCO 测算报告\n")
    print("## 1. 输入假设")
    print(f"- 模型：`{model.name}`（{model.arch_note}）")
    print(f"- 量化：`{quant_bits} bit` ｜ KV Cache 精度：`{args.kv_dtype.upper()}`")
    print(f"- 硬件：`{gpu.name}`（单卡可用显存 {usable_vram_per_gpu:.1f} GB，{gpu.note}）")
    print(
        f"- 负载：峰值并发 `{args.concurrency}`，单请求上下文 `{args.ctx_len:,}` tok，"
        f"日均 `{args.daily_reqs:,}` 请求（均输入 `{args.avg_in:,}` / 均输出 `{args.avg_out:,}`，"
        f"前缀命中率 `{args.cache_hit*100:.0f}%`）"
    )
    print(f"- 高可用副本数：`{replicas}`\n")

    print("## 2. 显存与卡数规划（单副本）")
    print("| 指标 | 估算值 | 说明 |")
    print("| :--- | ---: | :--- |")
    print(f"| 模型权重显存 | {weights_gb:.1f} GB | {model.total_params_b}B × {quant_bits}bit × 1.05 |")
    print(f"| 单请求 KV Cache + 状态 | {kv_per_req_gb:.2f} GB | @{args.ctx_len:,} tokens ({args.kv_dtype.upper()}) |")
    print(f"| 峰值并发 KV Cache 合计 | {kv_total_gb:.1f} GB | {args.concurrency} 并发 |")
    print(f"| 单副本总显存需求（含 {args.overhead*100:.0f}% 开销） | **{required_vram_gb:.1f} GB** | 含激活值/CUDA Graph/碎片预留 |")
    print(f"| 单副本卡数（TP 对齐） | **{gpus_per_replica} 卡** | 原始需 {raw_gpus_per_replica} 卡 |")
    print(f"| 集群总卡数（×{replicas} 副本 HA） | **{total_gpus} 卡** | 总显存 {total_gpus * gpu.vram_gb:.0f} GB |")
    print(f"| 单流 Decode 带宽理论参考 | ~{est_single_tok_s:.0f} tok/s | 仅供量级参考，受实际引擎/MoE 路由效率影响 |\n")

    print(f"## 3. {years} 年总拥有成本（TCO）对比（单位：人民币 ¥）")
    print("| 路线 | 首年/一次性 CapEx | 年化 OpEx（API/租卡/电费/运维） | " f"{years} 年总成本 |")
    print("| :--- | ---: | ---: | ---: |")
    print(f"| 公有云 API | ¥0 | ¥{api_annual:,.0f} | **¥{api_tco:,.0f}** |")
    if rent_tco is not None and rent_annual is not None:
        print(f"| 云上租卡（{total_gpus}×{args.gpu}） | ¥0 | ¥{rent_annual:,.0f} | **¥{rent_tco:,.0f}** |")
    else:
        print(f"| 云上租卡（{args.gpu}） | — | — | 不适用（消费/桌面硬件） |")
    print(f"| 私有化自购（{total_gpus}×{args.gpu}） | ¥{capex_total:,.0f} | ¥{onprem_opex_annual:,.0f} | **¥{onprem_tco:,.0f}** |\n")

    print("## 4. 顾问决策建议")
    cheapest_label = "公有云 API"
    cheapest_val = api_tco
    if rent_tco is not None and rent_tco < cheapest_val:
        cheapest_label, cheapest_val = "云上租卡", rent_tco
    if onprem_tco < cheapest_val:
        cheapest_label, cheapest_val = "私有化自购", onprem_tco

    print(f"- **纯经济性最优**：`{cheapest_label}`（{years} 年 ¥{cheapest_val:,.0f}）。")
    print(f"- **自购盈亏平衡点**：日均约 **{breakeven_daily_reqs:,.0f} 请求** 才会比当前假设的公有云 API 更省钱。")
    if args.gpu == "m4-max-128g" and args.concurrency > 4:
        print("- **架构预警**：M4 Max 适合个人/PoC/小并发；并发 >4 且对 TTFT 敏感的生产环境请改选 `l40s-48g` 或 `h20-96g`。")
    if args.replicas < 2:
        print("- **高可用预警**：当前按单副本测算，存在单点故障风险；核心生产建议将 `--replicas` 设为 `2`。")
    if args.gpu == "ascend-910b-64g":
        print("- **信创预警**：请先核对目标模型在 MindIE / vLLM-Ascend 的算子支持矩阵并预留适配周期。")


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        description="Enterprise MaaS VRAM Sizing & 3-Year TCO Calculator"
    )
    p.add_argument("--model", choices=sorted(MODEL_PRESETS), default="qwen4-35b-a3b")
    p.add_argument("--gpu", choices=sorted(GPU_PRESETS), default="l40s-48g")
    p.add_argument("--quant-bits", type=float, default=None, help="Override weight bits (e.g. 4.5, 8, 16)")
    p.add_argument("--kv-dtype", choices=("fp16", "fp8"), default="fp8", help="KV cache precision")
    p.add_argument("--ctx-len", type=int, default=32768, help="Max context length per request")
    p.add_argument("--concurrency", type=int, default=16, help="Peak concurrent requests per replica")
    p.add_argument("--replicas", type=int, default=2, help="Number of replicas (2 for HA)")
    p.add_argument("--overhead", type=float, default=0.15, help="Activation/fragmentation overhead ratio")
    p.add_argument("--gpu-util", type=float, default=0.90, help="Usable VRAM ratio per GPU")

    # Traffic & pricing inputs (defaults in CNY)
    p.add_argument("--daily-reqs", type=int, default=20_000, help="Average daily requests")
    p.add_argument("--avg-in", type=int, default=4_000, help="Average input tokens per request")
    p.add_argument("--avg-out", type=int, default=800, help="Average output tokens per request")
    p.add_argument("--cache-hit", type=float, default=0.5, help="Prefix cache hit ratio (0.0-1.0)")
    p.add_argument("--api-in-price", type=float, default=2.0, help="Cloud API input price (CNY / 1M tok)")
    p.add_argument("--api-cached-in-price", type=float, default=0.5, help="Cloud API cached input price (CNY / 1M tok)")
    p.add_argument("--api-out-price", type=float, default=8.0, help="Cloud API output price (CNY / 1M tok)")
    p.add_argument("--ops-annual", type=float, default=150_000, help="Annual GPU ops/labor cost (CNY)")
    p.add_argument("--elec-price", type=float, default=1.0, help="Electricity price (CNY / kWh)")
    p.add_argument("--years", type=int, default=3, help="TCO horizon in years")
    return p


if __name__ == "__main__":
    calculate(build_parser().parse_args())
