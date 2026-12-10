# Forge 專案規範（forge-spec）

此文件是 Forge 規範的完整說明，供其他對話視窗參考使用。
附上此文件後，可請 AI 依規範審查、補齊或修正任何 Python 專案。

---

## 一、部署架構（三目錄分離）

### api 類型（系統服務，需 root）

```
開發目錄（git clone）              安裝目錄（實際執行）
~/src/projects/<name>/     →       /opt/<name>/
                                   ├── venv/
                                   ├── src/        ← rsync 複製，非 pip install -e
                                   └── .env        ← 600 權限，不進 git

資料目錄（持久化）                 日誌目錄
/var/lib/<name>/                   /var/log/<name>/
└── db/
```

**api 類型核心原則：**
- 安裝時 `cp -r server/ /opt/<name>/src/`，**不使用** `pip install -e`
- systemd `WorkingDirectory=/opt/<name>`（非開發目錄）
- systemd `Environment=PYTHONPATH=/opt/<name>/src`（spawn worker 繼承此變數）
- 更新時 `rsync --delete`，排除 `__pycache__/`、`tests/`、`.env`
- `.env` 只存在於安裝目錄，600 權限，不進 git

### gui 類型（使用者桌面應用）

```
開發目錄（git clone）              安裝目錄（實際執行）
~/src/projects/<name>/     →       ~/.local/lib/<name>/
                                   ├── venv/
                                   └── src/        ← rsync 複製

啟動腳本（由安裝腳本建立）
~/.local/bin/<name>                ← 呼叫 venv/bin/python -m app
```

**gui 類型核心原則：**
- 安裝至使用者目錄（`~/.local/`），**不需要 root**
- 無 systemd service，以啟動腳本直接執行
- 更新時 `rsync --delete`，排除 `__pycache__/`、`venv/`

---

## 二、必備檔案清單

### api 類型

```
<name>/
├── server/
│   ├── app/
│   │   ├── __init__.py
│   │   ├── main.py          # FastAPI 入口
│   │   ├── models.py        # SQLAlchemy 模型
│   │   ├── schemas.py       # Pydantic schema
│   │   ├── database.py      # 懶初始化 async engine
│   │   └── routers/
│   │       └── health.py    # GET /health
│   ├── alembic/
│   │   ├── versions/
│   │   ├── env.py
│   │   └── script.py.mako
│   ├── alembic.ini
│   └── pyproject.toml
├── client/
│   ├── <name>_client/
│   │   ├── __init__.py
│   │   └── cli.py           # Click CLI
│   └── pyproject.toml
├── scripts/
│   ├── install-server.sh    # 必備
│   ├── update-server.sh     # 必備
│   ├── uninstall-server.sh  # 必備
│   ├── install-client.sh    # 必備
│   ├── update-client.sh     # 必備
│   ├── dev-start.sh         # 必備
│   └── smoke-test.sh        # 必備
├── tests/
│   ├── unit/.gitkeep
│   ├── integration/.gitkeep
│   └── e2e/.gitkeep
├── docs/
│   ├── quickstart.md        # 必備
│   ├── deployment.md        # 必備
│   └── PLAN.md              # 必備
├── .env.example
├── .gitignore
└── README.md
```

### gui 類型

**模式 A（扁平單入口）**
```
<name>/
├── app/                         # 單一主程式，入口直接置於 app/
│   ├── __init__.py              # 存在 → python -m app 啟動
│   ├── __main__.py              # python -m app 必要入口（from .main import main）
│   ├── main.py                  # 唯一入口，啟動腳本名 = $APP
│   ├── ...
│   └── plugins/                 # 純模組目錄（不產生啟動腳本）
│       └── ...
```

