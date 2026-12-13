# _forge_lib.sh — Forge gui 範本共用函式庫
# 由 install-app.sh / update-app.sh / uninstall-app.sh / smoke-test.sh / dev-start.sh 等 source 載入
# 不可直接執行（由 forge 管理，請勿手改；專案特例請改 forge 模板）
# 使用前須先設定：APP  APP_DIR（install/update 用）
#
# 安裝目錄結構（LIB_DIR = <install-base>/<APP>）：
#   src/   原始碼快照（update 時 rsync --delete）
#   venv/  虛擬環境
#   conf/  設定檔（由專案 conf/ 複製，不覆蓋既有檔案）
#   data/  初始資料（由專案 data/ 複製，不覆蓋既有檔案）
#   .forge-install  安裝標記（forge_paths.py 以此定位 conf/ data/；並記錄本安裝產生的
#                   啟動腳本 LAUNCHERS 與 .desktop 捷徑 DESKTOP，供 update／uninstall 依清單清理）
#   logs/  安裝／更新日誌（install-*.log、update-*.log，各保留最新 10 份）
# 啟動腳本一律：PYTHONPATH=src、工作目錄=LIB_DIR（與開發時工作目錄=專案根目錄對稱）
# 啟動腳本歸屬：腳本內 `# forge-owner: <LIB_DIR>`、.desktop 內 `X-Forge-Owner=<LIB_DIR>`；
#   只建立／覆蓋／刪除屬於本安裝的檔案（見 forge_file_owner）

# ── 隔離呼叫端的 PYTHONPATH ────────────────────────────────────────────────
# 呼叫端（IDE、其他 venv 的終端機）可能帶著別的 site-packages；pip 會誤判套件「已安裝」而略過，
# smoke-test 的 import 也可能誤用外部套件而假性通過。腳本內一律不繼承，需要時再明確設定。
unset PYTHONPATH

# ── 安裝過程日誌（forge_start_log / forge_pip，見 _forge_log.sh）──────────────
# shellcheck source=scripts/_forge_log.sh
source "$(dirname "${BASH_SOURCE[0]}")/_forge_log.sh"

# ── 顏色與 log（先定義，後續函式會用到）────────────────────────────────────
GREEN='\033[0;32m'; YELLOW='\033[1;33m'; RED='\033[0;31m'; CYAN='\033[0;36m'; NC='\033[0m'
info()  { echo -e "${GREEN}[INFO]${NC}  $*"; }
warn()  { echo -e "${YELLOW}[WARN]${NC}  $*"; }
error() { echo -e "${RED}[ERROR]${NC} $*"; exit 1; }
step()  { echo -e "${CYAN}━━ $* ${NC}"; }

# ── 設定檔路徑 ───────────────────────────────────────────────────────────────
_DEFAULT_FORGE_CONFIG="$HOME/.local/lib/${APP}/.forge-config"

# ── 解析路徑引數 ─────────────────────────────────────────────────────────────
# 用法：forge_parse_path_args "$@"
#   支援：--install-base <dir>  --bin-dir <dir>
#   解析完後設定 INSTALL_BASE BIN_DIR；剩餘引數存入 _FORGE_REMAINING_ARGS
forge_parse_path_args() {
    _FORGE_REMAINING_ARGS=()
    while [[ $# -gt 0 ]]; do
        case "$1" in
            --install-base)
                [[ -n "${2:-}" ]] || error "--install-base 需要指定目錄"
                INSTALL_BASE="$2"; shift 2 ;;
            --bin-dir)
                [[ -n "${2:-}" ]] || error "--bin-dir 需要指定目錄"
                BIN_DIR="$2"; shift 2 ;;
            *) _FORGE_REMAINING_ARGS+=("$1"); shift ;;
        esac
    done
}

