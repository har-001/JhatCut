#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

if [ ! -f ".env" ]; then
  cp .env.example .env
fi

(
  cd backend
  .venv/bin/alembic upgrade head
  .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
) &
BACK_PID=$!

trap 'kill "$BACK_PID" 2>/dev/null || true' EXIT

npm run dev
