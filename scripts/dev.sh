#!/usr/bin/env bash
set -euo pipefail

cd "$(dirname "$0")/.."

uv run python manage.py watch_log &
WATCHER=$!
trap 'kill "$WATCHER" 2>/dev/null || true' EXIT INT TERM

uv run python manage.py runserver 127.0.0.1:8010
