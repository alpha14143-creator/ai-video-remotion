# Xmoto 店長後台（手機切換暫停／公告）

網址：https://admin.xmotofy.com（舊網址 https://xmoto-admin.nansimpledesign-studio.workers.dev 也可用）

注意：xmotofy.com 的「首頁」轉址規則會把 admin 的 / 轉成 /index.html，所以後台兩個路徑都接受。

```
手機 → Cloudflare Access（Cloudflare 帳戶成員才能進）→ Worker（再驗證 JWT＋Email 白名單）→ R2 notice.json → 客人網頁 30 秒內更新
```

## 功能
- 🔴 暫停服務（維修／保養）：網頁上方紅色公告，洗車機顯示「暫停服務」
- 🟡 一般公告：只顯示公告，狀態照常
- 🟢 恢復正常：不顯示公告
- 顯示目前公告與辨識系統是否正常更新

## 安全設定
| 項目 | 位置 |
|---|---|
| Access 原則：Cloudflare 帳戶成員、所有 Traffic、工作階段 7 天 | Workers 和 Pages → xmoto-admin → Access |
| `TEAM_DOMAIN`、`POLICY_AUD` | `wrangler.toml` 的 `[vars]` |
| `ALLOWED_EMAILS`（可登入的 Email，逗號分隔） | Worker「機密」，在 Cloudflare 後台設定（不放在程式碼裡） |

Worker 會驗證 Access JWT 的簽章、AUD、有效期限、發行者與 Email；任何一項未設定或不符都拒絕（fail closed）。

## 部署
在家裡電腦 `C:\xmoto-queue\admin`：
```
npx wrangler deploy
```
（第一次要 `npx wrangler login`。部署不會影響後台設定的 `ALLOWED_EMAILS` 機密。）