# ── 寫入設定檔（install-app.sh 安裝完後呼叫）────────────────────────────────
forge_save_config() {
    mkdir -p "$(dirname "$_DEFAULT_FORGE_CONFIG")"

    # 取得來源專案的 git 資訊（APP_DIR 為來源目錄，可能是遠端暫存複本）
    local git_commit git_branch git_date
    git_commit=$(git -C "$APP_DIR" rev-parse HEAD              2>/dev/null || echo "unknown")
    git_branch=$(git -C "$APP_DIR" rev-parse --abbrev-ref HEAD 2>/dev/null || echo "unknown")
    git_date=$(git -C "$APP_DIR" log -1 --format="%ci"        2>/dev/null || echo "unknown")
    local install_time
    install_time=$(date "+%Y-%m-%d %H:%M:%S %z")

    cat > "$_DEFAULT_FORGE_CONFIG" <<CFG
# Forge 安裝路徑設定（由 install-app.sh 自動產生，請勿手動修改）
INSTALL_BASE=$INSTALL_BASE
BIN_DIR=$BIN_DIR
GIT_COMMIT=$git_commit
GIT_BRANCH=$git_branch
GIT_DATE=$git_date
INSTALL_TIME=$install_time
CFG
    info "路徑設定已儲存：$_DEFAULT_FORGE_CONFIG"
    info "安裝版本：$git_branch @ ${git_commit:0:12}（$git_date）"
}

# ── 讀取設定檔（update / uninstall / smoke-test 呼叫）───────────────────────
# 優先順序：引數指定 > .forge-config > 預設值
forge_load_config() {
    if [[ -f "$_DEFAULT_FORGE_CONFIG" ]]; then
        local saved_base saved_bin
        saved_base=$(grep '^INSTALL_BASE=' "$_DEFAULT_FORGE_CONFIG" | cut -d= -f2- || true)
        saved_bin=$(grep  '^BIN_DIR='      "$_DEFAULT_FORGE_CONFIG" | cut -d= -f2- || true)
        INSTALL_BASE="${INSTALL_BASE:-${saved_base:-$HOME/.local/lib}}"
        BIN_DIR="${BIN_DIR:-${saved_bin:-$HOME/.local/bin}}"
    else
        INSTALL_BASE="${INSTALL_BASE:-$HOME/.local/lib}"
        BIN_DIR="${BIN_DIR:-$HOME/.local/bin}"
    fi
}

# ── 設定路徑常數（INSTALL_BASE / BIN_DIR 決定後呼叫）───────────────────────
forge_set_paths() {
    INSTALL_BASE="${INSTALL_BASE:-$HOME/.local/lib}"
    BIN_DIR="${BIN_DIR:-$HOME/.local/bin}"
    LIB_DIR="${INSTALL_BASE}/${APP}"
    SRC_DIR="$LIB_DIR/src"
    VENV_DIR="$LIB_DIR/venv"
    CONF_DIR="$LIB_DIR/conf"
    DATA_DIR="$LIB_DIR/data"
}

# ── rsync 排除規則 ────────────────────────────────────────────────────────────
RSYNC_EXCLUDE=(--exclude='__pycache__/' --exclude='*.pyc' --exclude='.git/'
               --exclude='tests/' --exclude='*.egg-info/')

# ── Python 版本檢查 ───────────────────────────────────────────────────────────
# 用法：forge_check_python "3.11"
forge_check_python() {
    local min_ver="${1:-3.11}"
    PYTHON=$(command -v python3 || true)
    [[ -z "$PYTHON" ]] && error "找不到 python3"
    python3 -c "
import sys
req = tuple(int(x) for x in '${min_ver}'.split('.'))
if sys.version_info[:2] < req:
    sys.exit(1)
" || error "需要 Python >= ${min_ver}"
}

