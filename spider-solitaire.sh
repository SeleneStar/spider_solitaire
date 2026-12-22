#!/usr/bin/env bash
set -e
cd "$(dirname "$0")"
if [[ -x ".venv/bin/python" ]]; then
  exec ".venv/bin/python" -B main.py
fi
exec python3 -B main.py