**模式 B（多元件子目錄）**
```
<name>/
├── app/                         # 應用程式目錄（依子目錄自動判斷類型）
│   ├── <gui_client>/            # 有 pyproject.toml → GUI client
│   │   ├── __init__.py
│   │   ├── main.py
│   │   └── pyproject.toml
│   └── <service>/               # 有 main.py 無 pyproject.toml → service
│       ├── __init__.py
│       └── main.py
├── pkg/                         # 自訂套件（選用）
│   └── <pkg_name>/
│       ├── <pkg_name>/
│       └── pyproject.toml
├── conf/                        # 設定檔範本（選用）
│   └── config.example.toml
├── scripts/
│   ├── install-app.sh           # 必備（安裝到 ~/.local/）
│   ├── update-app.sh            # 必備
│   ├── uninstall-app.sh         # 必備
│   ├── pack.sh                  # 必備（打包成可傳輸壓縮檔）
│   ├── remote_deploy.sh         # 必備（上傳並安裝至遠端主機）
│   ├── remote_update.sh         # 必備（上傳並更新遠端主機）
│   ├── remote_undeploy.sh       # 必備（移除遠端主機部署）
│   ├── smoke-test.sh            # 必備
│   └── dev-start.sh             # 必備
├── tests/
│   └── unit/.gitkeep
├── docs/
│   ├── quickstart.md            # 必備
│   └── PLAN.md                  # 必備
├── .gitignore
└── README.md
```

> 注意：gui 類型不再需要根目錄的 `pyproject.toml`；主專案的 `pyproject.toml` 移入 `app/<gui_client>/` 子目錄。

---

## 三、第一層目錄語意約定（Convention over Configuration）

腳本依**專案根目錄下的第一層子目錄名稱**自動推斷行為，無須硬編碼路徑或名稱。

### 目錄語意定義

| 目錄 | 語意 | 腳本行為 |
|------|------|----------|
| `app/` | 應用程式（可含多個 service 或 GUI client） | 自動偵測子目錄類型，產生對應啟動腳本 |
| `pkg/` | 自訂套件（本專案私用的 Python 套件） | 依拓撲排序安裝到 venv |
| `conf/` | 設定檔範本 | 安裝時複製，不覆蓋既有設定 |
| `data/` | 初始資料（seed data） | 安裝時複製，不覆蓋既有資料 |

### app/ 佈局模式

`app/` 支援兩種互斥的佈局模式，**不可混用**：

#### 模式 A：扁平單入口（`app/main.py` 存在）

適用於只有一個主程式的專案。入口直接放在 `app/`，啟動腳本名稱固定為 `$APP`（專案名稱）。`app/` 下的子目錄視為內部模組，**不產生啟動腳本**。

啟動方式依 `app/__init__.py` 是否存在自動決定：

| `app/__init__.py` | import 風格 | 啟動命令 |
|-------------------|------------|---------|
| **存在** | relative import（`from .foo import ...`） | `python -m app` |
| **不存在** | absolute import（`from foo import ...`） | `python app/main.py` |

```
app/                     ← 有 __init__.py → python -m app
├── __init__.py          ← 決定啟動方式的關鍵檔案
├── __main__.py          ← python -m app 的必要入口（from .main import main）
├── main.py              ← 唯一入口，啟動腳本名 = $APP
├── mainwindow.py
└── plugins/             ← 純模組目錄，不產生啟動腳本
    ├── __init__.py
    └── ...
```

> **規範**：新專案預設應建立 `app/__init__.py`，使用 relative import，以 `python -m app` 啟動。
> 使用 `python -m app` 時，**必須同時存在 `app/__main__.py`**，否則 Python 會報 `No module named app.__main__`。
> `app/__main__.py` 內容固定為：`from .main import main` + `if __name__ == "__main__": main()`。

#### 模式 B：多元件子目錄（`app/main.py` 不存在）

適用於有多個獨立入口的專案。`app/` 下每個**符合條件的子目錄**代表一個可執行元件，子目錄名稱即為啟動腳本名稱。

啟動方式同樣依各子目錄的 `__init__.py` 自動決定：

| 子目錄特徵 | 判定類型 | 啟動命令 |
|------------|----------|---------|
| 有 `__init__.py` | package 風格 | `python -m app.<component>` |
| 無 `__init__.py` | standalone 風格 | `python app/<component>/main.py` |
| 無 `main.py` 且無 `pyproject.toml` | 純模組，略過 | 不產生啟動腳本 |

```
app/
├── gui_client/          ← 有 __init__.py → python -m app.gui_client
│   ├── __init__.py
│   ├── main.py
│   └── pyproject.toml
├── trading_service/     ← 無 __init__.py → python app/trading_service/main.py
│   └── main.py
└── plugins/             ← 兩者皆無 → 略過，不產生啟動腳本
    └── base.py
```