# ── rsync 同步 app/ pkg/ tools/ 與根目錄 Python 檔 ───────────────────────────
# 用法：forge_rsync_src [--delete]
#   --delete 只作用於 app/ pkg/ tools/ 子目錄；conf/ data/ 不在 src/ 內，不受影響
forge_rsync_src() {
    local extra_flags=()
    [[ "${1:-}" == "--delete" ]] && extra_flags=(--delete)
    if [[ -d "$APP_DIR/app" ]]; then
        rsync -a "${extra_flags[@]}" "${RSYNC_EXCLUDE[@]}" "$APP_DIR/app/" "$SRC_DIR/app/"
        info "rsync app/ → $SRC_DIR/app/"
    fi
    if [[ -d "$APP_DIR/pkg" ]]; then
        rsync -a "${extra_flags[@]}" "${RSYNC_EXCLUDE[@]}" "$APP_DIR/pkg/" "$SRC_DIR/pkg/"
        info "rsync pkg/ → $SRC_DIR/pkg/"
    fi
    if [[ -d "$APP_DIR/tools" ]]; then
        rsync -a "${extra_flags[@]}" "${RSYNC_EXCLUDE[@]}" "$APP_DIR/tools/" "$SRC_DIR/tools/"
        info "rsync tools/ → $SRC_DIR/tools/"
    fi
    # 根目錄檔案：forge_paths.py（路徑查找）、pyproject.toml（專案唯一的第三方相依宣告）
    local f
    for f in forge_paths.py pyproject.toml; do
        if [[ -f "$APP_DIR/$f" ]]; then
            cp -p "$APP_DIR/$f" "$SRC_DIR/$f"
            info "複製 $f → $SRC_DIR/"
        fi
    done
}

