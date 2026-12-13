#!/usr/bin/env bash
# Youtubepodcast 解除安裝腳本
# 用法：bash scripts/uninstall-app.sh [--purge] [--install-base <dir>] [--bin-dir <dir>] [--desktop]
#   --purge         同時刪除整個 lib 目錄（含 venv、conf/、data/）與 ~/.config/<APP>/
#   --install-base  安裝時若指定過自訂路徑，解除安裝時需傳入相同值
#   --bin-dir       啟動腳本目錄（需與安裝時一致）
#   --desktop       舊版安裝（標記無 DESKTOP 清單）時，依啟動腳本名稱移除 .desktop 捷徑；
#                   新版安裝依標記清單自動移除，不需此旗標
# 只移除屬於本安裝的啟動腳本與捷徑（forge-owner 歸屬檢查），同名但屬於其他安裝者略過並警告
set -euo pipefail

APP="youtubepodcast"
PURGE=false
REMOVE_DESKTOP=false
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

# ── 解析引數（路徑引數優先，剩餘引數檢查 --purge / --desktop）───────────────
forge_parse_path_args "$@"
[[ " ${_FORGE_REMAINING_ARGS[*]:-} " == *" --purge "* ]] && PURGE=true
[[ " ${_FORGE_REMAINING_ARGS[*]:-} " == *" --desktop "* ]] && REMOVE_DESKTOP=true
forge_load_config
forge_set_paths

# ── 啟動腳本清單：安裝標記 LAUNCHERS；舊版標記無此欄位時依 src/app/ 推算 ────
if forge_marker_has LAUNCHERS; then
    NAMES=$(forge_marker_get LAUNCHERS)
else
    NAMES=$(forge_launcher_names "$SRC_DIR" | xargs)
    if [[ -n "$NAMES" ]]; then
        warn "安裝標記無啟動腳本清單（舊版安裝），改依 src/app/ 推算：$NAMES"
    fi
fi

# ── 移除啟動腳本（只移除屬於本安裝者）──────────────────────────────────────
for name in $NAMES; do
    forge_remove_owned "$BIN_DIR/$name" "啟動腳本"
done

# ── 移除 XDG .desktop 捷徑：標記 DESKTOP 清單；--desktop 時另依啟動腳本名稱（相容舊版）
DESKTOP_DIR="$HOME/.local/share/applications"
for name in $(forge_marker_get DESKTOP); do
    forge_remove_owned "$DESKTOP_DIR/$name.desktop" ".desktop 捷徑"
done
if $REMOVE_DESKTOP; then
    for name in $NAMES; do
        forge_remove_owned "$DESKTOP_DIR/$name.desktop" ".desktop 捷徑" --force-unknown
    done
fi
update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true

# ── --purge：移除整個 lib 目錄 ───────────────────────────────────────────────
if $PURGE; then
    if [[ -d "$LIB_DIR" ]]; then
        rm -rf "$LIB_DIR"
        info "安裝目錄已移除：$LIB_DIR"
    else
        warn "安裝目錄不存在，略過：$LIB_DIR"
    fi
    # 自訂 install-base 時，.forge-config 位於預設位置而非 LIB_DIR 內
    if [[ -f "$_DEFAULT_FORGE_CONFIG" ]]; then
        rm -f "$_DEFAULT_FORGE_CONFIG"
        rmdir "$(dirname "$_DEFAULT_FORGE_CONFIG")" 2>/dev/null || true
        info "路徑設定已移除：$_DEFAULT_FORGE_CONFIG"
    fi
    USER_CONF="$HOME/.config/$APP"
    if [[ -d "$USER_CONF" ]]; then
        rm -rf "$USER_CONF"
        info "使用者設定已移除：$USER_CONF"
    fi
else
    warn "保留安裝目錄（含 venv、conf/、data/）：$LIB_DIR"
    warn "若要完整移除，請使用 --purge 旗標"
fi

info "解除安裝完成 ✓"
