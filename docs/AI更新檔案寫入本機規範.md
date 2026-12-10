# AI 寫入本機檔案操作規範

---

## 每個檔案的完整步驟

```
1. Stage   → device_stage_files，記錄回傳的 mtimeMs
2. Read    → 讀取 uploads 快照（Edit 前必須執行）
3. Edit    → 修改 uploads 路徑下的快照
4. cp      → cp uploads/<檔案> outputs/<檔案>（緊接 Edit 後）
5. Verify  → grep 確認 outputs 包含預期修改；無結果則回到步驟 3
6. 寫回    → device_commit_files，stagedPath 指向 outputs/<檔案>
7. 檢查    → rejected 不為空 → 立即以 force=True 重試步驟 6
```

---

## 寫回後檢查邏輯

```
寫回結果
  ├── rejected 為空        → 完成
  └── rejected 不為空      → 立即 force=True 重試，不等使用者回報
```

---

## 注意事項

- `stagedPath` 必須是 `/mnt/user-data/outputs/` 路徑，不能是 `uploads/`
- `expectedMtimeMs` 使用步驟 1 記錄的值
- 多個檔案各自獨立執行完整七步驟，不共用 cp / verify