# ── 刪除前確認（rsync --delete 之前呼叫）──────────────────────────────────────
# 用法：forge_confirm_delete <0|1：已指定 --yes> [0|1：已指定 --gui]
#   以 rsync --dry-run 列出 forge_rsync_src --delete 會刪除的檔案；沒有則直接返回。
#   有則依序：--yes 直接繼續；--gui 且可開視窗時由 zenity 確認；否則終端機輸入 y 才繼續，
#   沒有終端機則中止（不更動任何檔案）
forge_confirm_delete() {
    local assume_yes="${1:-0}" use_gui="${2:-0}" sub out line answer=""
    local doomed=()
    for sub in app pkg tools; do
        [[ -d "$APP_DIR/$sub" && -d "$SRC_DIR/$sub" ]] || continue
        out=$(rsync -a --delete --dry-run -8 --out-format='%i %n' \
              "${RSYNC_EXCLUDE[@]}" "$APP_DIR/$sub/" "$SRC_DIR/$sub/")
        while IFS= read -r line; do
            [[ "$line" =~ ^\*deleting\ +(.*)$ ]] || continue
            doomed+=("$sub/${BASH_REMATCH[1]}")
        done <<< "$out"
    done
    (( ${#doomed[@]} > 0 )) || return 0

    warn "以下 ${#doomed[@]} 個項目只存在安裝版（$SRC_DIR），更新會刪除："
    printf '    %s\n' "${doomed[@]}"
    if [[ "$assume_yes" == 1 ]]; then
        info "已指定 --yes，繼續更新"
        return 0
    fi
    if [[ "$use_gui" == 1 ]]; then
        if command -v zenity >/dev/null && [[ -n "${DISPLAY:-}${WAYLAND_DISPLAY:-}" ]]; then
            forge_confirm_delete_gui "${doomed[@]}" \
                || error "未確認刪除（取消、關閉視窗或視窗無法開啟），未更動任何檔案"
            info "已在視窗確認，繼續更新"
            return 0
        fi
        warn "沒有 zenity 或圖形環境，改用終端機確認"
    fi
    [[ -t 0 ]] || error "沒有終端機可確認，已中止（未更動任何檔案）。確認清單後加 --yes 重跑"
    printf '確定刪除並更新？[y/N] '
    read -r answer || true
    [[ "$answer" == [yY] ]] || error "使用者取消，未更動任何檔案"
}

# 以 zenity 顯示可捲動的刪除清單；只有按「刪除並更新」回傳 0
forge_confirm_delete_gui() {
    local text
    text=$(printf '以下 %d 個項目只存在安裝版（%s），更新會刪除：\n\n' "$#" "$SRC_DIR"
           printf '%s\n' "$@")
    zenity --text-info --title="$APP 更新：確認刪除" --width=640 --height=480 \
           --ok-label="刪除並更新" --cancel-label="取消" <<< "$text"
}

# ── 不覆蓋複製（conf/ data/）──────────────────────────────────────────────────
# 用法：forge_copy_noclobber <來源目錄> <目的目錄> <標籤>
#   只複製目的端不存在的檔案；既有檔案（使用者已修改的設定）一律保留
forge_copy_noclobber() {
    local src="$1" dst="$2" label="$3"
    [[ -d "$src" ]] || return 0
    mkdir -p "$dst"
    local added
    added=$(rsync -a --ignore-existing --out-format='%n' \
                --exclude='__pycache__/' --exclude='*.pyc' \
                "$src/" "$dst/" | grep -v '/$' || true)
    if [[ -n "$added" ]]; then
        info "$label：新增 $(echo "$added" | wc -l) 個檔案 → $dst"
        echo "$added" | sed 's/^/          + /'
    else
        info "$label：無新增檔案（既有檔案不覆蓋）→ $dst"
    fi
}

# ── conf/ data/ 安裝 ─────────────────────────────────────────────────────────
forge_install_conf_data() {
    forge_copy_noclobber "$APP_DIR/conf" "$CONF_DIR" "conf/"
    forge_copy_noclobber "$APP_DIR/data" "$DATA_DIR" "data/"
}

# ── 安裝標記（forge_paths.py 定位用；並記錄本安裝產生的啟動腳本與捷徑）──────
# 寫入 LAUNCHERS（forge_make_launchers 的結果）與 DESKTOP（FORGE_DESKTOP；未設定時沿用舊標記）
forge_write_install_marker() {
    local launchers="${LAUNCHERS[*]:-}" desktop
    desktop="${FORGE_DESKTOP-$(forge_marker_get DESKTOP)}"
    cat > "$LIB_DIR/.forge-install" <<MARK
# Forge 安裝標記（由 install/update 腳本產生，請勿手動修改）
APP=$APP
LIB_DIR=$LIB_DIR
SRC_DIR=$SRC_DIR
CONF_DIR=$CONF_DIR
DATA_DIR=$DATA_DIR
BIN_DIR=$BIN_DIR
LAUNCHERS=$launchers
DESKTOP=$desktop
MARK
}

# 用法：forge_marker_get <鍵>   → 輸出安裝標記中的值（無標記或無此鍵時輸出空字串）
forge_marker_get() {
    local m="$LIB_DIR/.forge-install"
    [[ -f "$m" ]] || return 0
    { grep "^$1=" "$m" || true; } | tail -n 1 | cut -d= -f2-
}

# 用法：forge_marker_has <鍵>   → 安裝標記含此鍵時回傳 0（區分「清單為空」與「舊版標記無此欄位」）
forge_marker_has() {
    [[ -f "$LIB_DIR/.forge-install" ]] && grep -q "^$1=" "$LIB_DIR/.forge-install"
}

# ── pkg/ 拓撲排序安裝 ────────────────────────────────────────────────────────
# 用法：forge_install_pkgs
forge_install_pkgs() {
    [[ -d "$SRC_DIR/pkg" ]] || return 0
    info "掃描 pkg/ 相依關係，計算安裝順序…"

    local pkg_order
    pkg_order=$(python3 - "$SRC_DIR/pkg" <<'PYEOF'
import sys, os, re
from collections import deque

pkg_dir = sys.argv[1]
pkgs = {}
for d in os.listdir(pkg_dir):
    pj = os.path.join(pkg_dir, d, "pyproject.toml")
    if not os.path.isfile(pj):
        continue
    with open(pj) as f:
        content = f.read()
    m = re.search(r'^\[project\].*?^name\s*=\s*["\']([^"\']+)["\']',
                  content, re.MULTILINE | re.DOTALL)
    pkgs[d] = m.group(1) if m else d

graph = {d: set() for d in pkgs}
for d in pkgs:
    pj = os.path.join(pkg_dir, d, "pyproject.toml")
    with open(pj) as f:
        content = f.read()
    m = re.search(r'\[project\].*?^dependencies\s*=\s*\[(.*?)\]',
                  content, re.MULTILINE | re.DOTALL)
    if not m:
        continue
    for dep_line in m.group(1).splitlines():
        dep_name = re.split(r'[>=<!;\[]', dep_line.strip().strip('"\','))[0].strip()
        for other_d, other_name in pkgs.items():
            if other_name == dep_name and other_d != d:
                graph[d].add(other_d)

in_degree = {d: 0 for d in pkgs}
for d, deps in graph.items():
    for dep in deps:
        in_degree[d] += 1
queue = deque(d for d in pkgs if in_degree[d] == 0)
order = []
while queue:
    node = queue.popleft()
    order.append(node)
    for d, deps in graph.items():
        if node in deps:
            in_degree[d] -= 1
            if in_degree[d] == 0:
                queue.append(d)
if len(order) != len(pkgs):
    order = sorted(pkgs.keys())
print(" ".join(order))
PYEOF
    )

    for pkg_dirname in $pkg_order; do
        local pkg_path="$SRC_DIR/pkg/$pkg_dirname"
        [[ -f "$pkg_path/pyproject.toml" ]] || continue
        # 若存在 .forge-extras，讀取 extras 標記（如 [shioaji]）
        local extras=""
        if [[ -f "$pkg_path/.forge-extras" ]]; then
            extras=$(cat "$pkg_path/.forge-extras" | tr -d '[:space:]')
        fi
        info "安裝 pkg/$pkg_dirname${extras}"
        forge_pip "$VENV_DIR/bin/pip" install -e "${pkg_path}${extras}"
    done
}

# ── app/ 佈局判斷 ─────────────────────────────────────────────────────────────
# 用法：forge_layout <app 根目錄>   → 輸出 A（app/main.py 存在）或 B
forge_layout() {
    [[ -f "$1/app/main.py" ]] && echo A || echo B
}

# ── 列出模式 B 元件 ──────────────────────────────────────────────────────────
# 用法：forge_components <app 根目錄>
#   元件 = app/<子目錄> 含 main.py 或 __main__.py；其餘（純元件庫）略過
forge_components() {
    local root="$1" subdir
    [[ -d "$root/app" ]] || return 0
    for subdir in "$root/app"/*/; do
        [[ -d "$subdir" ]] || continue
        [[ -f "$subdir/main.py" || -f "$subdir/__main__.py" ]] || continue
        basename "$subdir"
    done
}

# ── 啟動指令 ─────────────────────────────────────────────────────────────────
# 用法：forge_launch_cmd <app 根目錄> <venv 目錄> [元件]
#   輸出啟動指令（不含引數），只依目錄結構決定（開發與安裝行為一致）：
#   有 __init__.py 且有 __main__.py → python -m app[.<元件>]；否則 → python <main.py>
forge_launch_cmd() {
    local root="$1" venv="$2" component="${3:-}"
    local dir="$root/app${component:+/$component}"
    local mod="app${component:+.$component}"
    if [[ -f "$dir/__init__.py" && -f "$dir/__main__.py" ]]; then
        echo "\"$venv/bin/python\" -m $mod"
    else
        echo "\"$venv/bin/python\" \"$dir/main.py\""
    fi
}

# ── 啟動腳本／.desktop 歸屬判斷 ──────────────────────────────────────────────
# 用法：forge_file_owner <檔案>   → 輸出：
#   none     檔案不存在
#   self     屬於本安裝（forge-owner 標記 = LIB_DIR；舊版無標記者：內容含 cd "LIB_DIR" 或 SRC_DIR/）
#   other    屬於其他 forge 安裝（標記指向別的 LIB_DIR）
#   unknown  無標記且內容與本安裝無關（舊版其他安裝或非 forge 產生）
forge_file_owner() {
    local f="$1" owner
    [[ -e "$f" || -L "$f" ]] || { echo none; return 0; }
    owner=$(forge_owner_tag "$f")
    if [[ -n "$owner" ]]; then
        [[ "$owner" == "$LIB_DIR" ]] && echo self || echo other
    elif grep -qF -e "cd \"$LIB_DIR\"" -e "$SRC_DIR/" "$f" 2>/dev/null; then
        echo self
    else
        echo unknown
    fi
}

# 用法：forge_owner_tag <檔案>   → 輸出檔案內的歸屬標記值（無則空字串）
forge_owner_tag() {
    { grep -m 1 -E '^(# forge-owner:|X-Forge-Owner=)' "$1" 2>/dev/null || true; } \
        | sed -E 's/^(# forge-owner:|X-Forge-Owner=)[[:space:]]*//'
}

# 用法：forge_owner_desc <檔案>   → 歸屬說明（供警告訊息）
forge_owner_desc() {
    local owner
    owner=$(forge_owner_tag "$1")
    echo "${owner:-非本安裝產生（無 forge-owner 標記）}"
}

# 用法：forge_remove_owned <檔案> <說明> [--force-unknown]
#   只刪除屬於本安裝的檔案；--force-unknown 時連無標記且無法判斷者一併刪除（uninstall --desktop 相容舊版）
forge_remove_owned() {
    local f="$1" label="$2" force="${3:-}"
    case "$(forge_file_owner "$f")" in
        none)    return 0 ;;
        self)    rm -f "$f"; info "$label已移除：$f" ;;
        unknown) if [[ "$force" == --force-unknown ]]; then
                     rm -f "$f"; info "$label已移除：$f"
                 else
                     warn "略過 $f：$(forge_owner_desc "$f")"
                 fi ;;
        other)   warn "略過 $f：屬於 $(forge_owner_desc "$f")" ;;
    esac
}

