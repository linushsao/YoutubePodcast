#!/usr/bin/env bash
# verify_ctl_files.sh
# 從 hashes.json 讀取基準 SHA256，核對本機檔案是否符合。
# 結尾顯示 hashes.json 的 12 碼短碼，請與 AI 提供的短碼比對以確認清單為最新版。
#
# 用法：bash verify_ctl_files.sh [專案根目錄]
#   專案根目錄預設為本腳本所在目錄

set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT="${1:-${SCRIPT_DIR}}"
HASH_FILE="${PROJECT}/hashes.json"

# ── 顏色定義 ─────────────────────────────────────────────────────
GRN='\033[0;32m'; RED='\033[0;31m'; YLW='\033[1;33m'; RST='\033[0m'
PASS="${GRN}✅ PASS${RST}"; FAIL="${RED}❌ FAIL${RST}"; SKIP="${YLW}⚠  SKIP${RST}"

# ── 確認 hashes.json 存在 ────────────────────────────────────────
if [ ! -f "$HASH_FILE" ]; then
  echo -e "${RED}錯誤：找不到 hashes.json：${HASH_FILE}${RST}"
  exit 2
fi

# ── 計算 hashes.json 自身短碼 ────────────────────────────────────
hashfile_sha=$(sha256sum "$HASH_FILE" | awk '{print $1}')
hashfile_short="${hashfile_sha:0:12}"

# ── 從 hashes.json 解析 updated 與 files ─────────────────────────
read -r updated < <(python3 -c "
import json, sys
d = json.load(open('$HASH_FILE', encoding='utf-8'))
print(d.get('_updated', ''))
")

# 解析成 "rel_path<TAB>sha256" 逐行輸出
mapfile -t ENTRIES < <(python3 -c "
import json, sys
d = json.load(open('$HASH_FILE', encoding='utf-8'))
for k, v in d.get('files', {}).items():
    print(k + '\t' + v)
")

pass=0; fail=0; skip=0

# ── 核對邏輯 ─────────────────────────────────────────────────────
echo ""
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo "  Youtubepodcast 核對"
echo "  專案目錄：${PROJECT}"
echo "  清單更新：${updated}"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
printf "%-62s  %s\n" "檔案路徑" "結果"
echo "──────────────────────────────────────────────────────────────"

for entry in "${ENTRIES[@]}"; do
  rel_path="${entry%%$'\t'*}"
  expected="${entry##*$'\t'}"
  local_file="${PROJECT}/${rel_path}"

  if [ ! -f "$local_file" ]; then
    printf "%-62s  " "${rel_path}"
    echo -e "${SKIP} (檔案不存在)"
    (( skip++ )) || true
    continue
  fi

  actual=$(sha256sum "$local_file" | awk '{print $1}')

  printf "%-62s  " "${rel_path}"
  if [ "$actual" = "$expected" ]; then
    echo -e "${PASS}"
    (( pass++ )) || true
  else
    echo -e "${FAIL}"
    echo "    期望：${expected}"
    echo "    本機：${actual}"
    (( fail++ )) || true
  fi
done

echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
total=$(( pass + fail + skip ))
echo -e "  共 ${total} 個檔案　✅ ${pass} 通過　❌ ${fail} 失敗　⚠  ${skip} 缺少"
echo -e "  比對清單短碼：${YLW}${hashfile_short}${RST}　（請與 AI 提供的短碼核對）"
echo "━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━"
echo ""

if [ "$fail" -gt 0 ]; then
  exit 1
else
  exit 0
fi
