#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PID_DIR="$ROOT_DIR/data/pids"
LOG_DIR="$ROOT_DIR/data/logs"

mkdir -p "$PID_DIR" "$LOG_DIR"

ports=(8000 8010 5173 5174)

log() {
  printf '[roadwatch] %s\n' "$*"
}

require_file() {
  if [ ! -e "$1" ]; then
    log "Missing $1"
    exit 1
  fi
}

stop_pid_file() {
  local name="$1"
  local pid_file="$PID_DIR/$name.pid"

  if [ ! -f "$pid_file" ]; then
    return
  fi

  local pid
  pid="$(cat "$pid_file")"
  if [ -n "$pid" ] && kill -0 "$pid" 2>/dev/null; then
    log "Stopping $name pid $pid"
    kill "$pid" 2>/dev/null || true
  fi
  rm -f "$pid_file"
}

stop_port() {
  local port="$1"
  local pids

  if ! command -v lsof >/dev/null 2>&1; then
    return
  fi

  pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [ -z "$pids" ]; then
    return
  fi

  log "Stopping listener(s) on port $port: $pids"
  for pid in $pids; do
    kill "$pid" 2>/dev/null || true
  done
}

wait_for_port_to_clear() {
  local port="$1"
  local attempt

  if ! command -v lsof >/dev/null 2>&1; then
    return
  fi

  for attempt in $(seq 1 20); do
    if ! lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1; then
      return
    fi
    sleep 0.25
  done

  local pids
  pids="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null || true)"
  if [ -n "$pids" ]; then
    log "Force-stopping listener(s) on port $port: $pids"
    for pid in $pids; do
      kill -9 "$pid" 2>/dev/null || true
    done
  fi
}

wait_for_http() {
  local name="$1"
  local url="$2"
  local attempt

  for attempt in $(seq 1 60); do
    if curl -fsS "$url" >/dev/null 2>&1; then
      log "$name is ready at $url"
      return
    fi
    sleep 0.5
  done

  log "$name did not become ready at $url"
  log "Last log lines:"
  tail -40 "$LOG_DIR/$name.log" || true
  exit 1
}

record_listener_pid() {
  local name="$1"
  local port="$2"
  local pid

  if ! command -v lsof >/dev/null 2>&1; then
    return
  fi

  pid="$(lsof -tiTCP:"$port" -sTCP:LISTEN 2>/dev/null | head -n 1 || true)"
  if [ -n "$pid" ]; then
    echo "$pid" > "$PID_DIR/$name.pid"
  fi
}

port_is_listening() {
  local port="$1"

  if command -v lsof >/dev/null 2>&1; then
    lsof -tiTCP:"$port" -sTCP:LISTEN >/dev/null 2>&1
    return
  fi

  curl -fsS "http://127.0.0.1:$port/" >/dev/null 2>&1
}

start_service() {
  local name="$1"
  shift

  log "Starting $name"
  (
    cd "$ROOT_DIR"
    if [ "${ROADWATCH_DETACH:-0}" = "1" ]; then
      nohup "$@" >"$LOG_DIR/$name.log" 2>&1 </dev/null &
    else
      "$@" >"$LOG_DIR/$name.log" 2>&1 &
    fi
    echo "$!" > "$PID_DIR/$name.pid"
  )
}

require_file "$ROOT_DIR/.venv/bin/uvicorn"
require_file "$ROOT_DIR/frontend/node_modules/.bin/vite"

log "Stopping existing Roadwatch services"
stop_pid_file frontend
stop_pid_file backend
stop_pid_file cv_service

for port in "${ports[@]}"; do
  stop_port "$port"
done

for port in "${ports[@]}"; do
  wait_for_port_to_clear "$port"
done

start_service cv_service "$ROOT_DIR/.venv/bin/uvicorn" cv_service.app.main:app --port 8010
wait_for_http cv_service http://127.0.0.1:8010/health
record_listener_pid cv_service 8010

log "Starting backend"
(
  cd "$ROOT_DIR"
  if [ "${ROADWATCH_DETACH:-0}" = "1" ]; then
    nohup env ROADWATCH_LOCALIZATION_URL=http://127.0.0.1:8010 "$ROOT_DIR/.venv/bin/uvicorn" backend.app.main:app --port 8000 >"$LOG_DIR/backend.log" 2>&1 </dev/null &
  else
    env ROADWATCH_LOCALIZATION_URL=http://127.0.0.1:8010 "$ROOT_DIR/.venv/bin/uvicorn" backend.app.main:app --port 8000 >"$LOG_DIR/backend.log" 2>&1 &
  fi
  echo "$!" > "$PID_DIR/backend.pid"
)
wait_for_http backend http://127.0.0.1:8000/health
record_listener_pid backend 8000

log "Starting frontend"
(
  cd "$ROOT_DIR/frontend"
  if [ "${ROADWATCH_DETACH:-0}" = "1" ]; then
    nohup "$ROOT_DIR/frontend/node_modules/.bin/vite" --host 127.0.0.1 --port 5173 --strictPort >"$LOG_DIR/frontend.log" 2>&1 </dev/null &
  else
    "$ROOT_DIR/frontend/node_modules/.bin/vite" --host 127.0.0.1 --port 5173 --strictPort >"$LOG_DIR/frontend.log" 2>&1 &
  fi
  echo "$!" > "$PID_DIR/frontend.pid"
)
wait_for_http frontend http://127.0.0.1:5173/
record_listener_pid frontend 5173

cat <<EOF

Roadwatch is running:
  Frontend:        http://127.0.0.1:5173/
  Backend API:     http://127.0.0.1:8000/
  CV localization: http://127.0.0.1:8010/

Logs:
  $LOG_DIR/frontend.log
  $LOG_DIR/backend.log
  $LOG_DIR/cv_service.log

PIDs:
  $PID_DIR/frontend.pid
  $PID_DIR/backend.pid
  $PID_DIR/cv_service.pid
EOF

if [ "${ROADWATCH_DETACH:-0}" = "1" ]; then
  exit 0
fi

cleanup() {
  log "Stopping Roadwatch services"
  stop_pid_file frontend
  stop_pid_file backend
  stop_pid_file cv_service
  for port in "${ports[@]}"; do
    stop_port "$port"
  done
}

trap cleanup INT TERM

log "Services are attached to this command. Press Ctrl-C to stop them."
while true; do
  for service_port in cv_service:8010 backend:8000 frontend:5173; do
    name="${service_port%%:*}"
    port="${service_port##*:}"
    if ! port_is_listening "$port"; then
      log "$name exited unexpectedly. Last log lines:"
      tail -40 "$LOG_DIR/$name.log" || true
      cleanup
      exit 1
    fi
  done
  sleep 2
done
