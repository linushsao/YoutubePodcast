#!/usr/bin/env bash
# Youtubepodcast 安裝冒煙測試（不啟動任何 service）
# 用法：bash scripts/smoke-test.sh [--install-base <dir>] [--bin-dir <dir>]
#   路徑通常由 .forge-config 自動讀取，安裝時若用預設路徑則不需傳入
set -euo pipefail

APP="youtubepodcast"
# shellcheck source=scripts/_forge_lib.sh
source "$(dirname "$0")/_forge_lib.sh"

forge_parse_path_args "$@"
forge_load_config
forge_set_paths

PASS=0; FAIL=0
pass() { echo -e "  ${GREEN}✓${NC} $*"; PASS=$((PASS+1)); }
fail() { echo -e "  ${RED}✗${NC} $*"; FAIL=$((FAIL+1)); }

echo "=== Youtubepodcast Smoke Test ==="
echo "安裝目錄：$LIB_DIR"
echo

# ── 1. 安裝目錄與 venv ───────────────────────────────────────────────────────
info "安裝目錄檢查"
[[ -d "$LIB_DIR"      ]] && pass "lib 目錄存在"   || fail "lib 目錄不存在：$LIB_DIR"
[[ -d "$VENV_DIR/bin" ]] && pass "venv 存在"       || fail "venv 不存在：$VENV_DIR"
[[ -d "$SRC_DIR"      ]] && pass "src 目錄存在"    || fail "src 目錄不存在：$SRC_DIR"
echo

# ── 2. 安裝標記與 conf/ ─────────────────────────────────────────────────────
info "安裝標記檢查"
[[ -f "$LIB_DIR/.forge-install" ]] && pass "安裝標記存在：$LIB_DIR/.forge-install" \
                                   || fail "安裝標記不存在：$LIB_DIR/.forge-install"
[[ -f "$SRC_DIR/forge_paths.py" ]] && pass "forge_paths.py 存在" \
                                   || fail "forge_paths.py 不存在：$SRC_DIR/forge_paths.py"
[[ -f "$SRC_DIR/.forge-version" ]] && fail "src/ 內不應有 .forge-version（會被誤判為開發目錄）" \
                                   || pass "src/ 無開發標記"
echo

# ── 3. 啟動腳本（依目錄結構應產生者；須存在、可執行且屬於本安裝）──────────
info "啟動腳本檢查"
while read -r name; do
    [[ -n "$name" ]] || continue
    bin_file="$BIN_DIR/$name"
    owner=$(forge_file_owner "$bin_file")
    if [[ "$owner" == self && -x "$bin_file" ]]; then
        pass "啟動腳本：$bin_file"
    elif [[ "$owner" == none ]]; then
        fail "啟動腳本缺失：$bin_file"
    elif [[ "$owner" == self ]]; then
        fail "啟動腳本不可執行：$bin_file"
    else
        fail "啟動腳本被其他安裝佔用：$bin_file（$(forge_owner_desc "$bin_file")）"
    fi
done < <(forge_launcher_names "$SRC_DIR")
if ! forge_marker_has LAUNCHERS; then
    fail "安裝標記無啟動腳本清單 LAUNCHERS（請重跑 update-app.sh）"
fi
echo

# ── 4. pkg/ 套件 import 驗證 ─────────────────────────────────────────────────
if [[ -d "$SRC_DIR/pkg" ]]; then
    info "pkg/ 套件 import 驗證"
    for pkg_path in "$SRC_DIR/pkg"/*/; do
        [[ -f "$pkg_path/pyproject.toml" ]] || continue
        pkg_name=$(python3 - <<INNER 2>/dev/null || true
import re
content = open("${pkg_path}pyproject.toml").read()
m = re.search(r"packages\s*=\s*\[\s*[\"']([^\"']+)", content)
if m:
    print(m.group(1).strip())
else:
    m = re.search(r"^\[project\].*?^name\s*=\s*[\"']([^\"']+)",
                  content, re.MULTILINE | re.DOTALL)
    print(m.group(1).replace("-","_") if m else "")
INNER
)
        [[ -z "$pkg_name" ]] && continue
        "$VENV_DIR/bin/python" -c "import $pkg_name" 2>/dev/null \
            && pass "import $pkg_name" \
            || fail "import $pkg_name 失敗"
    done
    echo
fi

# ── 5. forge_paths 定位驗證（以安裝環境執行）────────────────────────────────
info "forge_paths 定位驗證"
if [[ -f "$SRC_DIR/forge_paths.py" ]]; then
    resolved=$(cd "$LIB_DIR" && PYTHONPATH="$SRC_DIR" "$VENV_DIR/bin/python" \
               -c "import forge_paths as f; print(f.mode(), f.conf_dir())" 2>/dev/null || true)
    [[ "$resolved" == "install $CONF_DIR" ]] \
        && pass "forge_paths：$resolved" \
        || fail "forge_paths 定位錯誤：「$resolved」，預期「install $CONF_DIR」"
fi
echo

# ── 結果統計 ──────────────────────────────────────────────────────────────────
echo "=== 測試結果：${PASS} 通過 / ${FAIL} 失敗 ==="
[[ $FAIL -eq 0 ]] || exit 1
