#!/usr/bin/env bash
set -euo pipefail

if [[ "${OSTYPE:-}" != linux* ]]; then
  echo "Android builds must run inside Linux or WSL." >&2
  exit 2
fi

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
STAGE="${SPIDER_ANDROID_PROJECT:-$HOME/.cache/spider-solitaire-android-project}"
case "$STAGE" in
  "$HOME"/*) ;;
  *)
    echo "SPIDER_ANDROID_PROJECT must be inside the Linux home directory." >&2
    exit 2
    ;;
esac

python3 -m pip install --user --break-system-packages \
  "buildozer>=1.5,<2" "cython<3"
export PATH="$HOME/.local/bin:$PATH"
# Ubuntu 24 marks system Python as externally managed. python-for-android
# invokes pip --user for its own helper packages, so propagate this opt-in.
export PIP_BREAK_SYSTEM_PACKAGES=1

mkdir -p "$STAGE"
cp -a "$ROOT/main.py" "$ROOT/spider_solver.py" "$ROOT/buildozer.spec" "$STAGE/"
rm -rf "$STAGE/spider_core" "$STAGE/spider_ui" "$STAGE/assets"
cp -a "$ROOT/spider_core" "$ROOT/spider_ui" "$ROOT/assets" "$STAGE/"

cd "$STAGE"

# Buildozer's current python-for-android master treats Android-targeted
# binary wheels as "pure Python", then asks the desktop pip to install them.
# That fails for e.g. charset-normalizer's CPython 3.14 Android wheel.
# Apply an idempotent local fix so only ABI-independent wheels are treated
# as pure Python; requests can use the already bundled pure-Python chardet.
P4A_DIR="$STAGE/.buildozer/android/platform/python-for-android"
if [[ ! -d "$P4A_DIR/.git" ]]; then
  mkdir -p "$(dirname "$P4A_DIR")"
  git clone --single-branch -b master \
    https://github.com/kivy/python-for-android.git "$P4A_DIR"
fi
python3 - "$P4A_DIR/pythonforandroid/build.py" <<'PY'
from pathlib import Path
import sys

path = Path(sys.argv[1])
text = path.read_text(encoding="utf-8")
old = "result = all(tag.platform in supported_tags for tag in tags)"
new = "result = all(tag.platform in supported_tags and tag.abi == 'none' for tag in tags)"
if new not in text and old in text:
    path.write_text(text.replace(old, new), encoding="utf-8")
    print("Patched python-for-android pure-wheel detection.")
PY

# A previously interrupted run may leave a half-upgraded host pip virtualenv.
BUILD_TMP="$STAGE/.buildozer/android/platform/build-arm64-v8a/build"
if [[ -d "$BUILD_TMP/venv" ]]; then
  rm -rf "$BUILD_TMP/venv"
fi

buildozer android debug

mkdir -p release
mkdir -p "$ROOT/release"
APK="$(ls -t bin/*.apk | head -n 1)"
APK_NAME="$(basename "$APK")"
cp -f "$APK" "$ROOT/release/$APK_NAME"
(cd "$ROOT/release" && sha256sum "$APK_NAME" > SHA256SUMS-Android.txt)
echo "Android APK copied to $ROOT/release/"
