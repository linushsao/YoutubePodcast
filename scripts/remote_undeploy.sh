#!/usr/bin/env bash
# Youtubepodcast 遠端移除部署腳本
# 用法：bash scripts/remote_undeploy.sh <user@host> [選項]
#
# 必要參數：
#   <user@host>              SSH 目標
#
# 可選參數：
#   --install-base <dir>     遠端安裝根目錄（預設：讀取 .forge-config，否則 ~/.local/lib）
#   --bin-dir <dir>          遠端啟動腳本目錄（預設：讀取 .forge-config，否則 ~/.local/bin）
#   --remove-config          同時移除遠端使用者設定檔（~/.config/youtubepodcast/）
#   --ssh-opts "<opts>"      額外 ssh 選項（如 "-p 2222 -i ~/.ssh/id_ed25519"）
#
# 範例：
#   bash scripts/remote_undeploy.sh user@192.168.1.100
#   bash scripts/remote_undeploy.sh user@192.168.1.100 --remove-config
#   bash scripts/remote_undeploy.sh user@192.168.1.100 --install-base /opt/src --ssh-opts "-p 2222"
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

# ── 解析引數 ─────────────────────────────────────────────────────────────────
if [[ $# -lt 1 ]]; then
    echo "用法：bash scripts/remote_undeploy.sh <user@host> [--install-base <dir>] [--bin-dir <dir>] [--remove-config] [--ssh-opts \"<opts>\"]"
    exit 1
fi

forge_start_log "$(forge_project_log_dir "$APP_DIR")" remote-undeploy "$@"
REMOTE="$1"; shift

INSTALL_BASE=""
BIN_DIR=""
SSH_OPTS=""
REMOVE_CONFIG=0

while [[ $# -gt 0 ]]; do
    case "$1" in
        --install-base)  INSTALL_BASE="$2"; shift 2 ;;
        --bin-dir)       BIN_DIR="$2";      shift 2 ;;
        --remove-config) REMOVE_CONFIG=1;   shift   ;;
        --ssh-opts)      SSH_OPTS="$2";     shift 2 ;;
        *) echo "[WARN]  未知引數：$1，略過"; shift ;;
    esac
done

# ── 顯示移除資訊 ─────────────────────────────────────────────────────────────
echo ""
step "Youtubepodcast 遠端移除部署開始"
info "目標主機：$REMOTE"
[[ $REMOVE_CONFIG -eq 1 ]] && info "模式：完整移除（含使用者設定檔）" \
                           || info "模式：標準移除（保留使用者設定檔）"
echo ""

# ── 步驟 1：讀取遠端安裝路徑設定 ─────────────────────────────────────────────
step "1/3  讀取遠端安裝路徑"

# shellcheck disable=SC2086
FORGE_CONFIG_CONTENT=$(ssh $SSH_OPTS "$REMOTE" \
    "cat \$HOME/.local/lib/${APP}/.forge-config 2>/dev/null || true")

# 從遠端設定檔解析路徑（本地端解析，優先採用命令列引數）
if [[ -z "$INSTALL_BASE" ]]; then
    INSTALL_BASE=$(echo "$FORGE_CONFIG_CONTENT" \
        | grep '^INSTALL_BASE=' | cut -d= -f2- || true)
    INSTALL_BASE="${INSTALL_BASE:-}"
fi
if [[ -z "$BIN_DIR" ]]; then
    BIN_DIR=$(echo "$FORGE_CONFIG_CONTENT" \
        | grep '^BIN_DIR=' | cut -d= -f2- || true)
    BIN_DIR="${BIN_DIR:-}"
fi

