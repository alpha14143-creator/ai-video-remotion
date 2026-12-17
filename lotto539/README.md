# 今彩539 歷史推算

用歷史開獎紀錄，以熱號、冷號、遺漏回補等方法推算下一期參考號碼，並把每種方法放回過去每一期實測準確度。

- 網址：`https://<帳號>.github.io/<專案名稱>/lotto539/`（跟台股交易助手一起發佈）
- 資料：`data/draws.json`，來源樂透雲（lotto-8.com）。週一～週六中午 11:53（備援 12:23）自動抓昨晚的開獎，存在 stock-data 分支的 `lotto539/draws.json`，其他時段發佈網頁時沿用。
- 手機推播：中午更新後通知開獎號碼和下一期參考號碼（`scripts/notify.js`），跟台股助手共用通知設定，同一期只推播一次。
- 手動執行：GitHub Actions →「台股每日選股」→ Run workflow，mode 選 `lotto`。
- 手動更新資料：`python3 lotto539/scripts/fetch_draws.py`（全部重抓加 `--all`）
- 本機預覽：`cd lotto539 && python3 -m http.server 8539`，打開 http://localhost:8539
- 測試紀錄：`data/testlog.json`，網頁最下方可看到。
