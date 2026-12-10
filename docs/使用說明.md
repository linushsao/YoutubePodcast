# Forge 使用說明

Forge 是 Python 專案鷹架產生器，一個指令建立完整的專案骨架，內含部署腳本、文件與標準目錄結構。

---

## 安裝

Forge 使用 `pipx` 安裝，讓 `forge` 指令全域可用且與其他 Python 環境隔離。

```bash
pipx install ~/src/python/projects/forge
```

安裝後即可使用 `forge` 指令：

```bash
forge --help
```

### 更新 forge

修改 forge 原始碼後，需強制重新安裝才會生效：

```bash
pipx install ~/src/python/projects/forge --force
```

> **注意**：`pip install -e .` 只適用於開發測試，不會讓 `forge` 指令全域可用，
> 一般使用請一律用 `pipx`。

---

## 快速範例

### 建立新專案

```bash
forge new myapp
```

等同於：

```bash
forge new myapp --type api --port 8000
```

產生結果：

```
myapp/
├── server/          ← FastAPI 服務
├── client/          ← CLI 客戶端
├── scripts/         ← 安裝 / 更新 / 部署腳本
├── tests/           ← 測試目錄骨架
├── docs/            ← 文件骨架
├── .env.example
├── .gitignore
└── README.md
```

---

## 指令說明

### `forge new`

產生新專案完整骨架。

```bash
forge new <專案名稱> [選項]
```

| 選項 | 說明 | 預設值 |
|------|------|--------|
| `--type` | 專案類型（api / cli / gui / lib） | `api` |
| `--port` | 服務 port | `8000` |
| `--output` | 輸出目錄 | 當前目錄 |

**範例：**

```bash
# 建立預設 api 專案
forge new myapp

# 指定 port
forge new myapp --port 9000

# 輸出到指定目錄
forge new myapp --output ~/projects/
```

---

### `forge check`

在現有專案目錄中，檢查是否符合規範（腳本、文件、目錄是否齊全）。

```bash
cd myapp
forge check
```

**輸出範例（全部符合）：**

```
檢查專案：/home/user/myapp
✓ 所有必備檔案均存在，符合規範。
```

**輸出範例（有缺少）：**

```
檢查專案：/home/user/myapp

缺少以下 2 個必備項目：

  [scripts]
    ✗ scripts/smoke-test.sh
  [docs]
    ✗ docs/PLAN.md
```

---

### `forge migrate`

將既有專案補齊 Forge 規範缺少的檔案，或強制更新腳本至最新版本。

```bash
forge migrate [目標目錄] [選項]
```

| 引數／選項 | 說明 | 預設值 |
|-----------|------|--------|
| `目標目錄` | 要遷移的專案路徑 | 當前目錄 |
| `--type` | 專案類型（api / gui） | 自動偵測 |
| `--update-scripts` | 強制覆蓋 `scripts/*.sh`（不只補缺少） | 關閉 |
| `--dry-run` | 模擬執行，不寫入任何檔案 | 關閉 |
| `--yes`, `-y` | 全部自動確認，不互動詢問 | 關閉 |

**常用範例：**

```bash
# 在當前目錄補齊缺少的規範檔案
forge migrate

# 指定目標目錄（不需要先 cd 過去）
forge migrate ~/src/python/projects/trading_execu

# 強制更新所有腳本至最新範本版本（覆蓋已存在的 .sh）
forge migrate ~/src/python/projects/trading_execu --update-scripts -y

# 先模擬看看會異動哪些檔案，不實際寫入
forge migrate ~/src/python/projects/trading_execu --update-scripts --dry-run
```

**行為說明：**

- 預設只補「缺少」的必備檔案，已存在的不動
- `--update-scripts` 追加後，`scripts/` 目錄下所有 `.sh` 均會從範本重新渲染並覆蓋
- 覆蓋前會顯示「從模板更新（覆蓋）？[Y/n]」，加 `-y` 自動全部同意

---

## gui 專案 scripts/ 腳本說明