#### 模式判斷邏輯（install-app.sh）

```
if app/main.py 存在
    → 模式 A：產生一個啟動腳本，名稱 = $APP
        if app/__init__.py 存在 → python -m app
        else                    → python app/main.py
else
    → 模式 B：掃描 app/*/，有 main.py 或 pyproject.toml 者才產生
        if <subdir>/__init__.py 存在 → python -m app.<component>
        else                         → python app/<component>/main.py
```

### pkg/ 安裝順序（拓撲排序）

`install-app.sh` 自動掃描 `pkg/*/pyproject.toml`，讀取 `[project].dependencies` 欄位，以拓撲排序推斷安裝順序：

1. 掃描所有 `pkg/` 子目錄，讀取各套件的 `dependencies`
2. 建立有向圖：被依賴者先安裝
3. 以拓撲排序輸出安裝序列
4. 依序執行 `pip install -e pkg/<name>/`

無相依關係的套件可並排，有相依的必須先安裝被依賴者。

### conf/ 安裝規則

- 安裝時複製到 `~/.local/lib/<name>/conf/`（本機）或 `/opt/<name>/conf/`（遠端）
- 若目標已存在同名檔案，**不覆蓋**（保留使用者設定）
- 若目標不存在，複製並建立

### data/ 安裝規則

- 安裝時複製到 `~/.local/lib/<name>/data/`（本機）或 `/var/lib/<name>/`（遠端）
- 與 conf/ 相同：**不覆蓋**既有資料

---

## 四、腳本設計規範

### install-server.sh 必備行為
1. 檢查 root 權限（`$EUID -ne 0`）
2. 檢查 Python 版本 >= 3.11
3. 建立系統使用者（`useradd --system --no-create-home`）
4. 建立目錄：`/opt/<name>/`、`/var/lib/<name>/db/`、`/var/log/<name>/`
5. `rsync` 複製 `server/` → `/opt/<name>/src/`（排除 `__pycache__`、`tests/`）
6. 建立 `/opt/<name>/.env`（從 `.env.example`，600 權限）
7. 建立 `/opt/<name>/venv/`，安裝依賴
8. 執行 `alembic upgrade head`
9. 寫入 `/etc/systemd/system/<name>.service`
10. `systemctl enable && restart`，確認服務啟動

### update-server.sh 必備行為
1. 檢查 root 權限
2. `rsync --delete` 同步原始碼（排除同上）
3. `pip install --upgrade -e`
4. `alembic upgrade head`
5. `systemctl restart`，確認服務啟動

### uninstall-server.sh 必備行為
1. 停止並停用 systemd 服務
2. 移除 `/etc/systemd/system/<name>.service`
3. 移除 `/opt/<name>/`
4. `--purge` 模式：同時移除 `/var/lib/<name>/`、`/var/log/<name>/`、系統使用者

### systemd service 必備設定
```ini
[Service]
WorkingDirectory=/opt/<name>
Environment=PYTHONPATH=/opt/<name>/src
EnvironmentFile=/opt/<name>/.env
ExecStart=/opt/<name>/venv/bin/uvicorn app.main:app --host 0.0.0.0 --port <port>
Restart=on-failure
StandardOutput=append:/var/log/<name>/<name>.log
StandardError=append:/var/log/<name>/<name>-error.log
```

---

## 五、模板變數

| 變數 | 說明 | 範例 |
|------|------|------|
| `youtubepodcast` | 小寫名稱 | `myapp` |
| `Youtubepodcast` | 首字大寫 | `Myapp` |
| `YOUTUBEPODCAST` | 全大寫 | `MYAPP` |
| `/opt/youtubepodcast` | 安裝目錄 | `/opt/myapp` |
| `/var/lib/youtubepodcast` | 資料目錄 | `/var/lib/myapp` |
| `/var/log/youtubepodcast` | 日誌目錄 | `/var/log/myapp` |
| `youtubepodcast` | systemd 使用者 | `myapp` |
| `8000` | 預設 port | `8000` |
| `3.11` | 最低 Python 版本 | `3.11` |

---

