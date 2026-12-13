#!/usr/bin/env bash
# Youtubepodcast 遠端首次部署腳本
# 用法：bash scripts/remote_deploy.sh <user@host> [選項]
#
# 必要參數：
#   <user@host>              SSH 目標（需已設定免密碼金鑰）
#
# 可選參數：
#   --install-base <dir>     遠端安裝根目錄（預設：~/.local/lib）
#   --bin-dir <dir>          遠端啟動腳本目錄（預設：~/.local/bin）
#   --remote-tmp <dir>       遠端暫存目錄（預設：/tmp/youtubepodcast-deploy-<PID>）
#   --ssh-opts "<opts>"      額外 ssh/rsync 選項（如 "-p 2222" 或 "-i ~/.ssh/id_ed25519"）
#
# 範例：
#   bash scripts/remote_deploy.sh user@192.168.1.100
#   bash scripts/remote_deploy.sh user@192.168.1.100 --install-base /opt --bin-dir /usr/local/bin
#   bash scripts/remote_deploy.sh user@192.168.1.100 --ssh-opts "-p 2222"
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

# ── 解析引數 ─────────────────────────────────────────────────────────────────
if [[ $# -lt 1 ]]; then
    echo "用法：bash scripts/remote_deploy.sh <user@host> [--install-base <dir>] [--bin-dir <dir>] [--remote-tmp <dir>] [--ssh-opts \"<opts>\"]"
    exit 1
fi

forge_start_log "$(forge_project_log_dir "$APP_DIR")" remote-deploy "$@"
REMOTE="$1"; shift

INSTALL_BASE=""
BIN_DIR=""
REMOTE_TMP="/tmp/${APP}-deploy-$$"
SSH_OPTS=""

while [[ $# -gt 0 ]]; do
    case "$1" in
        --install-base) INSTALL_BASE="$2"; shift 2 ;;
        --bin-dir)      BIN_DIR="$2";      shift 2 ;;
        --remote-tmp)   REMOTE_TMP="$2";   shift 2 ;;
        --ssh-opts)     SSH_OPTS="$2";     shift 2 ;;
        *) echo "[WARN]  未知引數：$1，略過"; shift ;;
    esac
done

# 組合傳給 install-app.sh 的路徑引數
INSTALL_ARGS=""
[[ -n "$INSTALL_BASE" ]] && INSTALL_ARGS+=" --install-base $INSTALL_BASE"
[[ -n "$BIN_DIR"      ]] && INSTALL_ARGS+=" --bin-dir $BIN_DIR"

# ── 顯示部署資訊 ─────────────────────────────────────────────────────────────
echo ""
step "Youtubepodcast 遠端部署開始"
info "來源目錄：$APP_DIR"
info "目標主機：$REMOTE"
info "遠端暫存：$REMOTE_TMP"
[[ -n "$INSTALL_ARGS" ]] && info "安裝路徑：$INSTALL_ARGS"
echo ""

# ── 步驟 1：推送原始碼至遠端暫存目錄 ────────────────────────────────────────
step "1/3  rsync 推送原始碼"
# shellcheck disable=SC2086
rsync -az --delete \
    --exclude='.git/' \
    --exclude='__pycache__/' \
    --exclude='*.pyc' \
    --exclude='*.egg-info/' \
    --exclude='tests/' \
    --exclude='venv/' \
    --exclude='.venv/' \
    --exclude='dist/' \
    --exclude='build/' \
    --exclude='/logs/' \
    ${SSH_OPTS:+-e "ssh $SSH_OPTS"} \
    "$APP_DIR/" "$REMOTE:$REMOTE_TMP/"
info "rsync 完成 → $REMOTE:$REMOTE_TMP"

# ── 步驟 2：遠端執行 install-app.sh ─────────────────────────────────────────
step "2/3  遠端執行安裝腳本"
# shellcheck disable=SC2086
ssh $SSH_OPTS "$REMOTE" "bash $REMOTE_TMP/scripts/install-app.sh$INSTALL_ARGS"

# ── 步驟 3：清理遠端暫存 ─────────────────────────────────────────────────────
step "3/3  清理遠端暫存目錄"
# shellcheck disable=SC2086
ssh $SSH_OPTS "$REMOTE" "rm -rf $REMOTE_TMP"
info "暫存目錄已清除：$REMOTE_TMP"

echo ""
info "✓ 遠端部署完成  →  $REMOTE"
