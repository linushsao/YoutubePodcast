# Youtubepodcast — GUI 類型專屬說明

本文件為 `docs/CLAUDE.md` 的 gui 類型補充說明，請搭配主文件一起閱讀。

## 專案目錄結構

```
youtubepodcast/
├── app/                     # 應用程式主目錄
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

## app/ 進入點判斷規則

| `app/__init__.py` | 啟動方式 | 備注 |
|-------------------|----------|------|
| **存在** | `python -m app` | 必須同時有 `app/__main__.py` |
| **不存在** | `python app/main.py` | 無需 `__main__.py` |

新專案預設建立 `__init__.py`，使用 relative import（`from .foo import ...`）。

## Station 2 — GUI 安裝指令

```bash
# 完整安裝（支援 --desktop 旗標）
bash scripts/install-app.sh [--desktop]

# 驗證安裝
bash scripts/smoke-test.sh

# 增量更新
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
