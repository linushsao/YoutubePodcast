#!/usr/bin/env bash
# Youtubepodcast 開發模式啟動
# 用法：bash scripts/dev-start.sh
set -euo pipefail

APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VENV="$APP_DIR/.venv"

GREEN='\033[0;32m'; NC='\033[0m'
info() { echo -e "${GREEN}[INFO]${NC}  $*"; }

# 建立開發用 venv（若不存在）
if [[ ! -d "$VENV" ]]; then
    python3 -m venv "$VENV"
    "$VENV/bin/pip" install --quiet --upgrade pip
    "$VENV/bin/pip" install --quiet -e "$APP_DIR"
    info "開發虛擬環境建立完成"
fi

info "啟動 Youtubepodcast（開發模式）"
cd "$APP_DIR"
"$VENV/bin/python" -m app.main
