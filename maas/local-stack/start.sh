#!/usr/bin/env bash
# M4 Max 128GB local MaaS one-click launcher
# LM Studio (Qwen4-35B-A3B) + LiteLLM Proxy + Postgres
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

LMS_BIN="/Users/frank/.lmstudio/bin/lms"
LMS_PORT=1234
LMS_MODEL="${LMS_MODEL:-mlx-community/qwen4-35b-a3b}"
LITELLM_PORT=4000

log() { printf '[maas] %s\n' "$*"; }
die() { printf '[maas] ERROR: %s\n' "$*" >&2; exit 1; }
run_lms() { env -u BUN_OPTIONS -u NODE_OPTIONS "$LMS_BIN" "$@"; }

# 1. Preflight checks (lms + Docker daemon)
if [[ ! -x "$LMS_BIN" ]]; then
  LMS_BIN="$(command -v lms 2>/dev/null || true)"
fi
[[ -n "$LMS_BIN" && -x "$LMS_BIN" ]] || die "lms not found (install LM Studio or set LMS_BIN)"
command -v docker >/dev/null 2>&1 || die "docker not found"
docker info >/dev/null 2>&1 || die "Docker daemon not running (start Docker Desktop / OrbStack first)"

# 2. Start LM Studio server
log "starting LM Studio server on 127.0.0.1:${LMS_PORT} ..."
run_lms server start --port "$LMS_PORT" >/dev/null 2>&1 || true

# 3. Load model (skip if already loaded)
if ! run_lms ps 2>/dev/null | grep -Fq "$LMS_MODEL"; then
  log "loading model: ${LMS_MODEL} ..."
  run_lms load "$LMS_MODEL" --yes >/dev/null 2>&1 || run_lms load "$LMS_MODEL" || die "failed to load ${LMS_MODEL}"
else
  log "model already loaded: ${LMS_MODEL}"
fi

# 4. Wait for LM Studio health
log "waiting for LM Studio ..."
for i in {1..30}; do
  if curl -fsS "http://127.0.0.1:${LMS_PORT}/v1/models" >/dev/null 2>&1; then
    log "LM Studio ready"
    break
  fi
  if (( i == 30 )); then
    die "LM Studio did not become ready on port ${LMS_PORT}"
  fi
  sleep 1
done

# 5. Ensure .env exists
if [[ ! -f .env ]]; then
  [[ -f .env.example ]] || die ".env.example missing"
  cp .env.example .env
  log "created .env from .env.example"
fi

# 6. Start Docker stack
log "starting Docker stack (LiteLLM + Postgres) on 0.0.0.0:${LITELLM_PORT} ..."
docker compose up -d

# 7. Wait for LiteLLM health
log "waiting for LiteLLM ..."
for i in {1..60}; do
  if curl -fsS "http://127.0.0.1:${LITELLM_PORT}/health/liveness" >/dev/null 2>&1; then
    log "LiteLLM ready"
    break
  fi
  if (( i == 60 )); then
    die "LiteLLM did not become ready on port ${LITELLM_PORT}"
  fi
  sleep 1
done

# 8. Keep Mac awake
if [[ -f .caffeinate.pid ]]; then
  old_pid="$(cat .caffeinate.pid 2>/dev/null || true)"
  [[ -n "$old_pid" ]] && kill "$old_pid" 2>/dev/null || true
  rm -f .caffeinate.pid
fi
log "starting caffeinate (prevent sleep) ..."
nohup caffeinate -dis >/dev/null 2>&1 &
echo $! > .caffeinate.pid

# 9. Print LAN URLs
LAN_IP="$(ipconfig getifaddr en0 2>/dev/null || ipconfig getifaddr en1 2>/dev/null || echo '<LAN_IP>')"
MASTER_KEY="$(grep -E '^LITELLM_MASTER_KEY=' .env 2>/dev/null | head -n1 | cut -d= -f2- || echo '<see .env>')"
cat <<EOF

[maas] one-click stack is up

  LM Studio API   : http://127.0.0.1:${LMS_PORT}/v1
  LiteLLM Proxy   : http://${LAN_IP}:${LITELLM_PORT}/v1
  LiteLLM UI      : http://${LAN_IP}:${LITELLM_PORT}/ui
  Master Key      : ${MASTER_KEY}

  Smoke test:
    python3 bench_maas.py --mode health

  Stop everything:
    ./stop.sh

EOF