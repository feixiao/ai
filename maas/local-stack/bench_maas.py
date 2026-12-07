#!/usr/bin/env python3
"""Zero-dependency MaaS Benchmark Tool (Concurrency Sweep + Prefix Cache + Smoke).

Works against any OpenAI-compatible SSE `/v1/chat/completions` endpoint:
  - LiteLLM Proxy (http://127.0.0.1:4000/v1)
  - LM Studio     (http://127.0.0.1:1234/v1)
  - Splash CLI    (http://127.0.0.1:8000/v1)
  - mlx_lm.server (http://127.0.0.1:8080/v1)
  - vLLM / SGLang (http://127.0.0.1:8000/v1)
"""

from __future__ import annotations

import argparse
import concurrent.futures
import json
import statistics
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from typing import Any


@dataclass
class RequestResult:
    ok: bool
    status: int
    ttft_s: float
    wall_s: float
    prompt_tokens: int
    completion_tokens: int
    reasoning_tokens: int
    tokens_estimated: bool
    error: str = ""


def percentile(values: list[float], p: float) -> float:
    if not values:
        return 0.0
    xs = sorted(values)
    if len(xs) == 1:
        return xs[0]
    k = (len(xs) - 1) * (p / 100.0)
    f = int(k)
    c = min(f + 1, len(xs) - 1)
    return xs[f] + (xs[c] - xs[f]) * (k - f)


def stream_chat_once(
    base_url: str,
    api_key: str,
    model: str,
    messages: list[dict[str, str]],
    max_tokens: int,
    timeout: float,
    temperature: float,
) -> RequestResult:
    url = base_url.rstrip("/") + "/chat/completions"
    payload = {
        "model": model,
        "messages": messages,
        "max_tokens": max_tokens,
        "temperature": temperature,
        "stream": True,
        "stream_options": {"include_usage": True},
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={
            "Content-Type": "application/json",
            "Authorization": f"Bearer {api_key}",
        },
        method="POST",
    )

    t0 = time.perf_counter()
    first_token_t: float | None = None
    chunk_deltas = 0
    reasoning_chunks = 0
    usage: dict[str, Any] = {}

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = resp.status
            for raw_line in resp:
                line = raw_line.decode("utf-8", errors="replace").strip()
                if not line or not line.startswith("data:"):
                    continue
                body = line[5:].strip()
                if body == "[DONE]":
                    break
                try:
                    event = json.loads(body)
                except json.JSONDecodeError:
                    continue

                if event.get("usage"):
                    usage = event["usage"]

                choices = event.get("choices") or []
                if choices:
                    delta = choices[0].get("delta") or {}
                    content = delta.get("content")
                    reasoning = delta.get("reasoning_content") or delta.get("reasoning")
                    if content or reasoning:
                        if first_token_t is None:
                            first_token_t = time.perf_counter()
                        chunk_deltas += 1
                        if reasoning and not content:
                            reasoning_chunks += 1

        wall_s = time.perf_counter() - t0
        ttft_s = (first_token_t - t0) if first_token_t is not None else wall_s

        if usage and usage.get("completion_tokens") is not None:
            prompt_tokens = int(usage.get("prompt_tokens") or 0)
            completion_tokens = int(usage.get("completion_tokens") or 0)
            details = usage.get("completion_tokens_details") or {}
            reasoning_tokens = int(details.get("reasoning_tokens") or 0)
            estimated = False
        else:
            prompt_tokens = 0
            completion_tokens = chunk_deltas
            reasoning_tokens = reasoning_chunks
            estimated = True

        return RequestResult(
            ok=True,
            status=status,
            ttft_s=ttft_s,
            wall_s=wall_s,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            reasoning_tokens=reasoning_tokens,
            tokens_estimated=estimated,
        )
    except urllib.error.HTTPError as e:
        wall_s = time.perf_counter() - t0
        msg = e.read().decode("utf-8", errors="replace")[:200]
        return RequestResult(False, e.code, wall_s, wall_s, 0, 0, 0, True, f"HTTP {e.code}: {msg}")
    except Exception as e:
        wall_s = time.perf_counter() - t0
        return RequestResult(False, 0, wall_s, wall_s, 0, 0, 0, True, str(e))


