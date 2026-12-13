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
                                   ├── src/        ← rsync 複製 server/（含 forge_paths.py）
                                   ├── conf/       ← 由專案 conf/ 複製，不覆蓋
                                   ├── .env        ← 600 權限，不進 git
                                   └── .forge-install ← 安裝標記（CONF_DIR／DATA_DIR／LOG_DIR）

資料目錄（持久化）                 日誌目錄
/var/lib/<name>/                   /var/log/<name>/
├── db/
└── …（由專案 data/ 複製，不覆蓋）
```

**api 類型核心原則：**
- 安裝時 rsync `server/` → `/opt/<name>/src/`；`pip install -e` 只可指向**安裝副本**，不可指向開發目錄
- systemd `WorkingDirectory=/opt/<name>`（非開發目錄）
- systemd `Environment=PYTHONPATH=/opt/<name>/src`（spawn worker 繼承此變數）
- 更新時 `rsync --delete`，排除 `__pycache__/`、`tests/`、`.env`
- `.env` 只存在於安裝目錄，600 權限，不進 git
- 解除安裝（未加 `--purge`）保留 `conf/` 與 `.env`

### gui 類型（使用者桌面應用）

```
開發目錄（git clone）              安裝目錄（實際執行）
~/src/projects/<name>/     →       ~/.local/lib/<name>/
                                   ├── venv/
                                   ├── src/        ← rsync 複製 app/ pkg/ tools/ 與 forge_paths.py
                                   ├── conf/       ← 由專案 conf/ 複製，不覆蓋
                                   ├── data/       ← 由專案 data/ 複製，不覆蓋
                                   ├── logs/       ← 安裝／更新日誌（各保留最新 10 份）
                                   └── .forge-install ← 安裝標記

