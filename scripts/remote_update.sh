#!/usr/bin/env bash
# Youtubepodcast 遠端增量更新腳本
# 用法：bash scripts/remote_update.sh <user@host> [選項]
#
# 必要參數：
#   <user@host>              SSH 目標（需已設定免密碼金鑰）
#
# 可選參數：
#   --install-base <dir>     遠端安裝根目錄（僅在遠端 .forge-config 遺失時需要傳入）
#   --bin-dir <dir>          遠端啟動腳本目錄（同上）
#   --remote-tmp <dir>       遠端暫存目錄（預設：/tmp/youtubepodcast-update-<PID>）
#   --ssh-opts "<opts>"      額外 ssh/rsync 選項（如 "-p 2222" 或 "-i ~/.ssh/id_ed25519"）
#
# 說明：
#   首次安裝後，遠端 .forge-config 會記錄安裝路徑，
#   後續 update 通常不需傳入 --install-base / --bin-dir。
#
# 範例：
#   bash scripts/remote_update.sh user@192.168.1.100
#   bash scripts/remote_update.sh user@192.168.1.100 --ssh-opts "-p 2222"
#   bash scripts/remote_update.sh user@192.168.1.100 --install-base /opt --bin-dir /usr/local/bin
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

# ── 解析引數 ─────────────────────────────────────────────────────────────────
if [[ $# -lt 1 ]]; then
    echo "用法：bash scripts/remote_update.sh <user@host> [--install-base <dir>] [--bin-dir <dir>] [--remote-tmp <dir>] [--ssh-opts \"<opts>\"] [--yes]"
    exit 1
fi

forge_start_log "$(forge_project_log_dir "$APP_DIR")" remote-update "$@"
REMOTE="$1"; shift

INSTALL_BASE=""
BIN_DIR=""
REMOTE_TMP="/tmp/${APP}-update-$$"
SSH_OPTS=""
ASSUME_YES=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --install-base) INSTALL_BASE="$2"; shift 2 ;;
        --bin-dir)      BIN_DIR="$2";      shift 2 ;;
        --remote-tmp)   REMOTE_TMP="$2";   shift 2 ;;
        --ssh-opts)     SSH_OPTS="$2";     shift 2 ;;
        --yes)          ASSUME_YES=1;      shift ;;
        *) echo "[WARN]  未知引數：$1，略過"; shift ;;
    esac
done

# 組合傳給 update-app.sh 的路徑引數（通常為空，由 .forge-config 自動讀取）
UPDATE_ARGS=""
[[ -n "$INSTALL_BASE" ]] && UPDATE_ARGS+=" --install-base $INSTALL_BASE"
[[ -n "$BIN_DIR"      ]] && UPDATE_ARGS+=" --bin-dir $BIN_DIR"
[[ "$ASSUME_YES" == 1 ]] && UPDATE_ARGS+=" --yes"

# ── 顯示更新資訊 ─────────────────────────────────────────────────────────────
echo ""
step "Youtubepodcast 遠端更新開始"
info "來源目錄：$APP_DIR"
info "目標主機：$REMOTE"
info "遠端暫存：$REMOTE_TMP"
[[ -n "$UPDATE_ARGS" ]] && info "路徑覆蓋：$UPDATE_ARGS"
echo ""

# ── 步驟 1：推送最新原始碼至遠端暫存目錄 ────────────────────────────────────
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

# ── 步驟 2：遠端執行 update-app.sh ──────────────────────────────────────────
step "2/3  遠端執行更新腳本"
# shellcheck disable=SC2086
update_rc=0
ssh $SSH_OPTS "$REMOTE" "bash $REMOTE_TMP/scripts/update-app.sh$UPDATE_ARGS" || update_rc=$?

# ── 步驟 3：清理遠端暫存 ─────────────────────────────────────────────────────
step "3/3  清理遠端暫存目錄"
# shellcheck disable=SC2086
ssh $SSH_OPTS "$REMOTE" "rm -rf $REMOTE_TMP"
info "暫存目錄已清除：$REMOTE_TMP"
(( update_rc == 0 )) || error "遠端更新失敗（exit $update_rc）。若因刪除確認而中止，確認上方清單後加 --yes 重跑"

echo ""
info "✓ 遠端更新完成  →  $REMOTE"
