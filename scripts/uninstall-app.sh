#!/usr/bin/env bash
# Youtubepodcast 解除安裝腳本
# 用法：bash scripts/uninstall-app.sh [--purge] [--install-base <dir>] [--bin-dir <dir>] [--desktop]
#   --purge         同時刪除整個 lib 目錄（含 venv 與設定檔）
#   --install-base  安裝時若指定過自訂路徑，解除安裝時需傳入相同值
#   --bin-dir       啟動腳本目錄（需與安裝時一致）
#   --desktop       同時移除 XDG .desktop 捷徑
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

# ── 移除啟動腳本（掃描 src/app/ 子目錄名稱） ────────────────────────────────
if [[ -d "$SRC_DIR/app" ]]; then
    for subdir in "$SRC_DIR/app"/*/; do
        [[ -d "$subdir" ]] || continue
        bin_file="$BIN_DIR/$(basename "$subdir")"
        [[ -f "$bin_file" ]] && rm -f "$bin_file" && info "啟動腳本已移除：$bin_file"
    done
else
    bin_file="$BIN_DIR/$APP"
    [[ -f "$bin_file" ]] && rm -f "$bin_file" && info "啟動腳本已移除：$bin_file"
fi

# ── 移除 XDG .desktop 捷徑 ───────────────────────────────────────────────────
if $REMOVE_DESKTOP; then
    DESKTOP_DIR="$HOME/.local/share/applications"
    # 模式 A：app 本身（名稱 = $APP）
    df="$DESKTOP_DIR/$APP.desktop"
    [[ -f "$df" ]] && rm -f "$df" && info ".desktop 已移除：$df"
    # 模式 B：依 src/app/ 子目錄名稱掃描
    if [[ -d "$SRC_DIR/app" ]]; then
        for subdir in "$SRC_DIR/app"/*/; do
            [[ -d "$subdir" ]] || continue
            df="$DESKTOP_DIR/$(basename "$subdir").desktop"
            [[ -f "$df" ]] && rm -f "$df" && info ".desktop 已移除：$df"
        done
    fi
    update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi

# ── --purge：移除整個 lib 目錄 ───────────────────────────────────────────────
if $PURGE; then
    if [[ -d "$LIB_DIR" ]]; then
        rm -rf "$LIB_DIR"
        info "安裝目錄已移除：$LIB_DIR"
    else
        warn "安裝目錄不存在，略過：$LIB_DIR"
    fi
else
    warn "保留安裝目錄（含 venv 與設定檔）：$LIB_DIR"
    warn "若要完整移除，請使用 --purge 旗標"
fi

info "解除安裝完成 ✓"