啟動腳本（由安裝腳本建立）
~/.local/bin/<name 或元件名>       ← PYTHONPATH=src、工作目錄=~/.local/lib/<name>/
```

**gui 類型核心原則：**
- 安裝至使用者目錄（`~/.local/`），**不需要 root**
- 無 systemd service，以啟動腳本直接執行
- 更新時 `rsync --delete` 只作用於 `src/` 內的 app/ pkg/ tools/；`conf/` `data/` 在 `src/` 外，不受影響
- 啟動腳本工作目錄 = 安裝根目錄；開發時工作目錄 = 專案根目錄。兩者下都有 `conf/` `data/`，相對路徑一致

---

## 二、必備檔案清單

### 檔案分類（forge check／forge migrate 依據）

| 分類 | 說明 | forge new | migrate 缺少時 | `--update-*`／`--clean` |
|---|---|---|---|---|
| **管理檔** | forge 維護，專案不可手改 | 建立 | 建立 | 覆蓋 |
| **種子檔** | 初始版本由 forge 提供，之後歸專案所有 | 建立 | 建立 | **不覆蓋** |
| **骨架檔** | 只在建立新專案時產生 | 建立 | 不建立 | 不覆蓋 |

- 管理檔：`scripts/*.sh`、`forge_paths.py`（api 為 `server/forge_paths.py`）、`docs/forge-spec.md`、
  `docs/forge使用說明.md`
- 種子檔：`CLAUDE.md`（**AI 守則**，以 `@docs/CLAUDE.md` 匯入專案說明）、
  `docs/CLAUDE.md`（**專案 AI 協作說明，由專案自行維護**）、
  `docs/TODO.md`（待辦事項）
  - `CLAUDE.md` 內 `<!-- forge:begin -->`～`<!-- forge:end -->` 為 forge 管理區塊：`--update-docs`／`--clean`
    只更新此區塊（沒有區塊時補上），區塊外保留
  - 根目錄已有 `CLAUDE.md` 的專案，區塊外不覆蓋；守則與 `@docs/CLAUDE.md` 須自行加入
- 骨架檔：`app/`、`server/`、`client/`、`tests/`、根目錄 `pyproject.toml`、`README.md`、`.env.example`、
  `.gitignore`、`docs/PLAN.md`、`docs/quickstart.md`、`docs/deployment.md`
- `forge check` 檢查管理檔與種子檔，並檢查每個安裝單位的 `pyproject.toml` 存在且相依已鎖定（見第三節「相依管理」）；
  模式 B 不需要 `app/main.py`
- `forge migrate` 不刪除專案檔案；唯一例外是舊版模式 B 的 `app/<元件>/pyproject.toml`：相依併入根目錄後逐一確認刪除
  （`--yes` 自動刪除）。舊版 forge 遺留檔（如 `docs/使用說明.md`）只提示

以下目錄樹為 `forge new` 產生的完整結構（含骨架檔）。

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
│   ├── forge_paths.py       # 管理檔：conf/ data/ log 路徑查找
│   └── pyproject.toml
├── client/
│   ├── <name>_client/
│   │   ├── __init__.py
│   │   └── cli.py           # Click CLI
│   └── pyproject.toml
├── conf/                    # 設定檔（選用；安裝至 /opt/<name>/conf，不覆蓋）
├── data/                    # 初始資料（選用；安裝至 /var/lib/<name>，不覆蓋）
├── scripts/
│   ├── _forge_log.sh        # 管理檔：安裝過程日誌函式庫
│   ├── install-server.sh    # 必備
│   ├── update-server.sh     # 必備
│   ├── uninstall-server.sh  # 必備
│   ├── install-client.sh    # 必備
│   ├── update-client.sh     # 必備
│   ├── dev-start.sh         # 必備
│   ├── smoke-test.sh        # 必備
│   ├── pack.sh              # 必備（打包 tar.gz）
│   ├── remote_deploy.sh     # 必備（上傳並安裝至遠端主機）
│   ├── remote_update.sh     # 必備（上傳並更新遠端主機）
│   └── remote_undeploy.sh   # 必備（移除遠端主機部署）
├── tests/
│   ├── unit/.gitkeep
│   ├── integration/.gitkeep
│   └── e2e/.gitkeep
├── docs/
│   ├── quickstart.md        # 必備
│   ├── deployment.md        # 必備
│   ├── PLAN.md              # 必備
│   └── TODO.md              # 待辦事項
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
├── pyproject.toml               # 專案唯一的相依宣告（forge deps 鎖定）
└── requirements.txt             # 與 pyproject.toml 相依相同（forge deps 產生）
```

**模式 B（多元件子目錄）**
```
<name>/
├── app/                         # 應用程式目錄（依子目錄自動判斷類型）
│   ├── <gui_client>/            # 有 __init__.py + __main__.py → python -m app.<gui_client>
│   │   ├── __init__.py
│   │   ├── __main__.py
│   │   └── main.py
│   └── <service>/               # 只有 main.py → python app/<service>/main.py
│       └── main.py
├── pkg/                         # 自訂套件（選用）
│   └── <pkg_name>/
│       ├── <pkg_name>/
│       └── pyproject.toml
├── conf/                        # 設定檔（選用；安裝時複製，不覆蓋）
│   └── <component>.json
├── data/                        # 初始資料（選用；安裝時複製，不覆蓋）
├── forge_paths.py               # 管理檔：conf/ data/ 路徑查找
├── pyproject.toml               # 專案唯一的相依宣告（全部元件共用，forge deps 鎖定）
├── requirements.txt             # 與 pyproject.toml 相依相同（forge deps 產生）
├── scripts/
│   ├── _forge_lib.sh            # 管理檔：共用函式庫
│   ├── _forge_log.sh            # 管理檔：安裝過程日誌函式庫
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
│   ├── PLAN.md                  # 必備
│   └── TODO.md                  # 待辦事項
├── .gitignore
└── README.md
```

> 注意：一個 gui 專案只有根目錄一個 `pyproject.toml`；`app/<元件>/` 不可再放 `pyproject.toml`（forge 0.3.0 起）。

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

元件 = 含 `main.py` 或 `__main__.py` 的子目錄；其餘為純元件庫（如 UI 元件庫），不產生啟動腳本。
啟動命令**只依目錄結構決定**（不使用 `[project.scripts]` entry point，開發與安裝行為一致）：

| 子目錄特徵 | 啟動命令 |
|------------|---------|
| 有 `__init__.py` 且有 `__main__.py` | `python -m app.<component>`（元件內可用 relative import） |
| 其他（有 `main.py`） | `python app/<component>/main.py` |
| 無 `main.py` 且無 `__main__.py` | 純元件庫，略過 |

> `__main__.py` 須以 relative import 載入元件（`from .main import main`）；
> 不可寫成 `from <component>.main import main`，`app/` 不在 `sys.path` 上。

```
app/
├── gui_client/          ← __init__.py + __main__.py → python -m app.gui_client
│   ├── __init__.py
│   ├── __main__.py
│   └── main.py
├── trading_service/     ← 只有 main.py → python app/trading_service/main.py
│   └── main.py
└── plugins/             ← 兩者皆無 → 略過，不產生啟動腳本
    └── base.py
```

#### 模式判斷邏輯（`_forge_lib.sh`，install／update／uninstall／smoke-test／dev-start 共用）

```
forge_layout:      app/main.py 存在 → A，否則 → B
forge_components:  app/*/ 中含 main.py 或 __main__.py 者
forge_launch_cmd:  __init__.py + __main__.py → python -m app[.<元件>]；否則 → python <main.py>
forge_install_project_deps：pip install -e src/（根目錄 pyproject.toml，兩種模式共用）

