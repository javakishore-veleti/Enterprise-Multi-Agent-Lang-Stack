#!/usr/bin/env bash
# Starts `ollama serve` as a background daemon and exits at once.
# The server keeps running after this script exits, so the caller does not hold it.
#
# Usage: start_ollama.sh <log_file> <pid_file>
# Env:   OLLAMA_HOST (for example 127.0.0.1:11434), read by ollama itself.
set -u

LOG_FILE="${1:?log file is required}"
PID_FILE="${2:?pid file is required}"

mkdir -p "$(dirname "$LOG_FILE")" "$(dirname "$PID_FILE")"

if ! command -v ollama >/dev/null 2>&1; then
  echo "$(date '+%Y-%m-%d %H:%M:%S') ollama is not installed or not on PATH" >>"$LOG_FILE"
  exit 1
fi

echo "$(date '+%Y-%m-%d %H:%M:%S') starting ollama serve (OLLAMA_HOST=${OLLAMA_HOST:-default})" >>"$LOG_FILE"
nohup ollama serve >>"$LOG_FILE" 2>&1 </dev/null &
echo $! >"$PID_FILE"
disown
exit 0
