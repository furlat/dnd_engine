#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
uv run --no-sync python -m uvicorn mapeditor.backend:app --host 127.0.0.1 --port 8019 &
xyz_api_pid=$!
npm --prefix mapeditor run dev &
xyz_web_pid=$!
trap 'kill "$xyz_api_pid" "$xyz_web_pid" 2>/dev/null || true' EXIT INT TERM
wait -n "$xyz_api_pid" "$xyz_web_pid"