模式 A → 一個啟動腳本，名稱 = $APP
模式 B → 每個元件一個啟動腳本，名稱 = 元件名

所有啟動腳本：export PYTHONPATH=<LIB_DIR>/src（不繼承呼叫端）；cd <LIB_DIR>；exec <啟動命令> "$@"
```

#### 啟動腳本歸屬（`_forge_lib.sh`：`forge_file_owner`）

`~/.local/bin` 由多個專案（及同專案的不同安裝位置）共用，啟動腳本名稱可能重複，因此只依名稱判斷會覆蓋或誤刪他人的檔案。forge 以「歸屬」管理啟動腳本與 `.desktop` 捷徑：

- 啟動腳本內含 `# forge-owner: <LIB_DIR>`；`.desktop` 內含 `X-Forge-Owner=<LIB_DIR>`（以安裝目錄而非專案名稱識別）
- `.forge-install` 記錄 `BIN_DIR`、`LAUNCHERS`（實際產生的啟動腳本）、`DESKTOP`（實際建立的捷徑）

| 目標檔案狀態 | 判斷 | 建立／覆蓋 | 刪除 |
|---|---|---|---|
| 不存在 | `none` | 建立 | — |
| 標記 = 本安裝 `LIB_DIR` | `self` | 覆蓋 | 刪除 |
| 無標記，但內容含 `cd "<LIB_DIR>"` 或 `<LIB_DIR>/src/`（0.3.6 以前產生） | `self` | 覆蓋（補上標記） | 刪除 |
| 標記 = 其他 `LIB_DIR` | `other` | **略過並警告** | **略過並警告** |
| 無標記且內容與本安裝無關（舊版其他安裝、手寫腳本） | `unknown` | **略過並警告** | **略過並警告** |

- 被佔用而略過的名稱不列入 `LAUNCHERS`，安裝結束時彙總警告；確認不再需要後手動刪除該檔案，再重跑 `update-app.sh`
- install／update 時，舊標記 `LAUNCHERS` 有、這次未產生的名稱（元件已刪除或改名），屬於本安裝者一併移除（含其 `.desktop`）

> forge 判斷專案類型：有 `server/app/main.py` → api；有 `app/` → gui；兩者皆無 → 報錯（不猜測），可用 `--type` 指定。

### 相依管理（一個安裝單位一個 pyproject.toml）

| 類型 | 安裝單位 | pyproject.toml | 開發用虛擬環境（預設） |
|---|---|---|---|
| gui（模式 A／B） | 整個專案 | 根目錄 | `.venv/` |
| api | server、client 各一（安裝於不同主機） | `server/`、`client/` | `server/.venv/`、`client/.venv/` |

- `dependencies` 由 `forge deps` 以 `pip freeze` 產生，版本一律 `==` 鎖定（含間接相依），
  同一份結果寫入同目錄的 `requirements.txt`；兩者請勿手改
- 排除項目：專案內任何 `pyproject.toml` 的套件名稱（`pkg/` 本地套件、元件）、`-e` 安裝、
  直接參照（`name @ git+…`、`file://`）、`pip`／`setuptools`／`wheel`
- `pkg/` 本地套件不列入相依，照「pkg/ 安裝順序」另行安裝（含 `.forge-extras`）
- gui 根目錄 `pyproject.toml` 只宣告相依、不打包程式碼（`[tool.setuptools] packages = []`），程式以 `PYTHONPATH=src` 執行
- 新增或升級第三方套件：在開發 venv 內 `pip install …` 後執行 `forge deps`

