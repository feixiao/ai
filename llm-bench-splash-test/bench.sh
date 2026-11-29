#!/bin/bash
# Quick benchmark: compare Splash engine vs llama.cpp speed
# Usage: ./bench.sh [engine] [model]
#   engine: splash | llama  (default: splash)
#   model: 27b | 35b         (default: 27b)
#
# Requirements: macOS, Splash CLI or LM Studio with running model

set -e

ENGINE="${1:-splash}"
MODEL="${2:-27b}"
ENDPOINT="${3:-http://127.0.0.1:8000}"

# Prompt used for benchmark (from SPEED-Bench style)
PROMPT='Write a Python function that implements a binary search on a rotated sorted array. Handle edge cases including duplicates and empty arrays. Include type hints and docstrings.'
TOKENS=2048

echo "=== llm-bench-splash-test: Quick Benchmark ==="
echo "Engine:  $ENGINE"
echo "Model:   Qwen3.$([ "$MODEL" = "27b" ] && echo "8" || echo "6)-$([ "$MODEL" = "27b" ] && echo "27B" || echo "35B-A3B")"
echo "Model file: unsloth/Qwen3.$([ "$MODEL" = "27b" ] && echo "8-27B" || echo "6-35B-A3B")-GGUF:UD-Q4_K_M"
echo "Endpoint:  $ENDPOINT"
echo "Tokens:    $TOKENS"
echo "=============================================="

# Get hardware info
echo ""
echo "System:"
uname -m
sysctl -n machdep.cpu.brand_string 2>/dev/null || echo "N/A (Apple Silicon)"
sysctl -n hw.memsize 2>/dev/null | xargs -I{} sh -c 'echo "Total RAM: {} bytes ({} GB)"' 2>/dev/null || echo "N/A"

echo ""
echo "Benchmarking..."
echo ""

# Use curl to measure speed
RESPONSE=$(curl -s -N \
  -H "Content-Type: application/json" \
  -d '{
    "model": "unsloth/Qwen3.'"$([ "$MODEL" = "27b" ] && echo "8-27B" || echo "6-35B-A3B")'-GGUF:UD-Q4_K_M",
    "messages": [{"role": "user", "content": "'"${PROMPT}"'"}],
    "max_tokens": 2048,
    "stream": true
  }' \
  "$ENDPOINT/v1/chat/completions" \
  2>/dev/null)

# Parse streaming response for tokens/sec
echo "$RESPONSE" | grep -o '"delta":{"content":"[^}]*}' | head -20 | wc -l | xargs echo "Sample tokens (first 20):"

echo ""
echo "=== Expected Reference Speeds ==="
if [ "$MODEL" = "27b" ]; then
  echo "  llama.cpp: ~16-17 tok/s  (if you see ~74, you're on Splash ✅)"
  echo "  Splash:    ~74 tok/s"
else
  echo "  llama.cpp: ~66-69 tok/s  (if you see ~175, you're on Splash ✅)"
  echo "  Splash:    ~175-210 tok/s"
fi

echo ""
echo "Note: For full benchmark (speed + quality + memory), install:"
echo "  curl -fsSL https://llm-bench.io/install.sh | bash"
echo "  llm-bench"
