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
if [[ -n "${CODESIGN_IDENTITY:-}" ]]; then
  codesign --deep --force --options runtime \
    --sign "$CODESIGN_IDENTITY" "dist/Spider Solitaire.app"
fi
rm -f release/SpiderSolitaire-macos.dmg
hdiutil create -volname "蜘蛛纸牌" -srcfolder "dist/Spider Solitaire.app" \
  -ov -format UDZO release/SpiderSolitaire-macos.dmg
echo "macOS package: release/SpiderSolitaire-macos.dmg"
