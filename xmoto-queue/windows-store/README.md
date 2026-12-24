# 店內電腦版（RTSP 直連，不需要 BlueStacks / n8n）

店內電腦（Windows，接有線網路）直接從兩支 Tapo 攝影機的 RTSP 抓畫面，
用和模擬器版相同的判斷邏輯（view_transform 校正、洗車機對齊、洗完離開判斷、停放過濾），
結果直接上傳到 R2 的 `status.json`。

## 檔案（`C:\xmoto-queue\counter`）

| 檔案 | 用途 |
|---|---|
| `store_counter.py` | 主程式（從 `counter/` 複製） |
| `queue_counter.py` | 共用的偵測／停放過濾／上傳程式 |
| `store-config.json` | 設定（從 `store-config.example.json` 複製，填 `r2.account_id`、攝影機帳號、MAC） |
| `secrets.env` | `TAPO_PASSWORD`、`R2_ACCESS_KEY_ID`、`R2_SECRET_ACCESS_KEY`（只存在店內電腦，不要上傳） |
| `empty_lf_day.jpg` | 洗車機對齊用參考照片（`machine_alignment_reference`） |
| `empty_store_*.jpg` | 洗車機空機照片（`--save-reference` 拍攝） |

## 設定步驟

1. Tapo App → 攝影機 → 進階設定 → 攝影機帳戶，兩支設同一組帳密；帳號填 `camera_defaults.username`，密碼填 `secrets.env`。
2. `venv\Scripts\python store_counter.py --scan`：列出區網裡的攝影機（IP、MAC），每支存 `scan_<IP>.jpg`，
   看圖分辨哪支是騎樓、哪支是洗車機，把 MAC 填進 `cameras.queue.mac` / `cameras.machine.mac`。
3. `--preview`：輸出 `preview_queue.jpg`、`preview_machine.jpg`，確認區域框位置正確。
4. 洗車間沒車時：`--save-reference empty_store_day.jpg`（晚上再拍 `empty_store_night.jpg`）。
5. `--once --no-upload` 測一輪，再 `--once` 確認網頁數字有更新。
6. 開機自動執行：把 `run_store_hidden.vbs` 放進 `shell:startup`（電腦需設定自動登入）。

紀錄：`store_counter.log`；最近一輪畫面：`last_queue.jpg`、`last_machine.jpg`。