def run_health(args: argparse.Namespace) -> int:
    models_url = args.base_url.rstrip("/") + "/models"
    req = urllib.request.Request(
        models_url, headers={"Authorization": f"Bearer {args.api_key}"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            data = json.loads(resp.read().decode("utf-8", errors="replace"))
            ids = [m.get("id") for m in data.get("data", [])]
            print(f"[OK] GET /models -> {len(ids)} models: {ids[:10]}")
    except Exception as e:
        print(f"[FAIL] GET {models_url}: {e}", file=sys.stderr)
        return 1

    res = stream_chat_once(
        args.base_url,
        args.api_key,
        args.model,
        [{"role": "user", "content": "Reply with exactly: PONG"}],
        max_tokens=32,
        timeout=args.timeout,
        temperature=0.0,
    )
    if not res.ok:
        print(f"[FAIL] Smoke chat failed: {res.error}", file=sys.stderr)
        return 1
    est = " [est]" if res.tokens_estimated else ""
    print(
        f"[OK] Smoke chat model={args.model} TTFT={res.ttft_s:.2f}s "
        f"wall={res.wall_s:.2f}s out_tokens={res.completion_tokens}{est}"
    )
    return 0


def run_concurrency(args: argparse.Namespace) -> int:
    levels = [int(x.strip()) for x in args.levels.split(",") if x.strip()]
    base_messages = [
        {"role": "system", "content": "You are a concise technical assistant."},
        {
            "role": "user",
            "content": (
                "Explain Continuous Batching, PagedAttention, and Prefix Caching "
                "in LLM serving in 6 bullet points with concrete tradeoffs."
            ),
        },
    ]

    print(f"# MaaS 并发压测报告 (`{args.model}` @ `{args.base_url}`)\n")
    print("| 并发数 | 成功/总数 | TTFT P50 (s) | TTFT P95 (s) | 单流均速 (tok/s) | 系统总吞吐 (tok/s) | 备注 |")
    print("| ---: | :---: | ---: | ---: | ---: | ---: | :--- |")

    for c in levels:
        total_reqs = max(c, args.requests_per_level)
        t_batch_start = time.perf_counter()
        results: list[RequestResult] = []
        with concurrent.futures.ThreadPoolExecutor(max_workers=c) as ex:
            futs = [
                ex.submit(
                    stream_chat_once,
                    args.base_url,
                    args.api_key,
                    args.model,
                    base_messages,
                    args.max_tokens,
                    args.timeout,
                    0.2,
                )
                for _ in range(total_reqs)
            ]
            for f in concurrent.futures.as_completed(futs):
                results.append(f.result())
        batch_wall = time.perf_counter() - t_batch_start

        oks = [r for r in results if r.ok]
        errs = [r for r in results if not r.ok]
        if oks:
            ttfts = [r.ttft_s for r in oks]
            per_stream_tps = [
                r.completion_tokens / max(r.wall_s - r.ttft_s, 0.001)
                for r in oks
                if r.completion_tokens > 0
            ]
            total_out = sum(r.completion_tokens for r in oks)
            sys_tps = total_out / max(batch_wall, 0.001)
            avg_stream = statistics.mean(per_stream_tps) if per_stream_tps else 0.0
            any_est = any(r.tokens_estimated for r in oks)
            note_parts = []
            if any_est:
                note_parts.append("tok按SSE块估算")
            if errs:
                codes = sorted({e.status for e in errs})
                note_parts.append(f"失败状态码:{codes}")
            note = "; ".join(note_parts) or "OK"
            print(
                f"| {c} | {len(oks)}/{total_reqs} | {percentile(ttfts, 50):.2f} | "
                f"{percentile(ttfts, 95):.2f} | {avg_stream:.1f} | {sys_tps:.1f} | {note} |"
            )
        else:
            sample_err = errs[0].error if errs else "unknown"
            print(f"| {c} | 0/{total_reqs} | — | — | — | — | 全部失败: {sample_err} |")
    return 0


def run_prefix_cache(args: argparse.Namespace) -> int:
    # Build a deterministic long system prompt (~4 chars/token rough scale)
    block = (
        "Policy section {i}: All production MaaS endpoints must enforce TPM and RPM quotas, "
        "emit OpenTelemetry traces, strip PII fields (phone, national_id, api_secret), "
        "and route repeated system prompts to cache-warmed replicas. "
    )
    repeats = max(10, args.prefix_tokens // 38)
    long_system = "\n".join(block.format(i=i) for i in range(repeats))

    cold_msgs = [
        {"role": "system", "content": long_system},
        {"role": "user", "content": "Summarize the top 3 mandatory policies in one sentence."},
    ]
    warm_msgs = [
        {"role": "system", "content": long_system},
        {"role": "user", "content": "Which PII fields must be stripped? Reply in 10 words."},
    ]

    print(f"# Prefix Caching 实测 (`{args.model}` @ `{args.base_url}`)\n")
    cold = stream_chat_once(
        args.base_url, args.api_key, args.model, cold_msgs, args.max_tokens, args.timeout, 0.0
    )
    warm = stream_chat_once(
        args.base_url, args.api_key, args.model, warm_msgs, args.max_tokens, args.timeout, 0.0
    )

    if not cold.ok or not warm.ok:
        print(f"Cold err: {cold.error}\nWarm err: {warm.error}", file=sys.stderr)
        return 1

    speedup = cold.ttft_s / max(warm.ttft_s, 0.001)
    print("| 阶段 | Prompt Tokens | TTFT (s) | 总耗时 (s) | Output Tokens |")
    print("| :--- | ---: | ---: | ---: | ---: |")
    print(f"| Cold（首次冷计算） | {cold.prompt_tokens} | {cold.ttft_s:.2f} | {cold.wall_s:.2f} | {cold.completion_tokens} |")
    print(f"| Warm（前缀缓存命中） | {warm.prompt_tokens} | **{warm.ttft_s:.2f}** | **{warm.wall_s:.2f}** | {warm.completion_tokens} |")
    print(f"\nTTFT 加速比：**{speedup:.1f}×**")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Zero-dependency MaaS Benchmark CLI")
    p.add_argument("--mode", choices=("health", "concurrency", "prefix-cache"), default="concurrency")
    p.add_argument("--base-url", default="http://127.0.0.1:4000/v1", help="OpenAI-compatible base URL")
    p.add_argument("--api-key", default="sk-maas-local-master", help="Bearer API key")
    p.add_argument("--model", default="corp-chat", help="Target model alias or ID")
    p.add_argument("--levels", default="1,4,8", help="Comma-separated concurrency levels")
    p.add_argument("--requests-per-level", type=int, default=4, help="Min requests per concurrency level")
    p.add_argument("--max-tokens", type=int, default=256, help="max_tokens per request")
    p.add_argument("--prefix-tokens", type=int, default=4000, help="Target prefix tokens for prefix-cache test")
    p.add_argument("--timeout", type=float, default=120.0, help="Per-request timeout seconds")
    return p


def main() -> int:
    args = build_parser().parse_args()
    if args.mode == "health":
        return run_health(args)
    if args.mode == "prefix-cache":
        return run_prefix_cache(args)
    return run_concurrency(args)


if __name__ == "__main__":
    raise SystemExit(main())
