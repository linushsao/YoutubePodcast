#!/usr/bin/env bash
# Youtubepodcast 打包腳本
# 用法：bash scripts/pack.sh [--out-dir <dir>]
#   --out-dir  指定輸出目錄（預設：目前目錄）
# 產出：youtubepodcast-<version>.tar.gz
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

# ── 解析 --out-dir 引數 ──────────────────────────────────────────────────────
OUT_DIR="."
while [[ $# -gt 0 ]]; do
    case "$1" in
        --out-dir) OUT_DIR="$2"; shift 2 ;;
        *) shift ;;
    esac
done
mkdir -p "$OUT_DIR"

# ── 讀取版本號（從 pkg/ 或 app/ 第一個 pyproject.toml）────────────────────────
VERSION=$(python3 - <<'PY'
import pathlib, re, sys
for p in sorted(pathlib.Path(".").glob("**/pyproject.toml")):
    if ".git" in p.parts or "__pycache__" in p.parts:
        continue
    m = re.search(r'^version\s*=\s*["\']([^"\']+)', p.read_text(), re.MULTILINE)
    if m:
        print(m.group(1))
        sys.exit(0)
print("0.0.0")
PY
)

ARCHIVE="$OUT_DIR/${APP}-${VERSION}.tar.gz"

# ── 打包 ─────────────────────────────────────────────────────────────────────
step "打包 Youtubepodcast v${VERSION}"
info "來源目錄：$APP_DIR"
info "輸出檔案：$ARCHIVE"

# 只打包存在的頂層目錄
PACK_DIRS=()
for d in app pkg tools scripts; do
    [[ -d "$APP_DIR/$d" ]] && PACK_DIRS+=("$d")
done

tar czf "$ARCHIVE" \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.egg-info' \
    --exclude='*.pyc' \
    --exclude='.venv' \
    --exclude='venv' \
    --exclude='instance' \
    -C "$APP_DIR" \
    "${PACK_DIRS[@]}"

SIZE=$(du -sh "$ARCHIVE" | cut -f1)
info "✓ 打包完成  →  $ARCHIVE  ($SIZE)"
echo ""
info "目標機器安裝方式："
info "  tar xzf $(basename "$ARCHIVE")"
info "  cd ${APP}-${VERSION}"
info "  bash scripts/install-app.sh"