# 若設定檔不存在，嘗試常見預設路徑
if [[ -z "$INSTALL_BASE" ]]; then
    # shellcheck disable=SC2086
    INSTALL_BASE=$(ssh $SSH_OPTS "$REMOTE" "
        for d in \$HOME/.local/lib /opt/src /usr/local/lib; do
            if [[ -d \"\$d/${APP}\" ]]; then
                echo \"\$d\"; exit 0
            fi
        done
        echo \"\$HOME/.local/lib\"
    ")
fi
BIN_DIR="${BIN_DIR:-\$HOME/.local/bin}"

LIB_DIR="${INSTALL_BASE}/${APP}"
info "安裝根目錄：${INSTALL_BASE}"
info "App 目錄：${LIB_DIR}"
info "啟動腳本目錄：${BIN_DIR}"
echo ""

# ── 步驟 2：遠端移除 ─────────────────────────────────────────────────────────
step "2/3  遠端執行移除"

# shellcheck disable=SC2086
ssh $SSH_OPTS "$REMOTE" bash -s -- \
    "$APP" "$LIB_DIR" "$BIN_DIR" "$REMOVE_CONFIG" <<'REMOTE_SCRIPT'
set -euo pipefail

APP="$1"
LIB_DIR="$2"
BIN_DIR="$3"
REMOVE_CONFIG="$4"

GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
info()  { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
removed() { echo -e "${CYAN}[DEL]${NC}   $*"; }

# 1. 停止並移除 systemd service（若存在）
SERVICE_FILE="$HOME/.config/systemd/user/${APP}.service"
SYSTEM_SERVICE="/etc/systemd/system/${APP}.service"

if systemctl --user is-active "${APP}.service" &>/dev/null 2>&1; then
    systemctl --user stop "${APP}.service"
    info "已停止 user service：${APP}.service"
fi
if systemctl --user is-enabled "${APP}.service" &>/dev/null 2>&1; then
    systemctl --user disable "${APP}.service"
    info "已停用 user service：${APP}.service"
fi
if [[ -f "$SERVICE_FILE" ]]; then
    rm -f "$SERVICE_FILE"
    systemctl --user daemon-reload 2>/dev/null || true
    removed "已移除 user service 檔：$SERVICE_FILE"
fi

# 系統層 service（需要 sudo；若失敗則警告跳過）
if [[ -f "$SYSTEM_SERVICE" ]]; then
    if sudo -n systemctl stop "${APP}.service" 2>/dev/null; then
        sudo systemctl disable "${APP}.service" 2>/dev/null || true
        sudo rm -f "$SYSTEM_SERVICE"
        sudo systemctl daemon-reload 2>/dev/null || true
        removed "已移除 system service 檔：$SYSTEM_SERVICE"
    else
        warn "系統層 service 需要 sudo 權限，請手動移除：$SYSTEM_SERVICE"
    fi
fi

# 2. 移除啟動腳本與 .desktop 捷徑：依安裝標記 LAUNCHERS／DESKTOP 清單，只移除屬於本安裝者
#    （與 _forge_lib.sh forge_file_owner 相同規則；舊版標記無清單時退回 $BIN_DIR/$APP）
MARKER="$LIB_DIR/.forge-install"
marker_get() {
    if [[ -f "$MARKER" ]]; then
        { grep "^$1=" "$MARKER" || true; } | tail -n 1 | cut -d= -f2-
    fi
}
owned() {   # 屬於本安裝：forge-owner 標記 = LIB_DIR；舊版無標記者內容含 cd "LIB_DIR" 或 LIB_DIR/src/
    local f="$1" tag
    tag=$({ grep -m 1 -E '^(# forge-owner:|X-Forge-Owner=)' "$f" 2>/dev/null || true; } \
          | sed -E 's/^(# forge-owner:|X-Forge-Owner=)[[:space:]]*//')
    if [[ -n "$tag" ]]; then
        [[ "$tag" == "$LIB_DIR" ]]
    else
        grep -qF -e "cd \"$LIB_DIR\"" -e "$LIB_DIR/src/" "$f" 2>/dev/null
    fi
}
remove_owned() {
    local f="$1"
    if [[ ! -e "$f" && ! -L "$f" ]]; then
        return 0
    elif owned "$f"; then
        rm -f "$f"
        removed "已移除：$f"
    else
        warn "略過（不屬於本安裝）：$f"
    fi
}
if [[ -f "$MARKER" ]] && grep -q '^LAUNCHERS=' "$MARKER"; then
    NAMES=$(marker_get LAUNCHERS)
else
    NAMES="$APP"
fi
for name in $NAMES; do
    remove_owned "${BIN_DIR}/${name}"
done
for name in $(marker_get DESKTOP); do
    remove_owned "$HOME/.local/share/applications/${name}.desktop"
done

# 3. 移除 App 目錄（含 venv / src）
if [[ -d "$LIB_DIR" ]]; then
    rm -rf "$LIB_DIR"
    removed "已移除 App 目錄：$LIB_DIR"
else
    warn "App 目錄不存在，略過：$LIB_DIR"
fi

# 4. 移除遠端殘留暫存目錄
LEFTOVER=$(ls -d /tmp/${APP}-deploy-* 2>/dev/null | head -20 || true)
if [[ -n "$LEFTOVER" ]]; then
    echo "$LEFTOVER" | xargs rm -rf
    removed "已清除遠端暫存目錄"
fi

# 5. 移除使用者設定檔（可選）
CONFIG_DIR="$HOME/.config/${APP}"
if [[ "$REMOVE_CONFIG" == "1" ]]; then
    if [[ -d "$CONFIG_DIR" ]]; then
        rm -rf "$CONFIG_DIR"
        removed "已移除使用者設定檔：$CONFIG_DIR"
    else
        info "使用者設定檔目錄不存在，略過：$CONFIG_DIR"
    fi
else
    if [[ -d "$CONFIG_DIR" ]]; then
        info "保留使用者設定檔：$CONFIG_DIR"
    fi
fi

echo ""
echo -e "${GREEN}✓ 遠端移除完成${NC}"
REMOTE_SCRIPT

# ── 步驟 3：確認 ─────────────────────────────────────────────────────────────
step "3/3  確認移除結果"
# shellcheck disable=SC2086
REMAIN=$(ssh $SSH_OPTS "$REMOTE" \
    "[[ -d '${LIB_DIR}' ]] && echo '仍存在' || echo '已確認移除'")
info "App 目錄（${LIB_DIR}）：${REMAIN}"

echo ""
info "✓ 遠端移除部署完成  →  $REMOTE"
