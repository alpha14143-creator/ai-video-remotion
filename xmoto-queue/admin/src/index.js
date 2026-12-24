// Xmoto 店長後台：Cloudflare Access（Email 驗證碼）登入後，切換網頁公告（暫停服務／一般公告／恢復正常）
// 安全：每個請求都驗證 Access 簽發的 JWT（簽章、AUD、有效期限、Email 白名單），沒設定就一律拒絕（fail closed）

import { handlePoints, POINTS_PAGE } from "./points.js";

const NOTICE_KEY = "notice.json";
const STATUS_KEY = "status.json";
const PUBLIC_URL = "https://xmotofy.com/";

let jwksCache = { at: 0, keys: [] };

const b64urlToBytes = (s) => {
  s = s.replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  return Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
};
const decodePart = (s) => JSON.parse(new TextDecoder().decode(b64urlToBytes(s)));

async function getKeys(env, now) {
  if (now - jwksCache.at < 3600_000 && jwksCache.keys.length) return jwksCache.keys;
  const r = await fetch(`https://${env.TEAM_DOMAIN}/cdn-cgi/access/certs`);
  if (!r.ok) throw new Error("無法取得 Access 憑證");
  const { keys } = await r.json();
  jwksCache = { at: now, keys };
  return keys;
}

export async function verifyAccess(request, env, opts = {}) {
  const now = opts.now ?? Date.now();
  if (!env.TEAM_DOMAIN || !env.POLICY_AUD || !env.ALLOWED_EMAILS) return { ok: false, reason: "後台尚未完成 Email 登入設定" };
  const token = request.headers.get("Cf-Access-Jwt-Assertion");
  if (!token) return { ok: false, reason: "請先登入" };
  const parts = token.split(".");
  if (parts.length !== 3) return { ok: false, reason: "登入資訊格式錯誤" };
  let header, payload;
  try { header = decodePart(parts[0]); payload = decodePart(parts[1]); } catch { return { ok: false, reason: "登入資訊格式錯誤" }; }
  if (header.alg !== "RS256") return { ok: false, reason: "不支援的簽章方式" };
  const keys = opts.keys ?? (await getKeys(env, now));
  const jwk = keys.find((k) => k.kid === header.kid);
  if (!jwk) return { ok: false, reason: "找不到對應的登入金鑰" };
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const valid = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64urlToBytes(parts[2]),
    new TextEncoder().encode(`${parts[0]}.${parts[1]}`));
  if (!valid) return { ok: false, reason: "登入簽章無效" };
  const aud = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  if (!aud.includes(env.POLICY_AUD)) return { ok: false, reason: "登入對象不符" };
  if (typeof payload.exp !== "number" || payload.exp * 1000 < now) return { ok: false, reason: "登入已過期，請重新整理" };
  if (payload.iss && payload.iss !== `https://${env.TEAM_DOMAIN}`) return { ok: false, reason: "登入來源不符" };
  const allowed = env.ALLOWED_EMAILS.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
  const email = String(payload.email || "").toLowerCase();
  if (!allowed.includes(email)) return { ok: false, reason: "此帳號沒有權限" };
  return { ok: true, email };
}

const json = (data, status = 200) => new Response(JSON.stringify(data), {
  status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });

const clean = (v, max) => String(v ?? "").replace(/[\u0000-\u001f]/g, " ").trim().slice(0, max);

export function buildNotice(body, email, now = new Date()) {
  const mode = ["pause", "info", "off"].includes(body?.mode) ? body.mode : null;
  if (!mode) throw new Error("狀態不正確");
  if (mode === "off") return { mode: "off", updatedAt: now.toISOString(), by: email };
  return {
    mode,
    title: clean(body.title, 40) || (mode === "pause" ? "洗車機暫停服務" : "店家公告"),
    message: clean(body.message, 200),
    until: clean(body.until, 40),
    updatedAt: now.toISOString(),
    by: email,
  };
}

