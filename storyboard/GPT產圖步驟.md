# 跑 GPT 產圖（網頁佇列 → 電腦 codex → Higgsfield → 網頁）

網頁 GENERATE 選「GPT」時，按送出只會在 `projects/{pid}/batches/{bid}` 寫一筆
`engine: 'gpt', state: 'queued'`，jobs 為 `{index, job_id:'', status:'queued'}`。
使用者說「跑 GPT 產圖」時，Claude 依序做：

1. `db_list projects` → 每個專案 `db_list projects/{pid}/batches`，找 `engine=gpt` 且 `state=queued` 的批次。
   跟使用者確認要畫幾張（用 ChatGPT 訂閱額度）。
2. 把該批 `state` 改成 `running`、jobs 的 `status` 改成 `running`（網頁顯示「電腦正在畫」）。
3. 在電腦（DESKTOP-6H3AMFF）寫 `工作.json` 到 `C:\xmoto-queue\分鏡工具\GPT產圖\<pid>_<bid>\`：
   每版一個工作（代號 v1、v2…），提示詞＝批次的 prompt，參考圖＝批次 refs 的 https url。
   codex＝`C:\xmoto-queue\studio-repo\studio\工具\codex_產圖.py`。
4. 背景執行 `python -X utf8 C:\xmoto-queue\分鏡工具\gpt_產圖.py 產圖 <工作.json>`，
   看 `結果.json`（每張約 1～2 分鐘）。失敗不自動重試。
5. 完成的圖：Higgsfield `media_upload`（檔名副檔名要跟「類型」一致）拿預簽網址 →
   寫 `上傳.json` → `gpt_產圖.py 上傳 <上傳.json>`（PUT 帶 Content-Type 與 If-None-Match: *）→ 200 後 `media_confirm`。
6. 縮圖：在雲端 curl 下載 cloudfront 網址 → `upload_asset` 到 artifact，拿 asset id。
7. 寫回批次：jobs[i] = `{index, job_id: media_id, status: 'completed', url: cloudfront 網址, asset: asset id}`；
   失敗的寫 `status: 'failed', error`；全部處理完 `state: 'done'`。

## 2026-12-20 第一次實測（第一鏡，1 張）
- codex 產圖 158 秒，帶 2 張三視圖參考，輸出 1672×941 PNG，畫風、服裝、身高比例都對。
- 上傳：Python urllib 在電腦上 PUT 被拒 403，改用 curl.exe 後 200（程式已改用 curl）。
- 中文路徑檔名：curl 可直接讀；PowerShell 輸出中文會亂碼，結果以 結果.json 為準。
- 縮圖：雲端 curl cloudfront → 縮成 640 寬 JPG → upload_asset。
