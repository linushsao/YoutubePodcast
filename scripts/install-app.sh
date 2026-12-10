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

# ── 顯示安裝資訊 ─────────────────────────────────────────────────────────────
echo ""
step "Youtubepodcast 安裝開始"
info "來源目錄：$APP_DIR"
info "安裝目的：$LIB_DIR"
info "啟動腳本：$BIN_DIR"
echo ""

# ── Python 版本檢查 ──────────────────────────────────────────────────────────
step "1/5  Python 版本檢查"
forge_check_python "$PYTHON_MIN"

# ── 建立虛擬環境 ─────────────────────────────────────────────────────────────
step "2/5  建立虛擬環境"
mkdir -p "$LIB_DIR" "$SRC_DIR"
if [[ ! -d "$VENV_DIR/bin" ]]; then
    $PYTHON -m venv "$VENV_DIR"
    info "虛擬環境建立：$VENV_DIR"
else
    info "虛擬環境已存在：$VENV_DIR"
fi
"$VENV_DIR/bin/pip" install --quiet --upgrade pip

# ── rsync 複製原始碼 ─────────────────────────────────────────────────────────
step "3/5  同步原始碼"
forge_rsync_src

# ── pkg/ 拓撲排序安裝 ────────────────────────────────────────────────────────
step "4/5  安裝 pkg/ 套件"
forge_install_pkgs

# ── app/ 子目錄：產生啟動腳本 ───────────────────────────────────────────────
step "5/5  產生啟動腳本"
LAUNCHERS=()   # 收集所有產生的啟動腳本名稱
if [[ -d "$SRC_DIR/app" ]]; then
    mkdir -p "$BIN_DIR"

    if [[ -f "$SRC_DIR/app/main.py" ]]; then
        # ── 模式 A：扁平單入口，啟動腳本名 = $APP ────────────────────────────
        # 若根目錄有 pyproject.toml，安裝其依賴（如 PySide6）
        if [[ -f "$APP_DIR/pyproject.toml" ]]; then
            info "安裝依賴（$APP_DIR/pyproject.toml）"
            "$VENV_DIR/bin/pip" install --quiet --upgrade setuptools
            "$VENV_DIR/bin/pip" install --quiet -e "$APP_DIR"
        fi
        # 有 app/__init__.py → package 風格，用 python -m app
        # 無 app/__init__.py → standalone 風格，直接執行 app/main.py
        if [[ -f "$SRC_DIR/app/__init__.py" ]]; then
            cat > "$BIN_DIR/$APP" <<SCRIPT
#!/usr/bin/env bash
cd "$SRC_DIR"
exec "$VENV_DIR/bin/python" -m app "\$@"
SCRIPT
        else
            cat > "$BIN_DIR/$APP" <<SCRIPT
#!/usr/bin/env bash
cd "$SRC_DIR/app"
exec "$VENV_DIR/bin/python" "$SRC_DIR/app/main.py" "\$@"
SCRIPT
        fi
        chmod +x "$BIN_DIR/$APP"
        info "啟動腳本：$BIN_DIR/$APP"
        LAUNCHERS+=("$APP")
    else
        # ── 模式 B：多元件子目錄，掃描 app/*/ ────────────────────────────────
        for subdir in "$SRC_DIR/app"/*/; do
            [[ -d "$subdir" ]] || continue
            component=$(basename "$subdir")

            # 純模組目錄（無 main.py 也無 pyproject.toml）→ 跳過
            if [[ ! -f "$subdir/main.py" && ! -f "$subdir/pyproject.toml" ]]; then
                continue
            fi

            if [[ -f "$subdir/pyproject.toml" ]]; then
                info "安裝 app/$component（GUI client）"
                "$VENV_DIR/bin/pip" install --quiet -e "$subdir"
            fi
            # 有 __init__.py → package 風格，用 python -m app.<component>
            # 無 __init__.py → standalone 風格，直接執行 main.py
            if [[ -f "$subdir/__init__.py" ]]; then
                cat > "$BIN_DIR/$component" <<SCRIPT
#!/usr/bin/env bash
cd "$SRC_DIR"
exec "$VENV_DIR/bin/python" -m app.$component "\$@"
SCRIPT
            else
                cat > "$BIN_DIR/$component" <<SCRIPT
#!/usr/bin/env bash
cd "$SRC_DIR/app/$component"
exec "$VENV_DIR/bin/python" "$SRC_DIR/app/$component/main.py" "\$@"
SCRIPT
            fi
            chmod +x "$BIN_DIR/$component"
            info "啟動腳本：$BIN_DIR/$component"
            LAUNCHERS+=("$component")
        done
    fi
fi

# ── 提示 PATH ────────────────────────────────────────────────────────────────
if [[ ":$PATH:" != *":$BIN_DIR:"* ]]; then
    warn "請將 $BIN_DIR 加入 PATH："
    warn "  echo 'export PATH=\"$BIN_DIR:\$PATH\"' >> ~/.bashrc"
fi

# ── 儲存路徑設定檔 ───────────────────────────────────────────────────────────
forge_save_config

# ── 建立 XDG .desktop 捷徑（僅 --desktop 旗標時啟用）────────────────────────
if $INSTALL_DESKTOP && [[ ${#LAUNCHERS[@]} -gt 0 ]]; then
    step "6/6  建立桌面功能表捷徑"
    DESKTOP_DIR="$HOME/.local/share/applications"
    mkdir -p "$DESKTOP_DIR"
    for launcher in "${LAUNCHERS[@]}"; do
        ICON_PATH="$SRC_DIR/app/icons/$launcher.png"
        [[ -f "$ICON_PATH" ]] || ICON_PATH="$SRC_DIR/app/icons/$APP.png"
        [[ -f "$ICON_PATH" ]] || ICON_PATH="utilities-terminal"
        DESKTOP_FILE="$DESKTOP_DIR/$launcher.desktop"
        cat > "$DESKTOP_FILE" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$launcher
Exec=$BIN_DIR/$launcher
Icon=$ICON_PATH
Terminal=false
Categories=Utility;
StartupNotify=true
DESKTOP
        chmod 644 "$DESKTOP_FILE"
        info ".desktop 捷徑：$DESKTOP_FILE"
    done
    update-desktop-database "$DESKTOP_DIR" 2>/dev/null || true
fi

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