`forge deps` 流程：
1. 找開發用虛擬環境；找不到時詢問：協助建立預設 `.venv`（並安裝 `pkg/`）、輸入既有虛擬環境路徑、或取消
   （`--venv <路徑>` 直接指定；`--yes` 直接建立）
2. 補裝虛擬環境缺少的 `pkg/` 本地套件（`-e`，含 `.forge-extras`），再把 `pyproject.toml` 中未鎖版本（非 `==`）的宣告
   安裝進虛擬環境，確保 freeze 結果完整（含 `pkg/` 的間接相依）；開發用 `.venv` 也因此保持可執行
3. `pip freeze`、排除上述項目、依名稱排序後寫入 `pyproject.toml` 與 `requirements.txt`
4. `--dry-run`：只列出新增／變更／移除，不寫檔

### pkg/ 安裝順序（拓撲排序）

`install-app.sh` 自動掃描 `pkg/*/pyproject.toml`，讀取 `[project].dependencies` 欄位，以拓撲排序推斷安裝順序：

1. 掃描所有 `pkg/` 子目錄，讀取各套件的 `dependencies`
2. 建立有向圖：被依賴者先安裝
3. 以拓撲排序輸出安裝序列
4. 依序執行 `pip install -e pkg/<name>/`

無相依關係的套件可並排，有相依的必須先安裝被依賴者。

### conf/ 安裝規則

- 專案的**所有設定檔**放在根目錄 `conf/`（不放在 app/ 子目錄、不放在根目錄散檔）
- gui：安裝至 `<LIB_DIR>/conf/`；api：安裝至 `/opt/<name>/conf/`
- install 與 update 都只複製**目的端不存在**的檔案；既有檔案（使用者已修改的設定）一律保留
- 設定檔新增欄位時，程式須對缺少的欄位使用預設值（舊安裝的設定檔不會被覆蓋）
- 含機器專屬內容（金鑰路徑、帳號）的設定：git 只放 `*.example`，實際檔案列入 `.gitignore`

### data/ 安裝規則

- 只放**初始資料（seed）**；執行時產生的資料庫、狀態檔、日誌寫入 `data_dir()` 或 `log_dir()`，不寫回 `src/`
- gui：安裝至 `<LIB_DIR>/data/`；api：安裝至 `/var/lib/<name>/`
- 與 conf/ 相同：**不覆蓋**既有資料

### 程式定位 conf/ data/（forge_paths.py）

程式一律透過 `forge_paths` 取得路徑，**不可**以 `__file__` 推算或硬編碼：

```python
from forge_paths import conf_path, data_path
cfg = conf_path("engine_service.json")
```

`forge_paths.py` 由所在目錄往上尋找標記檔：

| 環境 | 標記 | `conf_dir()` | `data_dir()` |
|---|---|---|---|
| 安裝 | `.forge-install`（install／update 腳本寫入 LIB_DIR） | 標記內 `CONF_DIR`，預設 `<LIB_DIR>/conf` | 標記內 `DATA_DIR`，預設 `<LIB_DIR>/data` |
| 開發 | `.forge-version`（專案根目錄） | `<專案>/conf` | `<專案>/data` |

- `src/` 內不可有 `.forge-version`（否則安裝版會被誤判為開發版；smoke-test 會檢查）
- 啟動腳本與 dev-start 都設定 `PYTHONPATH`，使 `import forge_paths` 在任何元件中皆可用

---

## 四、腳本設計規範

### 共通：不繼承呼叫端的 PYTHONPATH
- 所有會執行 pip／python 的腳本（gui 由 `_forge_lib.sh` 統一處理；api 各腳本開頭）一律 `unset PYTHONPATH`，
  需要時再明確設定（dev-start：`PYTHONPATH=專案根目錄`）
- `forge deps` 執行 pip／python 時同樣移除 `PYTHONPATH`
- 原因：從 IDE 或其他虛擬環境的終端機執行時，`PYTHONPATH` 可能指向別的 site-packages，
  pip 會把同版本套件誤判為「已安裝」而略過（安裝後執行才 `ModuleNotFoundError`），
  smoke-test 的 import 也可能誤用外部套件而假性通過
- 安裝版啟動腳本（`~/.local/bin/<名稱>`）同樣只設定 `PYTHONPATH=<LIB_DIR>/src`，**不接上**呼叫端的值：
  各 forge gui 專案的頂層套件都叫 `app`，若繼承另一個專案的 `src`（例如從另一個 forge app 開出的終端機），
  `import app` 會指向該專案而出現 `No module named app.<元件>`