async function readJson(env, key) {
  const o = await env.BUCKET.get(key);
  if (!o) return null;
  try { return JSON.parse(await o.text()); } catch { return null; }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const auth = await verifyAccess(request, env);
    if (!auth.ok) {
      if (url.pathname.startsWith("/api/")) return json({ error: auth.reason }, 401);
      return new Response(PAGE.replace("__MSG__", auth.reason).replace("__EMAIL__", ""), {
        status: 401, headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } });
    }
    if (url.pathname === "/api/state" && request.method === "GET") {
      return json({ notice: await readJson(env, NOTICE_KEY), status: await readJson(env, STATUS_KEY), email: auth.email });
    }
    if (url.pathname === "/api/notice" && request.method === "POST") {
      if (request.headers.get("content-type")?.includes("application/json") !== true) return json({ error: "格式錯誤" }, 415);
      let notice;
      try { notice = buildNotice(await request.json(), auth.email); } catch (e) { return json({ error: e.message || "資料錯誤" }, 400); }
      await env.BUCKET.put(NOTICE_KEY, JSON.stringify(notice), {
        httpMetadata: { contentType: "application/json; charset=utf-8", cacheControl: "no-store, max-age=0" } });
      return json({ ok: true, notice });
    }
    if (url.pathname.startsWith("/api/points/")) return handlePoints(request, env, url, json);
    if (url.pathname === "/points" && request.method === "GET") {
      return new Response(POINTS_PAGE, {
        headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store", "x-frame-options": "DENY" } });
    }
    if ((url.pathname === "/" || url.pathname === "/index.html") && request.method === "GET") {
      return new Response(PAGE.replace("__MSG__", "").replace("__EMAIL__", auth.email), {
        headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" } });
    }
    return json({ error: "找不到" }, 404);
  },
};

const PAGE = `<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Xmoto 店長後台</title><style>
:root{--bg:#15191b;--panel:#1d2326;--line:#2c3438;--ink:#e8eeea;--mute:#93a69d;--amber:#f2c230;--ok:#35c27f;--busy:#e0564f}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Noto Sans TC","PingFang TC",sans-serif;border-left:6px solid #175e4c}
main{width:min(100% - 32px,560px);margin:0 auto;padding:22px 0 60px}h1{font-size:20px;margin:0 0 4px}.who{color:var(--mute);font-size:13px;margin:0 0 18px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px;margin-bottom:14px}.card h2{margin:0 0 10px;font-size:16px;color:var(--amber)}
.now{font-size:18px;font-weight:700}.now small{display:block;font-size:13px;font-weight:400;color:var(--mute)}
.modes{display:grid;grid-template-columns:1fr;gap:10px}.modes button{min-height:56px;border-radius:12px;border:2px solid var(--line);background:#111517;color:var(--ink);font:700 17px/1.2 inherit;cursor:pointer;text-align:left;padding:0 16px}
.modes button[aria-pressed=true]{border-color:var(--amber);background:#2a2410}.modes .pause{color:#ff8a82}.modes .info{color:var(--amber)}.modes .off{color:#5fd99c}
label{display:block;font-size:14px;color:var(--mute);margin:12px 0 4px}input,textarea{width:100%;font:16px inherit;color:var(--ink);background:#111517;border:1px solid #3a4448;border-radius:10px;padding:12px}
textarea{min-height:80px;resize:vertical}.go{width:100%;min-height:54px;margin-top:16px;border:0;border-radius:12px;background:var(--amber);color:#15191b;font:800 18px inherit;cursor:pointer}
.go:disabled{opacity:.5}.msg{margin-top:12px;font-weight:700}.msg.ok{color:#5fd99c}.msg.err{color:#ff8a82}a{color:var(--amber)}[hidden]{display:none!important}
.err-box{border-color:#6b2a26;background:#2d1816;color:#ffb3ad}
</style></head><body><main>
<h1>Xmoto 豐原-中正店｜店長後台</h1><p class="who" id="who">__EMAIL__</p>
<div class="card err-box" id="err" hidden>__MSG__</div>
<div id="app">
<div class="card"><h2>目前網頁狀態</h2><div class="now" id="now">讀取中…</div></div>
<div class="card"><h2>切換公告</h2>
<div class="modes" role="group" aria-label="狀態">
<button type="button" class="pause" data-mode="pause">🔴 暫停服務（維修／保養）</button>
<button type="button" class="info" data-mode="info">🟡 一般公告（照常營業）</button>
<button type="button" class="off" data-mode="off">🟢 恢復正常（不顯示公告）</button></div>
<div id="fields" hidden>
<label for="title">標題（可不填）</label><input id="title" maxlength="40" placeholder="例：洗車機暫停服務">
<label for="message">說明（可不填）</label><textarea id="message" maxlength="200" placeholder="例：設備保養中，造成不便敬請見諒。"></textarea>
<label for="until">預計恢復時間（可不填）</label><input id="until" maxlength="40" placeholder="例：預計 15:00 恢復"></div>
<button type="button" class="go" id="go" disabled>選擇上方狀態後送出</button>
<p class="msg" id="msg" role="status"></p></div>
<div class="card"><h2>車牌集點</h2><a href="/points">會員點數、補點、綁定申請、優惠券庫存 →</a></div>
<p><a href="${PUBLIC_URL}" target="_blank" rel="noopener">開啟客人看到的網頁 ↗</a></p>
</div></main><script>
{
const $=id=>document.getElementById(id);let mode=null;
if($('err').textContent.trim()){$('err').hidden=false;$('app').hidden=true;}
const label={pause:'暫停服務',info:'一般公告',off:'恢復正常'};
async function load(){try{const r=await fetch('/api/state',{cache:'no-store'});const d=await r.json();if(!r.ok)throw new Error(d.error);
const n=d.notice||{mode:'off'};const s=d.status;const age=s&&s.updatedAt?Math.round((Date.now()-Date.parse(s.updatedAt))/60000):null;
$('now').innerHTML=(n.mode==='pause'?'🔴 暫停服務中':n.mode==='info'?'🟡 顯示公告中':'🟢 正常（無公告）')+
'<small>'+(n.title?'標題：'+esc(n.title)+'　':'')+(n.until?esc(n.until)+'　':'')+'</small><small>辨識系統：'+(age===null?'無資料':age<=2?'正常運作（'+age+' 分鐘前更新）':'⚠️ '+age+' 分鐘未更新')+'</small>';}
catch(e){$('now').textContent='讀取失敗：'+e.message;}}
const esc=s=>String(s).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));
document.querySelectorAll('[data-mode]').forEach(b=>b.addEventListener('click',()=>{mode=b.dataset.mode;
document.querySelectorAll('[data-mode]').forEach(x=>x.setAttribute('aria-pressed',x===b));$('fields').hidden=mode==='off';
$('go').disabled=false;$('go').textContent='送出：'+label[mode];$('msg').textContent='';}));
$('go').addEventListener('click',async()=>{$('go').disabled=true;$('msg').className='msg';$('msg').textContent='送出中…';
try{const r=await fetch('/api/notice',{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify({mode,title:$('title').value,message:$('message').value,until:$('until').value})});
const d=await r.json();if(!r.ok)throw new Error(d.error);$('msg').className='msg ok';$('msg').textContent='✅ 已更新，客人網頁約 30 秒內會顯示新狀態';load();}
catch(e){$('msg').className='msg err';$('msg').textContent='❌ '+e.message;}finally{$('go').disabled=false;}});
if(!$('app').hidden)load();
}
</script></body></html>`;
