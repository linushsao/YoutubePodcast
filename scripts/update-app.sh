#!/usr/bin/env bash
# Youtubepodcast 更新腳本（rsync 同步原始碼，重裝套件）
# 用法：bash scripts/update-app.sh [--install-base <dir>] [--bin-dir <dir>] [--yes] [--gui]
#   路徑通常由 .forge-config 自動讀取，安裝時若用預設路徑則不需傳入
#   更新會刪除只存在安裝版的檔案時，先列出並要求確認；--yes 略過確認；--gui 以 zenity 視窗確認（供圖形介面呼叫）
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

forge_parse_path_args "$@"
ASSUME_YES=0
USE_GUI=0
for arg in "${_FORGE_REMAINING_ARGS[@]}"; do
    [[ "$arg" == "--yes" ]] && ASSUME_YES=1
    [[ "$arg" == "--gui" ]] && USE_GUI=1
done
forge_load_config
forge_set_paths

[[ ! -d "$VENV_DIR/bin" ]] && error "尚未安裝，請先執行 install-app.sh"
forge_start_log "$LIB_DIR/logs" update "$@"

forge_confirm_delete "$ASSUME_YES" "$USE_GUI"
forge_rsync_src --delete
forge_install_pkgs
forge_install_conf_data          # 只補新增的 conf/ data/ 檔案，不覆蓋既有設定
forge_make_launchers             # 重建啟動腳本（含新增元件）
forge_write_install_marker

info "更新完成 ✓"
