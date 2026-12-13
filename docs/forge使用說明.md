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

修改 forge 原始碼後，需**清除建置殘留**再強制重新安裝才會生效：

```bash
cd ~/src/python/projects/forge
rm -rf build forge.egg-info     # 必要：否則可能打包到已刪除或舊版的模板
pipx install --force .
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
├── CLAUDE.md        ← AI 守則（匯入 docs/CLAUDE.md）
├── .env.example
├── .forge-version   ← 規範版本
├── .gitignore
└── README.md
```

gui 專案以 `app/` 取代 `server/`、`client/`，根目錄另有 `forge_paths.py`、`pyproject.toml`。

---

## 指令說明

### `forge new`

產生新專案完整骨架。

```bash
forge new <專案名稱> [選項]
```

| 選項 | 說明 | 預設值 |
|------|------|--------|
| `--type` | 專案類型（api / gui） | `api` |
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

在現有專案目錄中，檢查 forge 管理檔與種子檔是否齊全（骨架檔如 `app/`、`README.md` 不檢查）。
類型自動偵測：`server/app/main.py` → api；`app/` → gui（並判斷模式 A／B）；皆無則報錯。不符合時 exit code 1。

```bash
cd myapp
forge check
```

**輸出範例（全部符合）：**

```
檢查專案：/home/user/myapp  [類型：gui／模式 B]
✓ 所有 forge 管理檔案均存在，符合規範。
```

**輸出範例（有缺少）：**

