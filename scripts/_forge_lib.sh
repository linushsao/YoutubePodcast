# _forge_lib.sh — Forge gui 範本共用函式庫
# 由 install-app.sh / update-app.sh / uninstall-app.sh / smoke-test.sh source 載入
# 不可直接執行
# 使用前須先設定：APP  APP_DIR（install/update 用）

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

# ── rsync 同步 app/ 與 pkg/ ───────────────────────────────────────────────────
# 用法：forge_rsync_src [--delete]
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
        "$VENV_DIR/bin/pip" install --quiet -e "${pkg_path}${extras}"
    done
}

# ── 解析 pyproject.toml 的第一個 entry point ─────────────────────────────────
# 用法：entry=$(forge_entry_point "/path/to/app/subdir" "fallback_name")
forge_entry_point() {
    local subdir="$1" fallback="${2:-}"
    python3 -c "
import re
content = open('${subdir}/pyproject.toml').read()
m = re.search(r'\[project\.scripts\](.*?)(\[|\Z)', content, re.DOTALL)
if m:
    first = re.search(r'^(\S+)\s*=', m.group(1), re.MULTILINE)
    print(first.group(1).strip() if first else '${fallback}')
else:
    print('${fallback}')
" 2>/dev/null || echo "$fallback"
}
