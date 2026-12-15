#!/usr/bin/env bash
# M4 Max 128GB local MaaS one-click stopper
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cd "$SCRIPT_DIR"

LMS_BIN="/Users/frank/.lmstudio/bin/lms"
[[ -x "$LMS_BIN" ]] || LMS_BIN="$(command -v lms 2>/dev/null || true)"

log() { printf '[maas] %s\n' "$*"; }

# 1. Stop Docker stack
if command -v docker >/dev/null 2>&1 && docker info >/dev/null 2>&1; then
  log "stopping Docker stack ..."
  docker compose down --remove-orphans
fi

# 2. Unload model
if [[ -n "$LMS_BIN" && -x "$LMS_BIN" ]]; then
  log "unloading models ..."
  env -u BUN_OPTIONS -u NODE_OPTIONS "$LMS_BIN" unload --all >/dev/null 2>&1 || true
  log "stopping LM Studio server ..."
  env -u BUN_OPTIONS -u NODE_OPTIONS "$LMS_BIN" server stop >/dev/null 2>&1 || true
fi

# 3. Kill caffeinate started by start.sh
if [[ -f .caffeinate.pid ]]; then
  pid="$(cat .caffeinate.pid 2>/dev/null || true)"
  [[ -n "$pid" ]] && kill "$pid" 2>/dev/null || true
  rm -f .caffeinate.pid
fi

log "done"