`forge new --type gui` 或 `forge migrate` 在 `scripts/` 目錄下產生五支腳本，
以下說明各腳本的用法與可用參數（以專案名 `myapp` 為例）。

### `install-app.sh` — 安裝

將開發目錄的程式碼複製到安裝目錄，建立 venv 並安裝所有依賴。
**安裝完成後自動將路徑寫入 `.forge-config`，後續腳本無需再傳路徑引數。**

```bash
bash scripts/install-app.sh [--install-base <dir>] [--bin-dir <dir>]
```

**路徑引數（可選）：**

| 引數 | 說明 | 預設值 |
|------|------|--------|
| `--install-base <dir>` | 安裝根目錄 | `~/.local/lib` |
| `--bin-dir <dir>` | 啟動腳本放置目錄 | `~/.local/bin` |

**範例：**

```bash
# 本機測試安裝（預設）
bash scripts/install-app.sh
# → 安裝至 ~/.local/lib/myapp/

# 指定自訂路徑
bash scripts/install-app.sh --install-base /tmp/test
# → 安裝至 /tmp/test/myapp/

# 正式遠端部署
sudo bash scripts/install-app.sh --install-base /opt --bin-dir /usr/local/bin
# → 安裝至 /opt/myapp/，啟動腳本置於 /usr/local/bin/
# → 路徑自動寫入 /opt/myapp/.forge-config
```

**啟動腳本自動偵測邏輯（gui 專案）：**

腳本依 `app/` 目錄結構自動決定啟動方式，開發者只需遵守 Python 慣例即可：

| 條件 | 判定 | 啟動命令 |
|------|------|---------|
| `app/main.py` **不存在** | 模式 B：多元件，掃描 `app/*/` | — |
| `app/main.py` **存在** + `app/__init__.py` **存在** | 模式 A，package 風格 | `python -m app` |
| `app/main.py` **存在** + `app/__init__.py` **不存在** | 模式 A，standalone 風格 | `python app/main.py` |

模式 B 子目錄同理：有 `__init__.py` 用 `python -m app.<元件>`，無則直接執行 `main.py`。

> **規範**：新建 gui 專案預設應建立 `app/__init__.py`，使用 relative import，以 `python -m app` 啟動。

**安裝過程輸出（五個步驟）：**

```
━━ Myapp 安裝開始
[INFO]  來源目錄：/home/user/src/myapp
[INFO]  安裝目的：/home/user/.local/lib/myapp
[INFO]  啟動腳本：/home/user/.local/bin

━━ 1/5  Python 版本檢查
━━ 2/5  建立虛擬環境
━━ 3/5  同步原始碼
━━ 4/5  安裝 pkg/ 套件
━━ 5/5  產生啟動腳本

[INFO]  路徑設定已儲存：/home/user/.local/lib/myapp/.forge-config
[INFO]  ✓ 安裝完成  →  /home/user/.local/lib/myapp
```

---

### `update-app.sh` — 更新

已安裝後，同步最新原始碼並重裝套件（不重建 venv）。

```bash
bash scripts/update-app.sh [--install-base <dir>] [--bin-dir <dir>]
```

路徑由 `.forge-config` 自動讀取，安裝時若用預設路徑則**不需傳入任何引數**。
若安裝時指定過自訂路徑，只在 `.forge-config` 遺失時才需要重新傳入。

---

### `uninstall-app.sh` — 解除安裝

```bash
bash scripts/uninstall-app.sh [--purge] [--install-base <dir>] [--bin-dir <dir>]
```

| 引數 | 說明 |
|------|------|
| （無） | 只移除 `$BIN_DIR/` 下的啟動腳本，保留安裝目錄與 venv |
| `--purge` | 移除啟動腳本，並**刪除整個安裝目錄**（含 venv、`.forge-config`） |
| `--install-base` | 路徑由 `.forge-config` 自動讀取；僅在設定檔遺失時才需傳入 |
| `--bin-dir` | 同上 |

```bash
# 保留 venv，只移除啟動腳本
bash scripts/uninstall-app.sh

# 完整清除（重新安裝前使用）
bash scripts/uninstall-app.sh --purge
```

