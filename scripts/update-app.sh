#!/usr/bin/env bash
# Youtubepodcast 更新腳本（rsync 同步原始碼，重裝套件）
# 用法：bash scripts/update-app.sh [--install-base <dir>] [--bin-dir <dir>]
#   路徑通常由 .forge-config 自動讀取，安裝時若用預設路徑則不需傳入
set -euo pipefail

APP="youtubepodcast"
APP_DIR="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

forge_parse_path_args "$@"
forge_load_config
forge_set_paths

[[ ! -d "$VENV_DIR/bin" ]] && error "尚未安裝，請先執行 install-app.sh"

forge_rsync_src --delete
forge_install_pkgs

# 重裝 app/ 內的 GUI client package
if [[ -d "$SRC_DIR/app" ]]; then
    for subdir in "$SRC_DIR/app"/*/; do
        [[ -f "$subdir/pyproject.toml" ]] || continue
        "$VENV_DIR/bin/pip" install --quiet -e "$subdir"
    done
    info "app/ client 重裝完成"
fi

info "更新完成 ✓"
