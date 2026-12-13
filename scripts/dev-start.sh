#!/usr/bin/env bash
# Youtubepodcast 開發模式啟動（不安裝，直接在專案目錄執行）
# 用法：
#   模式 A：bash scripts/dev-start.sh [引數…]
#   模式 B：bash scripts/dev-start.sh <元件> [引數…]   （不帶元件時列出可用元件）
# 開發環境：.venv/（首次自動建立）、PYTHONPATH=專案根目錄、工作目錄=專案根目錄
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
VENV_DIR="$APP_DIR/.venv"
SRC_DIR="$APP_DIR"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

# ── 建立開發用 venv（若不存在）──────────────────────────────────────────────
if [[ ! -x "$VENV_DIR/bin/python" ]]; then
    python3 -m venv "$VENV_DIR"
    "$VENV_DIR/bin/pip" install --quiet --upgrade pip setuptools
    forge_install_pkgs
    forge_install_project_deps "$APP_DIR"
    info "開發虛擬環境建立完成：$VENV_DIR"
fi

export PYTHONPATH="$APP_DIR"   # _forge_lib.sh 已清除呼叫端的 PYTHONPATH
cd "$APP_DIR"

if [[ "$(forge_layout "$APP_DIR")" == A ]]; then
    info "啟動 Youtubepodcast（開發模式）"
    eval "exec $(forge_launch_cmd "$APP_DIR" "$VENV_DIR") \"\$@\""
fi

# ── 模式 B：需指定元件 ───────────────────────────────────────────────────────
COMPONENTS=$(forge_components "$APP_DIR")
if [[ $# -lt 1 ]] || ! grep -qx "$1" <<<"$COMPONENTS"; then
    [[ $# -ge 1 ]] && warn "未知元件：$1"
    echo "用法：bash scripts/dev-start.sh <元件> [引數…]"
    echo "可用元件："
    sed 's/^/  /' <<<"$COMPONENTS"
    exit 1
fi
COMPONENT="$1"; shift
info "啟動 $COMPONENT（開發模式）"
eval "exec $(forge_launch_cmd "$APP_DIR" "$VENV_DIR" "$COMPONENT") \"\$@\""
