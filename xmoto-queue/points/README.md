# Xmoto 車牌集點服務（已部署到 points.xmotofy.com，尚未接 LINE）

客人在 LINE 綁定車牌一次，之後每次洗車，店內電腦讀到車牌就自動加 1 點，
系統用 LINE 通知目前點數；集滿 10 點自動傳一張洗車優惠券（QR Code 圖片）。

## 架構

```
LINE → Make 分流 ─┬─ 綁定／查點數／我的優惠券 → 本服務 /api/line/command（回覆文字，免費）
                  └─ 其他問題 → 原本的 Dify AI 客服（handled=false 時交回）
店內電腦讀到車牌 → 本服務 /api/wash → 加點 → LINE 推播（會用到每月訊息額度）
```

- Cloudflare Worker `xmoto-points` ＋ D1 資料庫 `xmoto-points` ＋ 不公開的 R2 bucket `xmoto-points-coupons`。
- 點數由程式計算，不經過 AI。
- 只存車牌文字、LINE 使用者 ID、洗車時間；不存照片。

## 規則（可在 wrangler.toml 調整）

| 設定 | 預設 | 說明 |
|---|---|---|
| POINTS_PER_REWARD | 10 | 幾點換一張券 |
| MIN_GAP_MINUTES | 60 | 同一台車在這段時間內重複洗只算一次 |
| MAX_PLATES_PER_USER | 3 | 一個 LINE 帳號最多綁幾台車 |
| LOW_STOCK | 3 | 當期可發的券剩這麼多張時通知店家 |
| PUSH_ENABLED | 0 | 設為 1 才真的傳 LINE；否則只記錄在 outbox |

- 車牌已被別人綁定 → 進入「待確認」，店家在後台核准後才轉移。
- 優惠券只發「今天在使用期限內」的券，先發最早到期的；過期未發的自動作廢。
- 沒有可用的券 → 先扣點、記為等待中，通知店家補券；補券後執行 fulfill 自動補發。

## 客人可用的指令

`綁定 ABC-1234`（或 `集點 ABC-1234`）、`查點數`、`我的優惠券`、`取消綁定 ABC-1234`。
其他文字（排隊、價格、抽獎…）一律交回原本的客服流程。

## 測試

```
npm test                 # 11 項核心測試（Node 22 內建 SQLite 模擬 D1）
npx wrangler dev         # 本機完整測試，需要 .dev.vars（測試用金鑰，不要提交）
```

## 匯入優惠券

```
set POINTS_ADMIN_KEY=（管理金鑰）
python tools\import_coupons.py 資料夾 --from 2026-12-01 --to 2026-12-31 --url https://（服務網址）
```
同一批券要同一個使用期限。券上是民國年：115 年 = 2026 年。

## 上線前要做（需俊錡同意）

1. （已完成）D1、R2、Worker、MAKE_KEY、STORE_KEY、ADMIN_KEY。還要設定機密 LINE_TOKEN、ADMIN_LINE_USER_ID。
2. Make 分流加一條：文字送到 /api/line/command，handled=true 就回覆 reply（和 images），false 就走原本流程。
3. 店內電腦接上車牌辨識後呼叫 /api/wash。
4. 用自己的 LINE 帳號實測，再把 PUSH_ENABLED 改成 1。