- gui 專案的 `app/` 須有 `__init__.py`（一般套件）；缺少時為命名空間套件，會被 `sys.path` 上任一個一般套件 `app` 遮蔽（`forge check` 會警告）

### 共通：安裝過程日誌
- 共用函式庫 `scripts/_forge_log.sh`（管理檔，gui 由 `_forge_lib.sh` 載入；api 各腳本直接 source）
- 安裝／更新腳本一開始呼叫 `forge_start_log <日誌目錄> <前綴> "$@"`：之後所有輸出（stdout + stderr）
  同時顯示並寫入 `<日誌目錄>/<前綴>-YYYYmmdd-HHMMSS.log`，同前綴只保留最新 10 份（`FORGE_LOG_KEEP` 可調）
- 日誌開頭記錄時間、指令與引數、主機、使用者、bash／python3、PATH；結尾記錄 exit code；顏色碼會移除
- 失敗時（`ERR` trap）記錄出錯的檔案、行號、指令與函式呼叫堆疊；結束時畫面顯示日誌路徑
- pip 一律經 `forge_pip <pip> <引數…>`：完整輸出只寫日誌（保留「Requirement already satisfied … in <路徑>」等判斷依據），
  畫面保持精簡，失敗時畫面顯示最後 20 行；未啟用日誌的腳本（dev-start）等同 `pip --quiet`

| 腳本 | 日誌目錄 | 前綴 |
|------|---------|------|
| gui `install-app.sh`／`update-app.sh` | `<install-base>/<name>/logs/` | `install`／`update` |
| api `install-server.sh`／`update-server.sh` | `{{log_dir}}`（與服務日誌同目錄） | `install`／`update` |
| api `install-client.sh`／`update-client.sh` | `~/.local/lib/<name>-client/logs/` | `install`／`update` |
| `remote_deploy.sh`／`remote_update.sh`／`remote_undeploy.sh` | 本機專案 `logs/`（自帶 `.gitignore`，不推送至遠端） | `remote-deploy`／`remote-update`／`remote-undeploy` |

- 遠端部署時，遠端安裝腳本另在遠端安裝目錄留存自己的日誌，其路徑會出現在本機日誌末尾
- 不記錄日誌：`dev-start.sh`、`smoke-test.sh`、`pack.sh`、解除安裝腳本（`--purge` 會刪除日誌目錄）

### install-server.sh 必備行為
1. 檢查 root 權限（`$EUID -ne 0`）
2. 檢查 Python 版本 >= 3.11
3. 建立系統使用者（`useradd --system --no-create-home`）
4. 建立目錄：`/opt/<name>/`、`/var/lib/<name>/db/`、`/var/log/<name>/`
5. `rsync` 複製 `server/` → `/opt/<name>/src/`（排除 `__pycache__`、`tests/`）
6. `conf/` → `/opt/<name>/conf/`、`data/` → `/var/lib/<name>/`（不覆蓋），寫入 `/opt/<name>/.forge-install`
7. 建立 `/opt/<name>/.env`（從 `.env.example`，600 權限）
8. 建立 `/opt/<name>/venv/`，安裝依賴（`pip install -e /opt/<name>/src`）
9. 在 `src/` 內執行 `alembic upgrade head`，`db/` 擁有者設回服務使用者
10. 寫入 `/etc/systemd/system/<name>.service`
11. `systemctl enable && restart`，確認服務啟動

### update-server.sh 必備行為
1. 檢查 root 權限
2. `rsync --delete` 同步原始碼（排除同上）
3. `conf/` `data/` 只補新增檔案，更新 `.forge-install`
4. `pip install --upgrade -e /opt/<name>/src`
5. 在 `src/` 內執行 `alembic upgrade head`，`db/` 擁有者設回服務使用者
6. `systemctl restart`，確認服務啟動

### uninstall-server.sh 必備行為
1. 停止並停用 systemd 服務
2. 移除 `/etc/systemd/system/<name>.service`
3. 移除 `/opt/<name>/src`、`venv`、`.forge-install`，**保留** `conf/` 與 `.env`
4. `--purge` 模式：移除整個 `/opt/<name>/`、`/var/lib/<name>/`、`/var/log/<name>/`、系統使用者

