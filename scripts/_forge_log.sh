# _forge_log.sh — Forge 安裝過程日誌（gui／api 腳本共用）
# 由 forge 管理，請勿手改；專案特例請改 forge 模板
#
# 用法（在 set -euo pipefail 之後 source）：
#   source "$(dirname "$0")/_forge_log.sh"
#   forge_start_log <日誌目錄> <前綴> "$@"
#       之後腳本所有輸出（stdout + stderr）同時顯示並寫入
#       <日誌目錄>/<前綴>-YYYYmmdd-HHMMSS.log；同前綴只保留最新 FORGE_LOG_KEEP 份（預設 10）
#       失敗時記錄出錯的檔案、行號、指令與呼叫堆疊；結束時顯示日誌路徑
#   forge_pip <pip 執行檔> <pip 引數…>
#       pip 完整輸出只寫入日誌（含「Requirement already satisfied … in <路徑>」等判斷依據），
#       畫面保持精簡；失敗時畫面顯示 pip 輸出最後 20 行。未啟用日誌時等同 pip --quiet
#   forge_project_log_dir <專案根目錄>
#       建立並輸出 <專案根目錄>/logs（附 .gitignore，日誌不進版控），供遠端部署腳本在本機留存日誌

FORGE_LOG=""
_FORGE_FAILED_CMD=""
FORGE_LOG_KEEP="${FORGE_LOG_KEEP:-10}"

forge_project_log_dir() {
    local dir="$1/logs"
    mkdir -p "$dir"
    [[ -f "$dir/.gitignore" ]] || printf '*\n' > "$dir/.gitignore"
    echo "$dir"
}

forge_start_log() {
    local dir="$1" prefix="$2"
    shift 2
    mkdir -p "$dir"
    FORGE_LOG="$dir/$prefix-$(date +%Y%m%d-%H%M%S).log"
    {
        echo "# ── forge 日誌：$prefix ──────────────────────────────"
        echo "# 時間：$(date '+%Y-%m-%d %H:%M:%S %z')"
        echo "# 指令：$0 $*"
        echo "# 主機：$(hostname 2>/dev/null || echo unknown)  使用者：$(id -un)  目錄：$PWD"
        echo "# bash：$BASH_VERSION  python3：$(command -v python3 || echo 無)"
        echo "# PATH：$PATH"
        echo
    } > "$FORGE_LOG"
    _forge_rotate_logs "$dir" "$prefix"

    exec 3>&1 4>&2                               # 3／4：原始畫面輸出（只顯示、不寫日誌）
    exec > >(tee -a "$FORGE_LOG") 2>&1
    _FORGE_TEE_PID=$!
    set -E                                       # 函式內的失敗也觸發 ERR
    trap '_forge_on_err $? "$LINENO" "$BASH_COMMAND"' ERR
    trap '_forge_end_log $?' EXIT
}

forge_pip() {
    local pip="$1"; shift
    if [[ -z "$FORGE_LOG" ]]; then
        "$pip" --quiet "$@"
        return
    fi
    echo "\$ pip $*" >> "$FORGE_LOG"
    local rc=0
    "$pip" "$@" >> "$FORGE_LOG" 2>&1 || rc=$?
    if (( rc != 0 )); then
        {
            echo "── pip 失敗（exit $rc），輸出最後 20 行 ──"
            tail -n 20 "$FORGE_LOG"
            echo "──────────────────────────────────────"
        } >&4
        _FORGE_FAILED_CMD="forge_pip $*"
    fi
    return "$rc"
}

_forge_rotate_logs() {
    local dir="$1" prefix="$2" old
    ls -1t "$dir/$prefix"-*.log 2>/dev/null | tail -n +"$((FORGE_LOG_KEEP + 1))" \
        | while IFS= read -r old; do rm -f -- "$old"; done || true
}

_forge_on_err() {
    local rc="$1" line="$2" cmd="$3"
    (( BASH_SUBSHELL == 0 )) || return 0         # 子 shell 內的失敗由外層判斷
    if [[ "$cmd" == return* && -n "${_FORGE_FAILED_CMD:-}" ]]; then
        cmd="$_FORGE_FAILED_CMD"
    fi
    _FORGE_FAILED_CMD=""
    echo -e "\033[0;31m[ERROR]\033[0m 失敗（exit $rc）：${BASH_SOURCE[1]:-$0}:$line"
    echo "        指令：$cmd"
    local i
    for (( i = 1; i < ${#FUNCNAME[@]}; i++ )); do
        [[ "${FUNCNAME[$i]}" == main ]] && break
        echo "        呼叫：${FUNCNAME[$i]}  (${BASH_SOURCE[$((i + 1))]:-?}:${BASH_LINENO[$i]})"
    done
}

_forge_end_log() {
    local rc="$1"
    trap - ERR EXIT
    set +E
    echo
    if (( rc == 0 )); then
        echo -e "\033[0;32m[INFO]\033[0m  日誌：$FORGE_LOG"
    else
        echo -e "\033[0;31m[ERROR]\033[0m 執行失敗（exit $rc），完整日誌：$FORGE_LOG"
    fi
    exec 1>&3 2>&4                               # 關閉 tee 的輸入，等待寫完
    wait "$_FORGE_TEE_PID" 2>/dev/null || true
    echo "# 結束：$(date '+%Y-%m-%d %H:%M:%S %z')  exit=$rc" >> "$FORGE_LOG"
    sed -i 's/\x1b\[[0-9;]*m//g' "$FORGE_LOG" 2>/dev/null || true   # 日誌去除顏色碼
    return "$rc"
}