---

### `remote_deploy.sh` — 遠端首次部署

將本機開發目錄的程式碼推送至遠端主機，並在遠端執行完整安裝，一個指令完成整個流程。
**前提：遠端主機已設定 SSH 免密碼金鑰。**

```bash
bash scripts/remote_deploy.sh <user@host> [選項]
```

| 引數 | 說明 | 預設值 |
|------|------|--------|
| `<user@host>` | SSH 目標（必要） | — |
| `--install-base <dir>` | 遠端安裝根目錄 | `~/.local/lib` |
| `--bin-dir <dir>` | 遠端啟動腳本目錄 | `~/.local/bin` |
| `--remote-tmp <dir>` | 遠端暫存目錄 | `/tmp/myapp-deploy-<PID>` |
| `--ssh-opts "<opts>"` | 額外 ssh/rsync 選項 | — |

**範例：**

```bash
# 部署至遠端（使用預設路徑）
bash scripts/remote_deploy.sh user@192.168.1.100

# 指定安裝路徑（如部署至共用伺服器）
bash scripts/remote_deploy.sh user@192.168.1.100 --install-base /opt --bin-dir /usr/local/bin

# 非預設 SSH port
bash scripts/remote_deploy.sh user@192.168.1.100 --ssh-opts "-p 2222"
```

**執行過程（三個步驟）：**

```
━━ Myapp 遠端首次部署開始
[INFO]  來源目錄：/home/user/src/myapp
[INFO]  目標主機：user@192.168.1.100
[INFO]  遠端暫存：/tmp/myapp-deploy-12345

━━ 1/3  rsync 推送原始碼
━━ 2/3  遠端執行安裝腳本
━━ 3/3  清理遠端暫存目錄

[INFO]  ✓ 遠端部署完成  →  user@192.168.1.100
```

---

### `remote_update.sh` — 遠端增量更新

首次 `remote_deploy.sh` 之後，每次更新只需這一個指令。
遠端的 `.forge-config` 會自動提供安裝路徑，**通常不需傳路徑引數**。

```bash
bash scripts/remote_update.sh <user@host> [選項]
```

| 引數 | 說明 | 預設值 |
|------|------|--------|
| `<user@host>` | SSH 目標（必要） | — |
| `--install-base <dir>` | 僅在遠端 `.forge-config` 遺失時才需傳入 | — |
| `--bin-dir <dir>` | 同上 | — |
| `--remote-tmp <dir>` | 遠端暫存目錄 | `/tmp/myapp-update-<PID>` |
| `--ssh-opts "<opts>"` | 額外 ssh/rsync 選項 | — |

**範例：**

```bash
# 推送最新原始碼並更新遠端
bash scripts/remote_update.sh user@192.168.1.100

# 非預設 SSH port
bash scripts/remote_update.sh user@192.168.1.100 --ssh-opts "-p 2222"
```

---

### `smoke-test.sh` — 冒煙測試

驗證安裝是否完整，**不啟動任何 service**。

```bash
bash scripts/smoke-test.sh [--install-base <dir>] [--bin-dir <dir>]
```

路徑由 `.forge-config` 自動讀取，通常不需傳入引數。依序驗證四個層次：

1. 安裝目錄、venv、src 目錄是否存在
2. 各子模組啟動腳本是否存在且可執行
3. `pkg/` 套件是否可正常 `import`
4. `app/` 子模組：GUI client 執行 `--help`；service 執行 `import`

**輸出範例：**

```
=== Myapp Smoke Test ===
安裝目錄：/home/user/.local/lib/myapp

[INFO]  安裝目錄檢查
  ✓ lib 目錄存在
  ✓ venv 存在
  ✓ src 目錄存在

[INFO]  啟動腳本檢查
  ✓ 啟動腳本：/home/user/.local/bin/myapp_client

[INFO]  pkg/ 套件 import 驗證
  ✓ import myapp_core

[INFO]  app/ 元件驗證
  ✓ app/myapp_client --help 正常（entry: myapp_client）

=== 測試結果：5 通過 / 0 失敗 ===
```