### install-client.sh／update-client.sh 必備行為
1. rsync `client/` → `~/.local/lib/<name>-client/src/`，再從該副本 `pip install`（不指向開發目錄）
2. 建立 `~/.local/bin/<name>` 包裝腳本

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

### gui 類型腳本規範

共用邏輯集中於 `scripts/_forge_lib.sh`，日誌邏輯於 `scripts/_forge_log.sh`（管理檔，專案不可手改；專案特例須回饋到 forge 模板）。

#### install-app.sh 必備行為
1. **不需要** root 權限（預設安裝至 `~/.local/lib/<name>/`，可用 `--install-base` 指定）
2. 檢查 Python 版本 >= `{{python_min}}`
3. 建立 `<LIB_DIR>/venv/`
4. rsync 複製 `app/` `pkg/` `tools/` 與根目錄 `forge_paths.py`、`pyproject.toml` 至 `<LIB_DIR>/src/`
5. 若有 `pkg/`：依拓撲排序安裝（`pip install -e src/pkg/<pkg>`）
6. `conf/` → `<LIB_DIR>/conf/`、`data/` → `<LIB_DIR>/data/`，**不覆蓋**既有檔案
7. `pip install -e src/`（根目錄 `pyproject.toml` 的鎖定相依），再依佈局模式產生啟動腳本（見第三節「模式判斷邏輯」）
8. 產生／覆蓋啟動腳本前做歸屬檢查：不屬於本安裝者略過並警告；舊標記中已不再產生的本安裝啟動腳本移除（見「啟動腳本歸屬」）
9. （可選）`--desktop`：在 `~/.local/share/applications/` 建立 `.desktop` 檔（同樣做歸屬檢查，寫入 `X-Forge-Owner`）
10. 最後寫入 `.forge-config`（路徑記錄）與 `<LIB_DIR>/.forge-install`（安裝標記，含 `BIN_DIR`、`LAUNCHERS`、`DESKTOP`）

#### update-app.sh 必備行為
1. 確認已安裝（venv 存在）；路徑由 `.forge-config` 自動讀取
2. `rsync --delete` 同步 `src/` 內的 app/ pkg/ tools/。會刪除檔案時先列出清單：終端機輸入 `y` 才繼續，
   沒有終端機則中止且不更動任何檔案；`--yes` 略過確認（`remote_update.sh --yes` 會傳給遠端）。同名檔案仍會覆蓋
   - `--gui`：改以 zenity 視窗確認（供圖形介面呼叫）；取消或關閉視窗即中止。
     zenity 為選用相依，沒有 zenity 或圖形環境時照終端機規則處理
3. 依拓撲排序重新安裝 `pkg/`
4. `conf/` `data/` 只複製**新增的**檔案，不覆蓋既有設定
5. 重建全部啟動腳本（含新增元件，做歸屬檢查）；已刪除元件的本安裝啟動腳本與 `.desktop` 一併移除
6. 更新 `.forge-install`（`DESKTOP` 沿用安裝時的記錄，扣除已移除者）

#### uninstall-app.sh 必備行為
1. 依 `.forge-install` 的 `LAUNCHERS` 移除啟動腳本；舊版標記無此欄位時，依 `src/app/` 推算（模式 A：`$APP`；模式 B：各元件）
2. 依 `DESKTOP` 移除 `.desktop` 捷徑（不需旗標）；`--desktop`：另依啟動腳本名稱移除（相容舊版安裝）
3. 每個檔案都做歸屬檢查，只刪除屬於本安裝者；其他安裝的同名檔案略過並警告
4. 未加 `--purge`：保留 `<LIB_DIR>`（含 venv、conf/、data/）
5. `--purge`：移除 `<LIB_DIR>`、`.forge-config` 與 `~/.config/<name>/`

#### dev-start.sh 必備行為
1. **不安裝**，直接在專案目錄執行；首次自動建立 `.venv/` 並安裝 pkg/ 與根目錄 `pyproject.toml` 的相依
2. `PYTHONPATH=專案根目錄`、工作目錄 = 專案根目錄
3. 模式 A：直接啟動；模式 B：`bash scripts/dev-start.sh <元件> [引數…]`，未指定時列出可用元件
4. 啟動命令與安裝版相同規則（`__init__.py` + `__main__.py` → `-m`；否則 `main.py`）