# ── 產生單一啟動腳本 ─────────────────────────────────────────────────────────
# 用法：forge_write_launcher <名稱> <啟動指令>
#   目標已存在且不屬於本安裝時不覆蓋，加入 _FORGE_SKIPPED 並回傳 1
forge_write_launcher() {
    local name="$1" cmd="$2" owner
    owner=$(forge_file_owner "$BIN_DIR/$name")
    if [[ "$owner" == other || "$owner" == unknown ]]; then
        warn "啟動腳本 $BIN_DIR/$name 已存在且不屬於本安裝（$(forge_owner_desc "$BIN_DIR/$name")），未覆蓋"
        _FORGE_SKIPPED+=("$name")
        return 1
    fi
    cat > "$BIN_DIR/$name" <<SCRIPT
#!/usr/bin/env bash
# 由 forge 產生（$APP）：PYTHONPATH=src、工作目錄=安裝根目錄
# forge-owner: $LIB_DIR
# 不繼承呼叫端 PYTHONPATH：各 forge gui 專案的頂層套件都叫 app，
# 繼承別的專案路徑（如從另一個 forge app 開出的終端機）會讓 import app 指向錯的專案
export PYTHONPATH="$SRC_DIR"
cd "$LIB_DIR"
exec $cmd "\$@"
SCRIPT
    chmod +x "$BIN_DIR/$name"
    info "啟動腳本：$BIN_DIR/$name"
}