## 六、Forge Lifecycle（開發生命週期）

Forge 規範的第二個核心是**自動化腳本行程**（Forge Lifecycle），定義從開發到部署的完整三站式工作流程。每個站點對應一組腳本，各站完成後才進入下一站。

### Station 1 — 開發（Dev）

在本機專案原始碼目錄中直接執行，不需要安裝：

```bash
bash scripts/dev-start.sh
```

特性：
- 直接使用原始碼目錄，無需 venv 或安裝步驟
- 修改即時生效，適合功能開發與快速驗證

---

### Station 2 — 本機安裝測試（Local Install）

模擬正式安裝環境，確認打包、安裝流程與執行正確：

```bash
# 完整安裝（建立 venv、rsync 原始碼、安裝套件、產生啟動腳本）
bash scripts/install-app.sh [--desktop]

# 驗證安裝完整性
bash scripts/smoke-test.sh

# 解除安裝
bash scripts/uninstall-app.sh [--purge] [--desktop]
```

`--desktop` 旗標說明：
- **預設**：不建立 `.desktop` 檔，不出現在應用程式選單
- `--desktop`：在 `~/.local/share/applications/` 建立 `.desktop`，使應用出現在桌面環境選單
- 解除安裝時若有 `--desktop` 才需加此旗標一併移除

---

### Station 3 — 遠端部署（Remote Deploy）

#### 前置條件：SSH 金鑰對（必要條件）

遠端部署腳本使用 `rsync over SSH` 與直接 `ssh` 指令，**不支援互動式密碼輸入**。執行前必須完成金鑰對設定：

**本機（部署端）：**
```bash
# 產生金鑰對（若已有可跳過）
ssh-keygen -t ed25519 -C "deploy key"

# 將公鑰複製到遠端主機
ssh-copy-id user@remote-host
```

**遠端主機（接收端）：**
- 公鑰寫入 `~/.ssh/authorized_keys`
- `~/.ssh/` 權限為 `700`，`authorized_keys` 為 `600`

確認可免密碼登入後，才可執行以下腳本。

#### 遠端部署腳本

```bash
# 首次部署（rsync 推送 → 遠端執行 install-app.sh → 清理暫存）
bash scripts/remote_deploy.sh <user@host> [--install-base <dir>] [--bin-dir <dir>] [--ssh-opts "<opts>"]

# 後續更新（rsync 推送 → 遠端執行 update-app.sh → 清理暫存）
bash scripts/remote_update.sh <user@host> [--ssh-opts "<opts>"]

# 解除遠端部署（移除遠端安裝檔案）
bash scripts/remote_undeploy.sh <user@host> [--ssh-opts "<opts>"]
```

流程說明：
1. `remote_deploy.sh`：rsync 推送原始碼 → `ssh` 遠端執行 `install-app.sh` → 清理暫存
2. `remote_update.sh`：rsync 推送更新 → `ssh` 遠端執行 `update-app.sh` → 清理暫存；**首次部署後路徑自動記錄於遠端 `.forge-config`，後續無需再傳路徑引數**
3. `remote_undeploy.sh`：`ssh` 遠端執行 `uninstall-app.sh` → 清理相關資料

---

### Lifecycle 三站總覽

```
Station 1 Dev
  └─ bash scripts/dev-start.sh

Station 2 Local Install
  ├─ bash scripts/install-app.sh [--desktop]
  ├─ bash scripts/smoke-test.sh
  └─ bash scripts/uninstall-app.sh [--purge] [--desktop]

Station 3 Remote Deploy
  ├─ 前置：SSH 金鑰對建立與授權（必要條件）
  ├─ bash scripts/remote_deploy.sh <user@host>
  ├─ bash scripts/remote_update.sh <user@host>
  └─ bash scripts/remote_undeploy.sh <user@host>
```

---

## 七、forge check 指令

在目標專案根目錄執行，輸出缺少的必備項目：

```bash
# api 類型（自動偵測）
forge check

# 指定類型
forge check --type gui
```

輸出範例：
```
檢查專案：/home/user/myapp  [類型：api]

缺少以下 2 個必備項目：

  [scripts]
    ✗ scripts/smoke-test.sh
  [docs]
    ✗ docs/PLAN.md
```