```
檢查專案：/home/user/myapp  [類型：gui／模式 B]

缺少以下 2 個 forge 管理檔案：

  [scripts]
    ✗ scripts/smoke-test.sh
  [root]
    ✗ forge_paths.py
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
| `--update-scripts` | 以模板覆蓋 `scripts/*.sh` 與 `forge_paths.py` | 關閉 |
| `--update-docs` | 以模板覆蓋 `docs/` 下 forge 管理的規範文件（種子檔不覆蓋） | 關閉 |
| `--clean` | 等於 `--update-scripts` + `--update-docs`；全部更新且無略過時寫入 `.forge-version` | 關閉 |
| `--dry-run` | 模擬執行，不寫入任何檔案 | 關閉 |
| `--yes`, `-y` | 全部自動確認，不互動詢問 | 關閉 |

**常用範例：**

```bash
# 在當前目錄補齊缺少的規範檔案
forge migrate

# 指定目標目錄（不需要先 cd 過去）
forge migrate ~/src/python/projects/myapp

# 強制更新所有腳本至最新範本版本（覆蓋已存在的 .sh）
forge migrate ~/src/python/projects/myapp --update-scripts -y

# 規範升版後完整同步（腳本 + 規範文件），並記錄規範版本
forge migrate ~/src/python/projects/myapp --clean --yes

# 先模擬看看會異動哪些檔案，不實際寫入
forge migrate ~/src/python/projects/myapp --clean --dry-run
```

**行為說明：**

- 預設只補「缺少」的管理檔與種子檔，已存在的不動
- 覆蓋腳本時沿用既有腳本中的專案名稱與 port；`--dry-run` 不詢問確認
- 模板檔分三類（詳見 `docs/forge-spec.md` 第二節）：
  - **管理檔**（`scripts/*.sh`、`forge_paths.py`、forge 規範文件）：更新旗標會覆蓋
  - **種子檔**（`CLAUDE.md`、`docs/CLAUDE.md`、`docs/TODO.md`）：只在缺少時建立，**不覆蓋**；唯 `CLAUDE.md` 的 forge 管理區塊隨 `--update-docs`／`--clean` 更新
  - **骨架檔**（`app/`、`README.md`、`pyproject.toml` 等）：只由 `forge new` 建立，migrate 不碰
    （例外：gui 專案缺少根目錄 `pyproject.toml` 時由模板建立，見下方「單一 pyproject.toml」）
- 不刪除專案檔案；舊版 forge 遺留檔（如 `docs/使用說明.md`）只顯示提示
- **單一 pyproject.toml（gui）**：發現 `app/<元件>/pyproject.toml` 時，相依併入根目錄 `pyproject.toml`、
  逐一確認刪除元件檔（`-y` 自動刪除；含 `[project.scripts]` 會提示 entry point 不再使用），最後執行 `forge deps` 鎖定相依
- 覆蓋前會顯示「從模板更新（覆蓋）？[Y/n]」，加 `-y` 自動全部同意
- 有任何略過時 `.forge-version` 維持原值
- 根目錄已有 `CLAUDE.md` 時只更新（或補上）forge 管理區塊；AI 守則與 `@docs/CLAUDE.md` 仍須自行併入；
  舊版的 `docs/AI守則.txt` 只顯示提示，併入後手動刪除

### `forge deps`

以開發用虛擬環境的 `pip freeze` 鎖定相依（版本 `==`），同一份結果寫入 `pyproject.toml` 的
`dependencies` 與 `requirements.txt`。gui 專案寫在根目錄；api 專案 `server/`、`client/` 各自處理。

```bash
forge deps                         # 使用 ./.venv；找不到時詢問：協助建立 .venv／輸入路徑／取消
forge deps --venv ~/venvs/myapp    # 指定既有虛擬環境
forge deps --dry-run               # 只列出新增／變更／移除，不寫檔
forge deps --yes                   # 找不到 .venv 時直接建立（並安裝 pkg/）
```

- 排除 `pkg/` 本地套件與專案內其他 `pyproject.toml` 的名稱、`-e` 安裝、`git+`／`file://` 直接參照、pip／setuptools／wheel
- freeze 前會補裝虛擬環境缺少的 `pkg/` 本地套件，並安裝 `pyproject.toml` 中未鎖版本的宣告（如模板的 `PySide6>=6.7`），
  `pkg/` 的間接相依（如 requests）因此一併鎖定
- 新增套件：`.venv/bin/pip install <套件>` → `forge deps` → 提交 `pyproject.toml` 與 `requirements.txt`
- `forge deps` 與所有安裝／開發腳本都不繼承呼叫端的 `PYTHONPATH`（避免 pip 把其他環境的同版本套件誤判為已安裝）
- **虛擬環境內的測試／開發工具（如 `pytest`）也會被鎖進執行相依**。`.venv` 裝過這類工具時，
  改指定一個只含執行相依的虛擬環境（僅適用只有一個安裝單位的專案）：

  ```bash
  python3 -m venv /tmp/lock-venv
  forge deps --venv /tmp/lock-venv
  ```

---

## 安裝日誌（除錯用）

安裝、更新與遠端部署腳本會把完整過程（含 pip 完整輸出、失敗的檔案行號與指令）寫入日誌，結束時畫面顯示路徑：

| 腳本 | 日誌位置 |
|------|---------|
| gui `install-app.sh`／`update-app.sh` | `~/.local/lib/<name>/logs/install-*.log`、`update-*.log` |
| api `install-server.sh`／`update-server.sh` | `/var/log/<name>/install-*.log`、`update-*.log` |
| api `install-client.sh`／`update-client.sh` | `~/.local/lib/<name>-client/logs/` |
| `remote_*.sh` | 本機專案 `logs/remote-*.log`（遠端另有自己的安裝日誌） |

- 每種日誌保留最新 10 份；畫面上的 pip 輸出維持精簡，失敗時顯示最後 20 行
- 查最近一次：`ls -t ~/.local/lib/<name>/logs/ | head -1`
- 套件「安裝了卻 import 不到」時，搜尋日誌中的 `Requirement already satisfied`，看套件被判定在哪個路徑

---

## gui 專案 scripts/ 腳本說明

`forge new --type gui` 或 `forge migrate` 在 `scripts/` 目錄下產生十一支腳本（含共用函式庫 `_forge_lib.sh`、日誌函式庫 `_forge_log.sh`），
以下說明各腳本的用法與可用參數（以專案名 `myapp` 為例）。

### `install-app.sh` — 安裝

將開發目錄的程式碼複製到安裝目錄，建立 venv 並安裝所有依賴。
**安裝完成後自動將路徑寫入 `.forge-config`，後續腳本無需再傳路徑引數。**

```bash
bash scripts/install-app.sh [--install-base <dir>] [--bin-dir <dir>] [--desktop]
```

`--desktop`：另在 `~/.local/share/applications/` 建立應用程式選單捷徑（預設不建立）。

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

| 條件 | 判定 | 啟動腳本 |
|------|------|---------|
| `app/main.py` **存在** | 模式 A | 一支，名稱 = 專案名 |
| `app/main.py` **不存在** | 模式 B | 每個元件（含 `main.py` 或 `__main__.py` 的子目錄）一支；純元件庫不產生 |

啟動命令只依目錄結構決定：有 `__init__.py` 且有 `__main__.py` → `python -m app[.<元件>]`；否則 → `python <main.py>`。
第三方相依統一由根目錄 `pyproject.toml` 安裝（`pip install -e src/`），元件目錄不放 `pyproject.toml`。
所有啟動腳本設定 `PYTHONPATH=<安裝目錄>/src`，工作目錄為安裝根目錄（`~/.local/lib/myapp/`）。

> **規範**：新建 gui 專案預設應建立 `app/__init__.py`，使用 relative import，以 `python -m app` 啟動。

**安裝過程輸出（六個步驟）：**

```
━━ Myapp 安裝開始
[INFO]  來源目錄：/home/user/src/myapp
[INFO]  安裝目的：/home/user/.local/lib/myapp
[INFO]  啟動腳本：/home/user/.local/bin

━━ 1/6  Python 版本檢查
━━ 2/6  建立虛擬環境
━━ 3/6  同步原始碼
━━ 4/6  安裝 pkg/ 套件
━━ 5/6  安裝 conf/ data/
[INFO]  conf/：新增 1 個檔案 → /home/user/.local/lib/myapp/conf
━━ 6/6  產生啟動腳本

[INFO]  路徑設定已儲存：/home/user/.local/lib/myapp/.forge-config
[INFO]  ✓ 安裝完成  →  /home/user/.local/lib/myapp
```

---

### `update-app.sh` — 更新

已安裝後，同步最新原始碼並重裝套件（不重建 venv）；`conf/` `data/` 只補新增檔案（不覆蓋使用者已修改的設定），並重建全部啟動腳本（含新增元件）。

```bash
bash scripts/update-app.sh [--install-base <dir>] [--bin-dir <dir>] [--yes] [--gui]
```

路徑由 `.forge-config` 自動讀取，安裝時若用預設路徑則**不需傳入任何引數**。
若安裝時指定過自訂路徑，只在 `.forge-config` 遺失時才需要重新傳入。

更新會刪除安裝版 `src/` 內 app/ pkg/ tools/ 中專案已沒有的檔案。有要刪除的項目時會先列出：
在終端機輸入 `y` 才繼續；沒有終端機（含 `remote_update.sh`）則中止，不更動任何檔案。
確認清單無誤後加 `--yes` 重跑（遠端：`bash scripts/remote_update.sh <user@host> --yes`）。
`--gui` 改以 zenity 視窗確認（本機使用；沒有 zenity 或圖形環境時照上述終端機規則）。
專案中有同名檔案的設定檔仍會被覆蓋，執行期資料與設定請放 `data/` `conf/`。

#### 舊安裝的啟動腳本沒有被覆蓋

警告「啟動腳本 … 已存在且不屬於本安裝，未覆蓋」表示 `~/.local/bin` 的同名檔案沒有本安裝的
`forge-owner` 標記，內容也認不出是本安裝產生的。較早版本 forge 的安裝可能出現此情況，
此時 `smoke-test.sh` 也會回報啟動腳本被佔用。

```bash
head -5 ~/.local/bin/myapp                        # 確認是本專案舊安裝的啟動腳本
mv ~/.local/bin/myapp ~/.local/bin/myapp.bak      # 改名備份
bash scripts/update-app.sh                        # 重建啟動腳本
```

若該檔屬於其他專案，不要刪除，改用不同的元件或專案名稱。

---

### `uninstall-app.sh` — 解除安裝

```bash
bash scripts/uninstall-app.sh [--purge] [--install-base <dir>] [--bin-dir <dir>] [--desktop]
```

| 引數 | 說明 |
|------|------|
| （無） | 移除啟動腳本與安裝時建立的 `.desktop` 捷徑，保留安裝目錄（venv、conf/、data/） |
| `--purge` | 另外**刪除整個安裝目錄（含 `data/` 內的資料）**、`.forge-config` 與 `~/.config/myapp/` |
| `--desktop` | 只有舊版安裝（標記無捷徑清單）需要：依啟動腳本名稱移除 `.desktop` |
| `--install-base` | 路徑由 `.forge-config` 自動讀取；僅在設定檔遺失時才需傳入 |
| `--bin-dir` | 同上 |

只移除屬於本安裝的啟動腳本與捷徑；同名但屬於其他安裝者會略過並警告。

```bash
# 保留 venv 與資料，只移除啟動腳本與捷徑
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
| `--yes` | 更新需要刪除遠端檔案時直接刪除（先確認過清單再使用） | 關閉 |

**範例：**

```bash
# 推送最新原始碼並更新遠端
bash scripts/remote_update.sh user@192.168.1.100

# 非預設 SSH port
bash scripts/remote_update.sh user@192.168.1.100 --ssh-opts "-p 2222"
```

---

### `remote_undeploy.sh` — 移除遠端部署

停止並移除遠端的 systemd service（若有）、本安裝的啟動腳本與捷徑，以及整個安裝目錄
（**含其中的 `data/`，請先備份**）。

```bash
bash scripts/remote_undeploy.sh <user@host> [--install-base <dir>] [--bin-dir <dir>] [--remove-config] [--ssh-opts "<opts>"]
```

| 引數 | 說明 |
|------|------|
| `--install-base`／`--bin-dir` | 未指定時讀取遠端 `.forge-config` |
| `--remove-config` | 同時刪除遠端 `~/.config/myapp/`（預設保留） |
| `--ssh-opts "<opts>"` | 額外 ssh 選項 |

---

### `pack.sh` — 打包

```bash
bash scripts/pack.sh [--out-dir <dir>]   # 預設輸出至 <專案>/dist
```

產出 `myapp-<版本>.tar.gz`（版本取自 `pyproject.toml`），包含 `app/` `pkg/` `tools/` `scripts/`
`conf/` `data/`、`forge_paths.py`、`pyproject.toml`、`requirements.txt`。`data/` 內的檔案會一併打包，
打包前確認沒有開發用資料。目標機器解壓後執行 `bash scripts/install-app.sh`。

---

### `smoke-test.sh` — 冒煙測試

驗證安裝是否完整，**不啟動任何 service**。

```bash
bash scripts/smoke-test.sh [--install-base <dir>] [--bin-dir <dir>]
```

路徑由 `.forge-config` 自動讀取，通常不需傳入引數。依序驗證：

1. 安裝目錄、venv、src 目錄是否存在
2. 安裝標記 `.forge-install`、`src/forge_paths.py` 存在，且 `src/` 內無 `.forge-version`
3. 各元件啟動腳本是否存在、可執行且屬於本安裝（與 install 相同的元件判斷，純元件庫不檢查）；`.forge-install` 須含 `LAUNCHERS` 清單
4. `pkg/` 套件是否可正常 `import`
5. `forge_paths` 在安裝環境定位為 `install <安裝目錄>/conf`

**輸出範例：**

```
=== Myapp Smoke Test ===
安裝目錄：/home/user/.local/lib/myapp

[INFO]  安裝目錄檢查
  ✓ lib 目錄存在
  ✓ venv 存在
  ✓ src 目錄存在

[INFO]  安裝標記檢查
  ✓ 安裝標記存在：/home/user/.local/lib/myapp/.forge-install
  ✓ forge_paths.py 存在
  ✓ src/ 無開發標記

[INFO]  啟動腳本檢查
  ✓ 啟動腳本：/home/user/.local/bin/myapp_client

[INFO]  pkg/ 套件 import 驗證
  ✓ import myapp_core

[INFO]  forge_paths 定位驗證
  ✓ forge_paths：install /home/user/.local/lib/myapp/conf

=== 測試結果：9 通過 / 0 失敗 ===
```

---

### 路徑設定檔 `.forge-config`

`install-app.sh` 安裝完成後，會自動建立 `~/.local/lib/myapp/.forge-config`
（**固定位置**，即使以 `--install-base` 安裝到其他目錄，也記錄於此，供後續腳本找到安裝路徑）：

```ini
# Forge 安裝路徑設定（由 install-app.sh 自動產生，請勿手動修改）
INSTALL_BASE=/opt
BIN_DIR=/usr/local/bin
```

**後續的 `update-app.sh`、`uninstall-app.sh`、`smoke-test.sh` 均會自動讀取此檔案**，
因此安裝路徑只需在 `install-app.sh` 指定一次，不必每次重複傳入。

---

### 安裝標記 `.forge-install` 與 `forge_paths.py`

`install-app.sh`／`update-app.sh` 會在安裝根目錄寫入 `.forge-install`（含 `CONF_DIR`、`DATA_DIR`）。
程式以 `forge_paths.py` 取得設定檔與資料路徑，開發與安裝環境共用同一份程式碼：

```python
from forge_paths import conf_path, data_path
cfg = conf_path("myapp.json")   # 開發：<專案>/conf/myapp.json；安裝：~/.local/lib/myapp/conf/myapp.json
```

---

### `dev-start.sh` — 開發模式

```bash
bash scripts/dev-start.sh               # 模式 A
bash scripts/dev-start.sh <元件> [引數]  # 模式 B（不帶元件時列出可用元件）
```

首次執行自動建立 `.venv/`；`PYTHONPATH` 與工作目錄皆為專案根目錄。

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

見 `docs/forge-spec.md`「五、模板變數」。

---

## 專案命名規則

- 只允許英文字母、數字、底線（`_`）、連字號（`-`）
- 必須以英文字母開頭，以字母或數字結尾
- api 類型不可含連字號（client 套件名須為 Python 模組名），且不超過 32 個字元
- 建議使用小寫

```bash
forge new my-app --type gui   # ✓
forge new my-app              # ✗ api 類型不可含連字號
forge new my_app    # ✓
forge new myapp     # ✓
forge new 123app    # ✗ 錯誤：不可以數字開頭
```
