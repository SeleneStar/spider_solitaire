#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

if [[ ! -x ".venv/bin/python" ]]; then
  python3 -m venv .venv
fi
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -B -m pytest tests
.venv/bin/python -m PyInstaller --noconfirm --clean \
  --distpath "$ROOT/dist" --workpath "$ROOT/build/pyinstaller" \
  packaging/pyinstaller/spider_solitaire.spec

mkdir -p release
rm -f release/SpiderSolitaire-linux-x64.tar.gz
tar -C dist -czf release/SpiderSolitaire-linux-x64.tar.gz SpiderSolitaire
echo "Linux package: release/SpiderSolitaire-linux-x64.tar.gz"
