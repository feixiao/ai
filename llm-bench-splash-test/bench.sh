#!/bin/bash
# Run the official llm-benchmark suite (https://llm-bench.io) against LM Studio.
# Usage: ./bench.sh [model_id] [context_option] [thinking_mode]
#
#   model_id        LM Studio model id, e.g. unsloth/qwen4-35b-a3b
#                   (default: unsloth/qwen4-35b-a3b)
#   context_option  1=8K 2=16K 3=32K 4=64K 5=custom   (default: 4)
#   thinking_mode   1=model default 2=on 3=off        (default: 3)
#
# Env overrides:
#   BENCH_TOOL      tool name for --tool            (default: "LM Studio")
#   BENCH_ENDPOINT  OpenAI-compatible server URL; when set, used via --endpoint
#                   instead of --tool (e.g. Splash CLI at http://127.0.0.1:8000)
#   LLM_BENCHMARK   path to the llm-benchmark binary
#
# Notes:
# - The suite unloads other models, reloads the target at the chosen context,
#   runs its scenarios and submits results to llm-bench.io on success.
# - Reasoning-heavy models can burn a small context entirely in thinking tokens
#   and abort the run; hence the 64K-context default with thinking off.
# - This LM Studio build serves only the OpenAI-compatible API, which ignores
#   "thinking off"; the tool then records the run as thinking observed.

set -euo pipefail

BENCH="${LLM_BENCHMARK:-}"
if [ -z "$BENCH" ]; then
  BENCH="$(command -v llm-benchmark || true)"
fi
[ -n "$BENCH" ] || BENCH="$HOME/.local/bin/llm-benchmark"
if [ ! -x "$BENCH" ]; then
  echo "error: llm-benchmark not found; install with:" >&2
  echo "  curl -fsSL https://llm-bench.io/install.sh | bash" >&2
  exit 1
fi

MODEL="${1:-unsloth/qwen4-35b-a3b}"
CTX="${2:-4}"
THINK="${3:-3}"

echo "=== llm-bench-splash-test: official suite ==="
echo "Model:    $MODEL"
echo "Context:  option $CTX (1=8K 2=16K 3=32K 4=64K 5=custom)"
echo "Thinking: option $THINK (1=default 2=on 3=off)"
echo

# Answer the interactive prompts non-interactively; trailing newlines cover
# optional follow-up prompts (KV cache dtype, thinking effort) with defaults.
if [ -n "${BENCH_ENDPOINT:-}" ]; then
  printf '%s\n%s\n\n\n\n' "$CTX" "$THINK" |
    "$BENCH" benchmark --endpoint "$BENCH_ENDPOINT" --model "$MODEL"
else
  printf '%s\n%s\n\n\n\n' "$CTX" "$THINK" |
    "$BENCH" benchmark --tool "${BENCH_TOOL:-LM Studio}" --model "$MODEL"
fi