# ── 安裝專案相依（根目錄 pyproject.toml，install / update / dev-start 共用）────
# 用法：forge_install_project_deps <專案根目錄>
#   一個專案只有一個 pyproject.toml，其 dependencies 由 forge deps（pip freeze）鎖定
forge_install_project_deps() {
    local root="$1"
    if [[ -f "$root/pyproject.toml" ]]; then
        info "安裝相依（pyproject.toml）"
        forge_pip "$VENV_DIR/bin/pip" install --upgrade setuptools
        forge_pip "$VENV_DIR/bin/pip" install -e "$root"
    else
        warn "缺少根目錄 pyproject.toml，未安裝第三方相依（請執行 forge migrate）"
    fi
}

# ── 安裝 app 依賴並產生全部啟動腳本（install / update 共用）─────────────────
# 結果：LAUNCHERS（實際寫入的啟動腳本）、_FORGE_SKIPPED（名稱被其他安裝佔用而略過）
# 舊安裝標記 LAUNCHERS 有、這次沒有的名稱（元件已刪除或改名）：屬於本安裝者一併移除
forge_make_launchers() {
    LAUNCHERS=()
    _FORGE_SKIPPED=()
    if [[ -d "$SRC_DIR/app" ]]; then
        mkdir -p "$BIN_DIR"
        forge_install_project_deps "$SRC_DIR"
        if [[ "$(forge_layout "$SRC_DIR")" == A ]]; then
            if forge_write_launcher "$APP" "$(forge_launch_cmd "$SRC_DIR" "$VENV_DIR")"; then
                LAUNCHERS+=("$APP")
            fi
        else
            local component
            while read -r component; do
                [[ -n "$component" ]] || continue
                if forge_write_launcher "$component" "$(forge_launch_cmd "$SRC_DIR" "$VENV_DIR" "$component")"; then
                    LAUNCHERS+=("$component")
                fi
            done < <(forge_components "$SRC_DIR")
        fi
    fi
    forge_cleanup_stale_launchers
    if [[ ${#_FORGE_SKIPPED[@]} -gt 0 ]]; then
        warn "以下啟動腳本名稱被其他安裝佔用，未產生：${_FORGE_SKIPPED[*]}"
        warn "  確認不再需要後手動刪除該檔案，再重跑 update-app.sh"
    fi
}

# ── 清除不再產生的舊啟動腳本（依舊安裝標記 LAUNCHERS）──────────────────────
forge_cleanup_stale_launchers() {
    local name desktop
    desktop="${FORGE_DESKTOP-$(forge_marker_get DESKTOP)}"
    for name in $(forge_marker_get LAUNCHERS); do
        [[ " ${LAUNCHERS[*]:-} " == *" $name "* ]] && continue
        [[ " ${_FORGE_SKIPPED[*]:-} " == *" $name "* ]] && continue
        forge_remove_owned "$BIN_DIR/$name" "舊啟動腳本"
        if [[ " $desktop " == *" $name "* ]]; then
            forge_remove_owned "$HOME/.local/share/applications/$name.desktop" "舊 .desktop 捷徑"
            desktop=$(tr ' ' '\n' <<<"$desktop" | grep -vx "$name" | xargs || true)
        fi
    done
    FORGE_DESKTOP="$desktop"
}

# ── 建立 .desktop 捷徑（install --desktop）────────────────────────────────────
# 用法：forge_write_desktop <名稱>   不屬於本安裝的既有捷徑不覆蓋，回傳 1
forge_write_desktop() {
    local name="$1" dir="$HOME/.local/share/applications" icon owner
    local file="$dir/$name.desktop"
    owner=$(forge_file_owner "$file")
    if [[ "$owner" == other || "$owner" == unknown ]]; then
        warn ".desktop 捷徑 $file 已存在且不屬於本安裝（$(forge_owner_desc "$file")），未覆蓋"
        return 1
    fi
    mkdir -p "$dir"
    icon="$SRC_DIR/app/icons/$name.png"
    [[ -f "$icon" ]] || icon="$SRC_DIR/app/icons/$APP.png"
    [[ -f "$icon" ]] || icon="utilities-terminal"
    cat > "$file" <<DESKTOP
[Desktop Entry]
Type=Application
Name=$name
Exec=$BIN_DIR/$name
Icon=$icon
Terminal=false
Categories=Utility;
StartupNotify=true
X-Forge-Owner=$LIB_DIR
DESKTOP
    chmod 644 "$file"
    info ".desktop 捷徑：$file"
}

# ── 依目錄結構列出應產生的啟動腳本名稱（舊版安裝標記無 LAUNCHERS 時的退路）──
forge_launcher_names() {
    local root="$1"
    [[ -d "$root/app" ]] || return 0
    if [[ "$(forge_layout "$root")" == A ]]; then
        echo "$APP"
    else
        forge_components "$root"
    fi
}
