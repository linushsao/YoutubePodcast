# Youtubepodcast 快速開始

## 需求

- Python >= 3.11
- PySide6 相容的桌面環境

## Forge Lifecycle 三站式工作流程

| 站點 | 用途 | 核心指令 |
|------|------|----------|
| Station 1 Dev | 開發測試（無需安裝） | `bash scripts/dev-start.sh` |
| Station 2 Local Install | 本機安裝驗證 | `bash scripts/install-app.sh` |
| Station 3 Remote Deploy | 遠端部署（需 SSH 金鑰） | `bash scripts/remote_deploy.sh <user@host>` |

---

## Station 1 — 開發模式

```bash
git clone <repo-url> youtubepodcast
cd youtubepodcast
bash scripts/dev-start.sh
```

## Station 2 — 本機安裝測試

```bash
# 安裝
bash scripts/install-app.sh

# 啟動
youtubepodcast

# 若要加入應用程式選單捷徑（可選）
bash scripts/install-app.sh --desktop

# 驗證安裝
bash scripts/smoke-test.sh

# 更新
git pull
bash scripts/update-app.sh

# 解除安裝
bash scripts/uninstall-app.sh [--purge] [--desktop]
```

## Station 3 — 遠端部署

**前置：先完成 SSH 免密碼金鑰設定**

```bash
ssh-keygen -t ed25519 -C "deploy key"   # 若已有可跳過
ssh-copy-id user@remote-host
```

```bash
# 首次部署
bash scripts/remote_deploy.sh user@remote-host

# 後續更新
bash scripts/remote_update.sh user@remote-host

# 移除遠端部署
bash scripts/remote_undeploy.sh user@remote-host
```
