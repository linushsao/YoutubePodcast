#!/usr/bin/env bash
# Youtubepodcast 安裝腳本
# 用法：bash scripts/install-app.sh [--install-base <dir>] [--bin-dir <dir>] [--desktop]
#   --install-base  指定安裝根目錄（預設：~/.local/lib）
#   --bin-dir       指定啟動腳本目錄（預設：~/.local/bin）
#   --desktop       同時建立 XDG .desktop 捷徑（加入桌面應用程式選單）
# 範例：
#   sudo bash scripts/install-app.sh --install-base /opt --bin-dir /usr/local/bin
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
PYTHON_MIN="3.11"
INSTALL_DESKTOP=false
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

# ── 解析路徑引數，設定路徑常數 ───────────────────────────────────────────────
forge_parse_path_args "$@"
[[ " ${_FORGE_REMAINING_ARGS[*]:-} " == *" --desktop "* ]] && INSTALL_DESKTOP=true
forge_set_paths
forge_start_log "$LIB_DIR/logs" install "$@"

# ── 顯示安裝資訊 ─────────────────────────────────────────────────────────────
echo ""
step "Youtubepodcast 安裝開始"
info "來源目錄：$APP_DIR"
info "安裝目的：$LIB_DIR"
info "啟動腳本：$BIN_DIR"
echo ""

# ── Python 版本檢查 ──────────────────────────────────────────────────────────
step "1/6  Python 版本檢查"
forge_check_python "$PYTHON_MIN"

# ── 建立虛擬環境 ─────────────────────────────────────────────────────────────
step "2/6  建立虛擬環境"
mkdir -p "$LIB_DIR" "$SRC_DIR"
if [[ ! -d "$VENV_DIR/bin" ]]; then
    $PYTHON -m venv "$VENV_DIR"
    info "虛擬環境建立：$VENV_DIR"
else
    info "虛擬環境已存在：$VENV_DIR"
fi
forge_pip "$VENV_DIR/bin/pip" install --upgrade pip

# ── rsync 複製原始碼 ─────────────────────────────────────────────────────────
step "3/6  同步原始碼"
forge_rsync_src

# ── pkg/ 拓撲排序安裝 ────────────────────────────────────────────────────────
step "4/6  安裝 pkg/ 套件"
forge_install_pkgs

# ── conf/ data/：不覆蓋複製 ─────────────────────────────────────────────────
step "5/6  安裝 conf/ data/"
forge_install_conf_data

# ── app/：安裝依賴並產生啟動腳本（模式 A／B 由 forge_make_launchers 判斷）──
step "6/6  產生啟動腳本"
forge_make_launchers

# ── 提示 PATH ────────────────────────────────────────────────────────────────
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
    warn "請將 $BIN_DIR 加入 PATH："
    warn "  echo 'export PATH=\"$BIN_DIR:\$PATH\"' >> ~/.bashrc"
fi

# ── 建立 XDG .desktop 捷徑（僅 --desktop 旗標時啟用）────────────────────────
# 已建立的捷徑記錄於安裝標記 DESKTOP（未加 --desktop 時沿用舊記錄）
if $INSTALL_DESKTOP && [[ ${#LAUNCHERS[@]} -gt 0 ]]; then
    step "附加  建立桌面功能表捷徑"
    _desktop_made=()
    for launcher in "${LAUNCHERS[@]}"; do
        if forge_write_desktop "$launcher"; then _desktop_made+=("$launcher"); fi
    done
    FORGE_DESKTOP="${_desktop_made[*]:-}"
    update-desktop-database "$HOME/.local/share/applications" 2>/dev/null || true
fi

# ── 儲存路徑設定檔與安裝標記（含啟動腳本與捷徑清單）─────────────────────────
forge_save_config
forge_write_install_marker

# ── 安裝完成，提示啟動方式 ───────────────────────────────────────────────────
echo ""
info "✓ 安裝完成  →  $LIB_DIR"
echo ""
if [[ ${#LAUNCHERS[@]} -gt 0 ]]; then
    echo "  啟動方式："
    for launcher in "${LAUNCHERS[@]}"; do
        echo "    $BIN_DIR/$launcher"
    done
    if [[ ":$PATH:" == *":$BIN_DIR:"* ]]; then
        echo ""
        echo "  PATH 已包含 $BIN_DIR，可直接執行："
        for launcher in "${LAUNCHERS[@]}"; do
            echo "    $launcher"
        done
    fi
fi
