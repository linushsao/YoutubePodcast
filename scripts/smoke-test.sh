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

# ── 2. 啟動腳本（掃描 src/app/ 子目錄） ─────────────────────────────────────
if [[ -d "$SRC_DIR/app" ]]; then
    info "啟動腳本檢查"
    for subdir in "$SRC_DIR/app"/*/; do
        [[ -d "$subdir" ]] || continue
        bin_file="$BIN_DIR/$(basename "$subdir")"
        [[ -f "$bin_file" && -x "$bin_file" ]] \
            && pass "啟動腳本：$bin_file" \
            || fail "啟動腳本缺失或不可執行：$bin_file"
    done
    echo
fi

# ── 3. pkg/ 套件 import 驗證 ─────────────────────────────────────────────────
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

# ── 4. app/ 子目錄功能驗證 ───────────────────────────────────────────────────
if [[ -d "$SRC_DIR/app" ]]; then
    info "app/ 元件驗證"
    for subdir in "$SRC_DIR/app"/*/; do
        [[ -d "$subdir" ]] || continue
        component=$(basename "$subdir")
        if [[ -f "$subdir/pyproject.toml" ]]; then
            entry_point=$(forge_entry_point "$subdir" "$component")
            "$VENV_DIR/bin/$entry_point" --help &>/dev/null \
                && pass "app/$component --help 正常（entry: $entry_point）" \
                || fail "app/$component --help 失敗（entry: $entry_point）"
        else
            PYTHONPATH="$SRC_DIR/app" \
            "$VENV_DIR/bin/python" -c "import $component" 2>/dev/null \
                && pass "import app/$component（service 模組）" \
                || fail "import app/$component 失敗"
        fi
    done
    echo
fi

# ── 結果統計 ──────────────────────────────────────────────────────────────────
echo "=== 測試結果：${PASS} 通過 / ${FAIL} 失敗 ==="
[[ $FAIL -eq 0 ]] || exit 1