#### smoke-test.sh 必備行為
1. 確認安裝目錄、venv、src 存在
2. 確認 `.forge-install`、`src/forge_paths.py` 存在，且 `src/` 內無 `.forge-version`
3. 依與 install 相同的元件判斷，確認每個啟動腳本存在、可執行且屬於本安裝（被其他安裝佔用列為失敗；純元件庫不檢查）；`.forge-install` 須含 `LAUNCHERS`
4. `pkg/` 套件逐一 import
5. 以安裝環境執行 `forge_paths`，確認定位為 `install <LIB_DIR>/conf`
6. 回傳 exit code 0（成功）或 1（失敗），可供 CI 使用

#### pack.sh 必備行為
1. 打包 app/ pkg/ tools/ scripts/ conf/ data/ 與 `forge_paths.py`、`pyproject.toml`、`requirements.txt`（存在者）
2. 排除 `__pycache__/`、`venv/`、`.git/`、`*.egg-info`
3. 輸出至 `dist/<name>-<version>.tar.gz`，解壓後為 `<name>-<version>/` 目錄，可直接執行 `scripts/install-app.sh`

#### remote_deploy.sh 必備行為
1. 接受 `<user@host>` 作為必要引數
2. rsync 推送專案（排除 `.git/`、`venv/`、`.venv/`、`dist/`、`build/`、`tests/`）至遠端暫存目錄
3. `ssh` 遠端執行 `install-app.sh`（路徑記錄於遠端 `.forge-config`）
4. 清理遠端暫存目錄

支援選項：`--install-base <dir>`、`--bin-dir <dir>`、`--remote-tmp <dir>`、`--ssh-opts "<opts>"`

#### remote_update.sh 必備行為
1. 接受 `<user@host>` 作為必要引數
2. rsync 推送最新專案至遠端暫存目錄，執行 `update-app.sh`
3. 路徑自動從遠端 `.forge-config` 讀取，**無需重複傳路徑引數**
4. 清理遠端暫存目錄

#### remote_undeploy.sh 必備行為
1. 接受 `<user@host>` 作為必要引數
2. `ssh` 遠端移除啟動腳本（依遠端 `.forge-install` 的 `LAUNCHERS`／`DESKTOP`，只移除屬於該安裝者；舊版標記退回 `$APP`）與安裝目錄
3. `--remove-config`：同時移除遠端 `~/.config/<name>/`

---

## 五、模板變數

> `docs/forge-spec.md` 與 `docs/forge使用說明.md` 不做變數替換（表格內的 `{{name}}` 為說明文字）。

| 變數 | 說明 | 範例 |
|------|------|------|
| `{{name}}` | 小寫名稱 | `myapp` |
| `{{Name}}` | 首字大寫 | `Myapp` |
| `{{NAME}}` | 全大寫 | `MYAPP` |
| `{{install_dir}}` | 安裝目錄 | `/opt/myapp` |
| `{{data_dir}}` | 資料目錄 | `/var/lib/myapp` |
| `{{log_dir}}` | 日誌目錄 | `/var/log/myapp` |
| `{{service_user}}` | systemd 使用者 | `myapp` |
| `{{default_port}}` | 預設 port | `8000` |
| `{{python_min}}` | 最低 Python 版本 | `3.11` |

---

## 六、Forge Lifecycle（開發生命週期）

Forge 規範的第二個核心是**自動化腳本行程**（Forge Lifecycle），定義從開發到部署的完整三站式工作流程。每個站點對應一組腳本，各站完成後才進入下一站。

### Station 1 — 開發（Dev）

在本機專案原始碼目錄中直接執行，不需要安裝：

```bash
bash scripts/dev-start.sh            # 模式 A
bash scripts/dev-start.sh <元件>     # 模式 B（不帶元件時列出可用元件）
```

特性：
- 直接使用原始碼目錄；首次自動建立 `.venv/`
- 修改即時生效，適合功能開發與快速驗證
- `forge_paths` 定位到專案根目錄的 `conf/` `data/`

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

`--install-base`、`--bin-dir` 僅適用 gui；api 安裝路徑固定，傳入時警告並略過。api 移除資料用 `remote_undeploy.sh --purge`。

遠端執行失敗時，暫存目錄保留在遠端供檢查；例外是 gui `remote_update.sh`，失敗也會清除。

