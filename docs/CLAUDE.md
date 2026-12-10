# Youtubepodcast — AI 協作說明

本文件說明此專案的 Forge 規範，供 AI 助理（Claude 等）理解專案結構與執行方式。

## Forge 規範簡介

**Forge** 是此專案使用的部署規範工具，以 pipx 全域安裝：

```bash
pipx install ~/src/python/projects/forge
```

> ⚠️ 修改 forge 原始碼後，必須 `pipx install ~/src/python/projects/forge --force` 才會生效。

## 專案目錄結構

```
youtubepodcast/
├── app/                     # 應用程式（模式 A：扁平單入口）
│   ├── __init__.py          # 存在 → 以 python -m app 啟動
│   ├── __main__.py          # python -m app 必要入口（from .main import main）
│   ├── main.py              # 程式主進入點
│   └── plugins/             # 純模組目錄（不產生啟動腳本）
├── pkg/                     # 內部 Python 套件（按相依順序安裝）
├── tools/                   # 共用工具模組（rsync 同步，加入 PYTHONPATH）
├── scripts/                 # Forge 規範腳本（不可手動修改，由 forge migrate 管理）
│   ├── _forge_lib.sh        # 共用函式庫
│   ├── dev-start.sh         # Station 1：開發模式啟動腳本
│   ├── install-app.sh       # Station 2：安裝腳本
│   ├── update-app.sh        # Station 2：增量更新腳本
│   ├── uninstall-app.sh     # Station 2：移除腳本
│   ├── smoke-test.sh        # Station 2：安裝驗證腳本
│   ├── pack.sh              # 打包腳本（產出 tar.gz）
│   ├── remote_deploy.sh     # Station 3：遠端首次部署
│   ├── remote_update.sh     # Station 3：遠端增量更新
│   └── remote_undeploy.sh   # Station 3：移除遠端部署
└── docs/                    # 說明文件
```

### app/ 進入點判斷規則

| `app/__init__.py` | 啟動方式 | 備注 |
|-------------------|----------|------|
| **存在** | `python -m app` | 必須同時有 `app/__main__.py` |
| **不存在** | `python app/main.py` | 無需 `__main__.py` |

新專案預設建立 `__init__.py`，使用 relative import（`from .foo import ...`）。

## Forge Lifecycle（開發生命週期）

Forge 規範定義三站式開發流程，各站完成後才進入下一站。

### Station 1 — 開發（Dev）

在本機專案原始碼目錄直接執行，無需安裝：

```bash
bash scripts/dev-start.sh
```

### Station 2 — 本機安裝測試（Local Install）

```bash
# 完整安裝（建立 venv、rsync 原始碼、安裝套件、產生啟動腳本）
bash scripts/install-app.sh [--desktop]

# 驗證安裝完整性
bash scripts/smoke-test.sh

# 增量更新（不重建 venv）
bash scripts/update-app.sh

# 解除安裝
bash scripts/uninstall-app.sh [--purge] [--desktop]
```

**`--desktop` 旗標**：加上後才會在 `~/.local/share/applications/` 建立 `.desktop` 檔（應用程式選單捷徑）。預設安裝**不建立**捷徑。

安裝後的檔案位置：

| 項目 | 路徑 |
|------|------|
| 安裝根目錄 | `~/.local/lib/youtubepodcast/` |
| 原始碼快照 | `~/.local/lib/youtubepodcast/src/` |
| 虛擬環境 | `~/.local/lib/youtubepodcast/venv/` |
| 啟動腳本 | `~/.local/bin/youtubepodcast` |

### Station 3 — 遠端部署（Remote Deploy）

#### 前置條件：SSH 金鑰對（必要條件）

遠端腳本使用 `rsync over SSH` 與 `ssh`，**不支援互動式密碼輸入**，必須先完成免密碼登入設定：

```bash
# 本機產生金鑰（若已有可跳過）
ssh-keygen -t ed25519 -C "deploy key"

# 將公鑰複製到遠端
ssh-copy-id user@remote-host

# 確認可免密碼登入
ssh user@remote-host echo OK
```

#### 遠端部署腳本

```bash
# 首次部署（rsync 推送 → 遠端執行 install-app.sh → 清理暫存）
bash scripts/remote_deploy.sh <user@host> [--install-base <dir>] [--bin-dir <dir>] [--ssh-opts "<opts>"]

# 後續更新（rsync 推送 → 遠端執行 update-app.sh → 清理暫存）
# 首次部署後路徑自動記錄於遠端 .forge-config，無需再傳引數
bash scripts/remote_update.sh <user@host> [--ssh-opts "<opts>"]

# 移除遠端部署
bash scripts/remote_undeploy.sh <user@host> [--ssh-opts "<opts>"]
```

### 打包

```bash
bash scripts/pack.sh [--out-dir <dir>]
```

## Forge 遷移指令

當 forge 模板更新後，同步到本專案：

```bash
# 同步所有 scripts/（強制覆蓋）
forge migrate --update-scripts

# 僅檢查缺少的檔案（不覆蓋）
forge migrate
```

> ⚠️ `scripts/` 下的腳本由 forge 管理，**不應手動修改**。需要客製化邏輯請修改 forge 模板後重新 migrate。

## 常見陷阱

| 情境 | 問題 | 解法 |
|------|------|------|
| 修改 forge 原始碼後測試 | 改動未生效 | `pipx install <forge路徑> --force` |
| `app/` 新增子目錄後 | 沒有啟動腳本 | 重跑 `bash scripts/install-app.sh` |
| `pkg/` 新增套件後 | import 失敗 | 重跑 `bash scripts/update-app.sh` |
| 更改 `tools/` 內容後 | 安裝版本未更新 | 重跑 `bash scripts/update-app.sh` |
| GUI app 在無頭環境測試 | smoke-test 最後一項失敗 | 正常現象，非錯誤 |
| `app/__init__.py` 存在但無 `app/__main__.py` | `No module named app.__main__` | 建立 `app/__main__.py`（`from .main import main`） |
| `app/` 子目錄用相對 import | 以 `python main.py` 啟動會失敗 | 確保 `app/__init__.py` 存在並用 `python -m app` |
