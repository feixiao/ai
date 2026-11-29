#!/usr/bin/env python3
"""200K-context throughput benchmark for LM Studio (Splash + DFlash2).

Measures cold 200K prefill speed (TTFT, prefill tok/s), 200K-context decode
speed (decode tok/s), and optional warm prefix-cache speed across models.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
import time
import urllib.error
import urllib.request
import uuid

DEFAULT_MODELS = ["qwen3.8-27b", "qwen3.6-35b-a3b"]
DEFAULT_ENDPOINT = "http://127.0.0.1:1234"

SERVICES = ("auth-gw", "order-core", "inventory", "billing", "search-idx", "cache-proxy", "notifier")
ACTIONS = ("commit", "rollback", "evict", "retry", "timeout", "checksum", "reindex", "compact")
REGIONS = ("us-west-2", "eu-central-1", "ap-northeast-1", "ap-southeast-1")


def find_lms() -> str:
    """Locate the LM Studio CLI binary."""
    found = shutil.which("lms")
    if found:
        return found
    fallback = os.path.expanduser("~/.lmstudio/bin/lms")
    if os.path.exists(fallback):
        return fallback
    raise FileNotFoundError("lms CLI not found in PATH or ~/.lmstudio/bin/lms")


def http_json(url: str, payload: dict | None = None, timeout: int = 1800) -> dict:
    """Perform a GET or POST JSON request and return the parsed body."""
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_models(endpoint: str) -> list[dict]:
    """Query LM Studio /api/v0/models."""
    return http_json(f"{endpoint}/api/v0/models", timeout=30).get("data", [])


def get_hardware_info() -> dict:
    """Collect Apple Silicon chip and memory size."""
    def run_sysctl(key: str) -> str:
        try:
            return subprocess.check_output(["sysctl", "-n", key], text=True).strip()
        except Exception:
            return "N/A"

    mem_raw = run_sysctl("hw.memsize")
    mem_gb = round(int(mem_raw) / (1024 ** 3), 1) if mem_raw.isdigit() else 0
    return {
        "chip": run_sysctl("machdep.cpu.brand_string"),
        "ram_gb": mem_gb,
        "arch": os.uname().machine,
    }


def get_active_splash_args() -> list[str]:
    """Return command lines of any running splash_engine processes."""
    try:
        out = subprocess.check_output(["ps", "aux"], text=True)
    except Exception:
        return []
    return [line.strip() for line in out.splitlines() if "splash_engine" in line]


def ensure_model_loaded(
    endpoint: str,
    model_id: str,
    context_length: int,
    allow_switch: bool,
    parallel: int | None = None,
    force_reload: bool = False,
) -> dict:
    """Ensure target model is loaded with at least context_length."""
    models = {m["id"]: m for m in get_models(endpoint)}
    if model_id not in models:
        raise RuntimeError(f"Model '{model_id}' not found in LM Studio. Available: {sorted(models)}")

    info = models[model_id]
    if (
        not force_reload
        and info.get("state") == "loaded"
        and info.get("loaded_context_length", 0) >= context_length
    ):
        return info

    if not allow_switch:
        raise RuntimeError(
            f"Model '{model_id}' not loaded with context>={context_length} "
            f"(state={info.get('state')}, loaded_ctx={info.get('loaded_context_length')})"
        )

    lms = find_lms()
    print(f"[{model_id}] Unloading previous models...", flush=True)
    subprocess.run([lms, "unload", "--all"], check=True)
    cmd = [lms, "load", model_id, "-c", str(context_length), "-y"]
    if parallel is not None:
        cmd.extend(["--parallel", str(parallel)])
    print(f"[{model_id}] Loading with context={context_length}, parallel={parallel or 'default'}...", flush=True)
    subprocess.run(cmd, check=True)

    deadline = time.time() + 180
    while time.time() < deadline:
        refreshed = {m["id"]: m for m in get_models(endpoint)}.get(model_id, {})
        if refreshed.get("state") == "loaded":
            return refreshed
        time.sleep(1.0)
    raise TimeoutError(f"Timed out waiting for '{model_id}' to report state=loaded")


def make_log_lines(count: int, seed_offset: int = 0) -> str:
    """Build varied synthetic telemetry lines to avoid degenerate repetition."""
    lines = []
    for i in range(count):
        n = i + seed_offset
        svc = SERVICES[n % len(SERVICES)]
        act = ACTIONS[(n * 7 + 3) % len(ACTIONS)]
        reg = REGIONS[(n * 5 + 1) % len(REGIONS)]
        lat = 11 + ((n * 193) % 887)
        code = 200 if (n % 11) else (503 if (n % 23 == 0) else 429)
        tx = (n * 2654435761) & 0xFFFFFFFF
        lines.append(
            f"[{n:06d}] region={reg} svc={svc} op={act} status={code} "
            f"latency_ms={lat} shard={n % 64} tx=0x{tx:08x}"
        )
    return "\n".join(lines)


def build_prompt(run_id: str, num_lines: int, question: str) -> str:
    """Assemble a prompt with a unique leading nonce to control prefix caching."""
    header = f"Benchmark Session: {run_id}\nAnalyze the following telemetry trace:\n"
    body = make_log_lines(num_lines) if num_lines > 0 else ""
    footer = f"\n\nTask: {question}"
    return f"{header}{body}{footer}"


def chat_once(
    endpoint: str,
    model_id: str,
    prompt: str,
    max_tokens: int,
    timeout: int,
) -> dict:
    """Send a single non-streaming /api/v0/chat/completions request and time it."""
    payload = {
        "model": model_id,
        "messages": [{"role": "user", "content": prompt}],
        "max_tokens": max_tokens,
        "stream": False,
    }
    t0 = time.perf_counter()
    resp = http_json(f"{endpoint}/api/v0/chat/completions", payload=payload, timeout=timeout)
    wall_s = time.perf_counter() - t0
    resp["_wall_seconds"] = wall_s
    return resp


def calibrate_lines(
    endpoint: str,
    model_id: str,
    target_tokens: int,
    question: str,
) -> tuple[int, int]:
    """Measure tokenizer density and compute line count for target_tokens."""
    sample_lines = 400
    base_resp = chat_once(
        endpoint,
        model_id,
        build_prompt(f"cal-base-{uuid.uuid4().hex[:8]}", 0, question),
        max_tokens=1,
        timeout=120,
    )
    sample_resp = chat_once(
        endpoint,
        model_id,
        build_prompt(f"cal-sample-{uuid.uuid4().hex[:8]}", sample_lines, question),
        max_tokens=1,
        timeout=120,
    )
    base_tokens = base_resp["usage"]["prompt_tokens"]
    sample_tokens = sample_resp["usage"]["prompt_tokens"]
    tokens_per_line = (sample_tokens - base_tokens) / sample_lines
    est_lines = max(1, round((target_tokens - base_tokens) / tokens_per_line))
    return est_lines, round(tokens_per_line, 3)


def summarize_response(label: str, resp: dict) -> dict:
    """Extract standardized timing and throughput metrics from a response."""
    usage = resp.get("usage", {})
    stats = resp.get("stats", {})
    runtime = resp.get("runtime", {})
    model_info = resp.get("model_info", {})

    prompt_tokens = usage.get("prompt_tokens", 0)
    completion_tokens = usage.get("completion_tokens", 0)
    ttft = float(stats.get("time_to_first_token", 0.0) or 0.0)
    gen_time = float(stats.get("generation_time", 0.0) or 0.0)
    decode_tps = float(stats.get("tokens_per_second", 0.0) or 0.0)
    prefill_tps = (prompt_tokens / ttft) if ttft > 0 else 0.0

    return {
        "phase": label,
        "model": resp.get("model"),
        "runtime": f"{runtime.get('name', '?')}@{runtime.get('version', '?')}",
        "arch": model_info.get("arch"),
        "quant": model_info.get("quant"),
        "context_length": model_info.get("context_length"),
        "prompt_tokens": prompt_tokens,
        "completion_tokens": completion_tokens,
        "ttft_s": round(ttft, 3),
        "prefill_tps": round(prefill_tps, 2),
        "decode_tps": round(decode_tps, 2),
        "generation_time_s": round(gen_time, 3),
        "wall_time_s": round(resp.get("_wall_seconds", 0.0), 3),
        "stop_reason": stats.get("stop_reason"),
    }


def benchmark_model(
    endpoint: str,
    model_id: str,
    target_tokens: int,
    max_tokens: int,
    context_length: int,
    allow_switch: bool,
    run_warm: bool,
    timeout: int,
    parallel: int | None = None,
    force_reload: bool = False,
) -> list[dict]:
    """Run calibration, cold 200K test, and optional warm-prefix 200K test."""
    loaded = ensure_model_loaded(
        endpoint,
        model_id,
        context_length,
        allow_switch,
        parallel=parallel,
        force_reload=force_reload,
    )
    print(
        f"\n=== Testing {model_id} (arch={loaded.get('arch')}, "
        f"quant={loaded.get('quantization')}, ctx={loaded.get('loaded_context_length')}) ===",
        flush=True,
    )
    for proc in get_active_splash_args():
        print(f"Active engine: {proc}", flush=True)

    cold_q = (
        "Write a thorough technical incident report covering top failing services, "
        "regional latency patterns, retry anomalies, and concrete remediation steps."
    )
    num_lines, tpl = calibrate_lines(endpoint, model_id, target_tokens, cold_q)
    print(f"[{model_id}] Calibration: ~{tpl} tok/line -> using {num_lines} lines for ~{target_tokens} tokens", flush=True)

    run_id = f"cold-{uuid.uuid4().hex[:12]}"
    cold_prompt = build_prompt(run_id, num_lines, cold_q)
    print(f"[{model_id}] Running COLD {target_tokens}-token benchmark (prompt_bytes={len(cold_prompt):,}, max_tokens={max_tokens})...", flush=True)
    cold_resp = chat_once(endpoint, model_id, cold_prompt, max_tokens=max_tokens, timeout=timeout)
    cold_summary = summarize_response("cold", cold_resp)
    print(f"[{model_id}] COLD result: {json.dumps(cold_summary, ensure_ascii=False)}", flush=True)

    results = [cold_summary]
    if run_warm:
        warm_q = (
            "List the 5 most frequent error patterns in the trace above and provide a "
            "step-by-step mitigation checklist with priority levels."
        )
        warm_prompt = build_prompt(run_id, num_lines, warm_q)
        print(f"[{model_id}] Running WARM prefix-cache {target_tokens}-token benchmark...", flush=True)
        warm_resp = chat_once(endpoint, model_id, warm_prompt, max_tokens=max_tokens, timeout=timeout)
        warm_summary = summarize_response("warm", warm_resp)
        print(f"[{model_id}] WARM result: {json.dumps(warm_summary, ensure_ascii=False)}", flush=True)
        results.append(warm_summary)

    return results


def print_table(rows: list[dict]) -> None:
    """Print a Markdown comparison table."""
    print("\n| Model | Phase | Prompt Tokens | Completion Tokens | TTFT (s) | Prefill (tok/s) | Decode (tok/s) | Wall (s) |")
    print("|---|---|---:|---:|---:|---:|---:|---:|")
    for r in rows:
        print(
            f"| {r['model']} | {r['phase']} | {r['prompt_tokens']:,} | "
            f"{r['completion_tokens']} | {r['ttft_s']:.3f} | "
            f"{r['prefill_tps']:.2f} | {r['decode_tps']:.2f} | {r['wall_time_s']:.2f} |"
        )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark 200K-context TPS on LM Studio Splash")
    parser.add_argument(
        "--models",
        default=",".join(DEFAULT_MODELS),
        help="Comma-separated LM Studio model IDs (default: qwen3.8-27b,qwen3.6-35b-a3b)",
    )
    parser.add_argument("--target-tokens", type=int, default=200_000, help="Target prompt tokens (default: 200000)")
    parser.add_argument("--max-tokens", type=int, default=512, help="Output tokens per request (default: 512)")
    parser.add_argument("--context-length", type=int, default=262_144, help="LM Studio context length when loading")
    parser.add_argument("--parallel", type=int, default=None, help="Optional --parallel count passed to lms load")
    parser.add_argument("--reload", action="store_true", help="Force unload/reload even if model is already loaded")
    parser.add_argument("--endpoint", default=DEFAULT_ENDPOINT, help="LM Studio base URL")
    parser.add_argument("--no-switch", action="store_true", help="Do not unload/load models via lms")
    parser.add_argument("--skip-warm", action="store_true", help="Skip the warm prefix-cache follow-up run")
    parser.add_argument("--timeout", type=int, default=1800, help="HTTP request timeout in seconds (default: 1800)")
    parser.add_argument("--json-out", default="", help="Optional path to write raw JSON summary")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    hw = get_hardware_info()
    print(f"Hardware: {hw['chip']} | {hw['ram_gb']} GB RAM | {hw['arch']}", flush=True)
    print(f"Endpoint: {args.endpoint} | Target prompt: {args.target_tokens:,} tok | Max output: {args.max_tokens} tok", flush=True)

    all_rows: list[dict] = []
    model_ids = [m.strip() for m in args.models.split(",") if m.strip()]
    for model_id in model_ids:
        rows = benchmark_model(
            endpoint=args.endpoint,
            model_id=model_id,
            target_tokens=args.target_tokens,
            max_tokens=args.max_tokens,
            context_length=args.context_length,
            allow_switch=not args.no_switch,
            run_warm=not args.skip_warm,
            timeout=args.timeout,
            parallel=args.parallel,
            force_reload=args.reload,
        )
        all_rows.extend(rows)

    print_table(all_rows)
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as f:
            json.dump({"hardware": hw, "results": all_rows}, f, indent=2, ensure_ascii=False)
        print(f"\nSaved JSON results to {args.json_out}")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except urllib.error.URLError as exc:
        print(f"HTTP error: {exc}", file=sys.stderr)
        raise SystemExit(1)
