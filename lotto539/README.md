# 今彩539 歷史推算

用歷史開獎紀錄，以熱號、冷號、遺漏回補等方法推算下一期參考號碼，並把每種方法放回過去每一期實測準確度。

- 網址：`https://<帳號>.github.io/<專案名稱>/lotto539/`（跟台股交易助手一起發佈）
- 資料：`data/draws.json`，來源樂透雲（lotto-8.com）。GitHub 每次發佈網站時會自動補抓最新開獎。
- 手動更新資料：`python3 lotto539/scripts/fetch_draws.py`（全部重抓加 `--all`）
- 本機預覽：`cd lotto539 && python3 -m http.server 8539`，打開 http://localhost:8539
- 測試紀錄：`data/testlog.json`，網頁最下方可看到。
