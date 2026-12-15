#!/usr/bin/env bash
# M4 Max 128GB local MaaS status checker
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

LMS_BIN="/Users/frank/.lmstudio/bin/lms"
[[ -x "$LMS_BIN" ]] || LMS_BIN="$(command -v lms 2>/dev/null || true)"

log() { printf '[maas] %s\n' "$*"; }

# 1. LM Studio server
if [[ -n "$LMS_BIN" && -x "$LMS_BIN" ]]; then
  log "LM Studio server:"
  env -u BUN_OPTIONS -u NODE_OPTIONS "$LMS_BIN" server status 2>/dev/null || log "  (not running)"
  log "LM Studio models:"
  env -u BUN_OPTIONS -u NODE_OPTIONS "$LMS_BIN" ps 2>/dev/null || log "  (none loaded)"
else
  log "LM Studio: lms not found"
fi

# 2. Docker services
if command -v docker >/dev/null 2>&1; then
  log ""
  log "Docker services:"
  if docker info >/dev/null 2>&1; then
    docker compose ps --format "table {{.Name}}\t{{.State}}\t{{.Status}}" 2>/dev/null || log "  (no containers)"
  else
    log "  (Docker daemon not running)"
  fi
fi

# 2b. Caffeinate
if [[ -f .caffeinate.pid ]] && kill -0 "$(cat .caffeinate.pid 2>/dev/null)" 2>/dev/null; then
  log ""
  log "Caffeinate: running (pid $(cat .caffeinate.pid))"
fi

# 3. Health endpoints
log ""
log "Health endpoints:"
if curl -fsS http://127.0.0.1:1234/v1/models >/dev/null 2>&1; then
  log "  LM Studio (1234): OK"
else
  log "  LM Studio (1234): FAIL"
fi
if curl -fsS http://127.0.0.1:4000/health/liveness >/dev/null 2>&1; then
  log "  LiteLLM (4000): OK"
else
  log "  LiteLLM (4000): FAIL"
fi

# 4. GPU / memory
log ""
log "Hardware:"
sysctl -n machdep.cpu.brand_string 2>/dev/null | sed 's/^/  CPU: /' || true
sysctl -n hw.memsize 2>/dev/null | awk '{printf "  RAM: %.0fGB\n", $1/1024/1024/1024}' || true