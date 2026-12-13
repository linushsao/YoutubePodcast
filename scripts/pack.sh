#!/usr/bin/env bash
# Youtubepodcast 打包腳本
# 用法：bash scripts/pack.sh [--out-dir <dir>]
#   --out-dir  指定輸出目錄（預設：<專案>/dist）
# 產出：youtubepodcast-<version>.tar.gz（解壓後為 youtubepodcast-<version>/ 目錄）
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

# ── 解析 --out-dir 引數 ──────────────────────────────────────────────────────
OUT_DIR="$APP_DIR/dist"
while [[ $# -gt 0 ]]; do
    case "$1" in
        --out-dir) OUT_DIR="$2"; shift 2 ;;
        *) shift ;;
    esac
done
mkdir -p "$OUT_DIR"

# ── 讀取版本號（從 pkg/ 或 app/ 第一個 pyproject.toml）────────────────────────
VERSION=$(python3 - "$APP_DIR" <<'PY'
import pathlib, re, sys
root = pathlib.Path(sys.argv[1])
for p in [root / "pyproject.toml", *sorted(root.glob("*/**/pyproject.toml"))]:
    if not p.is_file():
        continue
    if {".git", "__pycache__", ".venv", "venv", "dist", "build"} & set(p.parts):
        continue
    m = re.search(r'^version\s*=\s*["\']([^"\']+)', p.read_text(), re.MULTILINE)
    if m:
        print(m.group(1))
        sys.exit(0)
print("0.0.0")
PY
)

OUT_DIR="$(cd "$OUT_DIR" && pwd)"
ARCHIVE="$OUT_DIR/${APP}-${VERSION}.tar.gz"

# ── 打包 ─────────────────────────────────────────────────────────────────────
step "打包 Youtubepodcast v${VERSION}"
info "來源目錄：$APP_DIR"
info "輸出檔案：$ARCHIVE"

# 只打包存在的項目（目錄與根目錄檔案）
PACK_DIRS=()
for d in app pkg tools scripts conf data forge_paths.py pyproject.toml requirements.txt; do
    [[ -e "$APP_DIR/$d" ]] && PACK_DIRS+=("$d")
done

tar czf "$ARCHIVE" \
    --exclude='.git' \
    --exclude='__pycache__' \
    --exclude='*.egg-info' \
    --exclude='*.pyc' \
    --exclude='.venv' \
    --exclude='venv' \
    --exclude='instance' \
    --transform "s,^,${APP}-${VERSION}/," \
    -C "$APP_DIR" \
    "${PACK_DIRS[@]}"

SIZE=$(du -sh "$ARCHIVE" | cut -f1)
info "✓ 打包完成  →  $ARCHIVE  ($SIZE)"
echo ""
info "目標機器安裝方式："
info "  tar xzf $(basename "$ARCHIVE")"
info "  cd ${APP}-${VERSION}"
info "  bash scripts/install-app.sh"