流程說明：
1. `remote_deploy.sh`：rsync 推送原始碼 → `ssh` 遠端執行 `install-app.sh` → 清理暫存
2. `remote_update.sh`：rsync 推送更新 → `ssh` 遠端執行 `update-app.sh` → 清理暫存；**首次部署後路徑自動記錄於遠端 `.forge-config`，後續無需再傳路徑引數**
3. `remote_undeploy.sh`：gui 以 `ssh` 直接停止服務、移除啟動腳本與安裝目錄（不執行 `uninstall-app.sh`）；
   api 推送 `scripts/` 至暫存目錄 → 遠端 `sudo` 執行 `uninstall-server.sh` → 清理暫存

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

在目標專案根目錄執行，輸出缺少的管理檔與種子檔（骨架檔不檢查），不符合時 exit code 1：

```bash
# 自動偵測（server/app/main.py → api；app/ → gui 並判斷模式 A／B）
forge check

# 指定類型
forge check --type gui
```

輸出範例：
```
檢查專案：/home/user/myapp  [類型：gui／模式 B]

缺少以下 2 個 forge 管理檔案：

  [scripts]
    ✗ scripts/smoke-test.sh
  [root]
    ✗ forge_paths.py
```

---

## 八、api 資料庫遷移（Alembic）

```bash
cd server
.venv/bin/alembic revision --autogenerate -m "描述"   # 新增遷移版本
.venv/bin/alembic upgrade head                        # 套用（安裝／更新腳本自動執行）
.venv/bin/alembic current                             # 目前版本
```

修改 `server/app/models.py` 後須產生新版本，否則安裝腳本套用遷移時不會有變化。
`alembic.ini` 預設資料庫在系統資料目錄，開發時須改用可寫入的路徑。

---

## 九、常見問題

| 類型 | 情境 | 解法 |
|---|---|---|
| 共通 | 安裝成功但 `ModuleNotFoundError` | 日誌搜尋 `Requirement already satisfied` 的路徑；用乾淨終端機重跑更新 |
| 共通 | 安裝／更新失敗 | 日誌搜尋 `[ERROR] 失敗`，下一行是指令，`呼叫：` 是函式呼叫鏈；pip 完整輸出在 `$ pip …` 之後 |
| gui | `app/` 新增元件或 `pkg/` 新增套件後無法使用 | 重跑 `update-app.sh` |
| gui | 程式找不到設定檔 | 改用 `forge_paths.conf_path()`，不以 `__file__` 推算 |
| gui | `conf/` 新增欄位但已安裝的設定沒有 | 程式對缺少的欄位使用預設值 |
| gui | 啟動腳本「不屬於本安裝，未覆蓋」 | 確認 `~/.local/bin` 同名檔來源後刪除或改名，重跑 `update-app.sh` |
| api | 服務無法啟動 | 檢查 `{{install_dir}}/.env`、`{{log_dir}}/{{name}}-error.log`、`journalctl -u {{name}}` |
| api | 遠端部署詢問密碼 | 先 `ssh-copy-id user@host` |

---

## 十、待辦事項

`docs/PLAN.md` 寫目標與階段規劃；`docs/TODO.md` 寫逐項工作與進度（UTF-8）。
清單過長時，把已完成的批次移到 `docs/執行計畫/YYYY-MM-DD_todo-archive.md`。

```markdown
## 批次或分類名稱

- [ ] T1 一行標題
  - 優先：高
  - 檔案：forge/cli.py
  - 修法：……
  - 驗證：……
  - 進度：2026-12-14 ……
```

解析規則（供工具讀寫）：

| 元素 | 規則 |
|---|---|
| 分類 | `## ` 開頭的行 |
| 項目 | 整行符合 `^- \[([ ~x-])\] (T\d+) (.+)$`：狀態、編號、標題 |
| 欄位 | 項目下方縮排兩格的 `  - 名稱：值`；更深的縮排屬於前一欄位。欄位皆選填 |
| 編號 | 全專案（含封存檔）不重用 |

| 狀態 | 意義 | 誰可以標 |
|---|---|---|
| `[ ]` | 待做 | 任何人 |
| `[~]` | 已實作，待驗證 | AI 或使用者 |
| `[x]` | 已確認完成 | 只有使用者（或依使用者明確指示） |
| `[-]` | 不做 | 使用者決定 |

工具修改狀態時只改該項目那一行的方括號，寫入前重新讀檔，其他內容原樣保留。