---

### 路徑設定檔 `.forge-config`

`install-app.sh` 安裝完成後，會自動在安裝目錄下建立 `.forge-config`：

```ini
# Forge 安裝路徑設定（由 install-app.sh 自動產生，請勿手動修改）
INSTALL_BASE=/opt
BIN_DIR=/usr/local/bin
```

**後續的 `update-app.sh`、`uninstall-app.sh`、`smoke-test.sh` 均會自動讀取此檔案**，
因此安裝路徑只需在 `install-app.sh` 指定一次，不必每次重複傳入。

---

### 完整安裝測試流程

```bash
# 1. 完整清除舊安裝
bash scripts/uninstall-app.sh --purge

# 2. 全新安裝（路徑會自動記錄至 .forge-config）
bash scripts/install-app.sh

# 3. 冒煙測試（自動讀取路徑）
bash scripts/smoke-test.sh

# 4. 後續只更新原始碼時（自動讀取路徑）
bash scripts/update-app.sh
```

---

## api 類型完整工作流程

以建立 `todoapi` 專案為例，從零到執行：

### 第一步：產生骨架

```bash
forge new todoapi
cd todoapi
```

### 第二步：設定環境變數

```bash
cp .env.example .env
nano .env   # 填入實際設定
```

### 第三步：本機開發

```bash
bash scripts/dev-start.sh
# 伺服器啟動於 http://localhost:8000
# API 文件：http://localhost:8000/docs
```

### 第四步：安裝到正式環境

```bash
sudo bash scripts/install-server.sh
# 自動完成：建立系統使用者、複製原始碼、建立 venv、執行 DB 遷移、啟動 systemd 服務
```

### 第五步：安裝 CLI 客戶端

```bash
bash scripts/install-client.sh
todoapi ping   # 確認服務正常
```

### 第六步：更新部署

```bash
git pull
sudo bash scripts/update-server.sh
bash scripts/update-client.sh
```

### 第七步：冒煙測試

```bash
bash scripts/smoke-test.sh
```

### 解除安裝

```bash
# 保留資料目錄
sudo bash scripts/uninstall-server.sh

# 完全清除（包含資料庫與日誌）
sudo bash scripts/uninstall-server.sh --purge
```

---

## 部署架構說明

Forge 產生的腳本遵循「開發目錄與安裝目錄分離」原則：

```
開發目錄（git clone）              安裝目錄（實際執行）
~/src/projects/todoapi/    →       /opt/todoapi/
                                   ├── venv/
                                   ├── src/   ← rsync 複製（非 pip install -e）
                                   └── .env   ← 600 權限，不進 git

資料目錄（持久化）                 日誌目錄
/var/lib/todoapi/                  /var/log/todoapi/
└── db/
```

**關鍵設計：**
- 更新時用 `rsync --delete` 同步原始碼，排除 `__pycache__`、`tests/`
- `.env` 只存在於安裝目錄，不進 git
- systemd 服務以獨立系統使用者執行，降低權限風險

---

## 模板變數

Forge 在產生檔案時自動替換以下變數：

| 變數 | 說明 | 範例（專案名 `todoapi`） |
|------|------|-------------------------|
| `youtubepodcast` | 小寫名稱 | `todoapi` |
| `Youtubepodcast` | 首字大寫 | `Todoapi` |
| `YOUTUBEPODCAST` | 全大寫 | `TODOAPI` |
| `/opt/youtubepodcast` | 安裝目錄 | `/opt/todoapi` |
| `/var/lib/youtubepodcast` | 資料目錄 | `/var/lib/todoapi` |
| `/var/log/youtubepodcast` | 日誌目錄 | `/var/log/todoapi` |
| `8000` | 預設 port | `8000` |

---

## 專案命名規則

- 只允許英文字母、數字、底線（`_`）、連字號（`-`）
- 必須以英文字母開頭
- 建議使用小寫

```bash
forge new my-app    # ✓
forge new my_app    # ✓
forge new myapp     # ✓
forge new 123app    # ✗ 錯誤：不可以數字開頭
```
