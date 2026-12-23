import { ICON_180, ICON_512 } from "./icons.js";
// AI 影片工作室 App：Cloudflare Worker（Access Email 登入 + D1 + R2）
import { PAGE } from "./page.js";

export const STAGES = ["需求", "企劃", "分鏡", "美術", "配音", "剪輯", "品管", "驗收", "完成"];
export const SERIES = ["小玥小則", "XMOTO", "日常所"];
export const TYPES = ["影片", "唱跳影片", "平面圖變實景", "格局對比"];
const SERIES_CODE = { 小玥小則: "xyxz", XMOTO: "xmoto", 日常所: "nan" };

// ---------- 平面圖變實景（室內設計 CGI 影片）的選項 ----------
export const ASSET_ROLES = ["平面圖", "牆面", "地板", "天花板", "櫃體", "家具", "燈具", "磁磚", "窗簾布料", "風格參考", "其他"];
export const SPACES = ["客廳", "餐廳", "廚房", "主臥", "次臥", "兒童房", "書房", "衛浴", "玄關", "陽台"];
export const STYLES = ["不指定", "現代簡約", "北歐", "日式無印", "侘寂", "工業風", "輕奢", "美式"];
export const TIMES = ["清晨", "中午", "午後", "黃昏", "晚上"];
// 室內燈光色溫（K）：數字越小越黃、越大越白
export const KELVINS = ["2700K 暖黃", "3000K 暖白", "4000K 自然白", "5000K 晝白", "6500K 冷白", "不開燈"];
// 也可以自己輸入 K 值（1800～10000），例如 3500 → 「3500K（自訂）」
export function pickKelvin(v) {
  const t = String(v ?? "").trim();
  if (KELVINS.includes(t)) return t;
  const m = /^(\d{4,5})\s*[kK]?(（自訂）)?$/.exec(t);
  if (m) {
    const n = Number(m[1]);
    if (n >= 1800 && n <= 10000) return `${n}K（自訂）`;
  }
  return "3000K 暖白";
}
export const CAMERAS = ["平穩慢運鏡", "適中", "極速 FPV（快慢變速）"];
export const OPENINGS = ["平面圖長出牆面家具", "從俯視完工圖開始", "直接在室內開場"];
export const RATIOS = ["16:9 橫式", "9:16 直式"];
const UPLOAD_KEY = /^uploads\/\d{8}\/[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}\.(jpg|png|webp)$/;
const MAX_UPLOAD = 12 * 1024 * 1024;
const pick = (v, list, def) => (list.includes(v) ? v : def);

// 檢查上傳的是真的圖片（看檔頭），回傳副檔名；不是就回 null
export function imageExt(bytes) {
  const b = bytes;
  if (b.length > 3 && b[0] === 0xff && b[1] === 0xd8 && b[2] === 0xff) return "jpg";
  if (b.length > 8 && b[0] === 0x89 && b[1] === 0x50 && b[2] === 0x4e && b[3] === 0x47) return "png";
  if (b.length > 12 && String.fromCharCode(...b.slice(0, 4)) === "RIFF" && String.fromCharCode(...b.slice(8, 12)) === "WEBP") return "webp";
  return null;
}

// 平面圖變實景的需求欄位
export function buildPlanFields(body) {
  const list = Array.isArray(body?.assets) ? body.assets.slice(0, 21) : [];
  if (list.length > 20) throw new Error("圖片最多 20 張");
  const seen = new Set();
  const assets = list.map((a) => {
    const key = String(a?.key || "");
    if (!UPLOAD_KEY.test(key) || seen.has(key)) throw new Error("圖片資料不正確，請重新上傳");
    seen.add(key);
    if (!ASSET_ROLES.includes(a.role)) throw new Error("請幫每張圖選用途（牆面、地板…）");
    return { key, role: a.role, note: clean(a.note, 60) };
  });
  const plans = assets.filter((a) => a.role === "平面圖").length;
  if (!plans) throw new Error("請上傳平面圖");
  if (plans > 3) throw new Error("平面圖最多 3 張");
  const spaces = (Array.isArray(body.spaces) ? body.spaces : []).filter((s, i, arr) => SPACES.includes(s) && arr.indexOf(s) === i);
  if (!spaces.length) throw new Error("請選至少一個要拍的空間");
  const refs = assets.filter((a) => a.role === "風格參考").length;
  const followRef = body.followRef === true;
  if (followRef && !refs) throw new Error("選了「照參考圖」，請上傳至少一張用途是「風格參考」的圖");
  return {
    assets,
    spaces,
    style: followRef ? "照參考圖" : pick(body.style, STYLES, "不指定"),
    followRef,
    time: pick(body.time, TIMES, "中午"),
    kelvin: pickKelvin(body.kelvin),
    camera: pick(body.camera, CAMERAS, "適中"),
    opening: pick(body.opening, OPENINGS, "平面圖長出牆面家具"),
    ratio: pick(body.ratio, RATIOS, "16:9 橫式"),
  };
}
// ---------- 格局對比（同一個空間兩種格局，人物在裡面生活，A vs B） ----------
export const CMP_SPACES = ["主臥套房", "客廳", "餐廚", "客餐廚", "小套房", "兒童房", "書房", "衛浴", "玄關", "全室"];
export const CMP_REF_ROLES = ["人物參考", "風格參考", "其他"];
export const TRANSITIONS = ["VS 碎片轉場", "左右滑動", "直接切換"];
export function buildCompareFields(body) {
  const seen = new Set();
  const takeKey = (k) => {
    const key = String(k || "");
    if (!UPLOAD_KEY.test(key) || seen.has(key)) throw new Error("圖片資料不正確，請重新上傳");
    seen.add(key);
    return key;
  };
  const raw = Array.isArray(body?.layouts) ? body.layouts.slice(0, 3) : [];
  if (raw.length !== 2) throw new Error("請給兩個格局（A 和 B）");
  const layouts = raw.map((l, i) => {
    const label = "AB"[i];
    const imgs = Array.isArray(l?.images) ? l.images : [];
    if (!imgs.length) throw new Error(`請上傳格局 ${label} 的平面圖`);
    if (imgs.length > 3) throw new Error(`格局 ${label} 最多 3 張圖`);
    const action = clean(l.action, 500);
    if (!action) throw new Error(`請寫格局 ${label} 的人物動作`);
    return { label, name: clean(l.name, 40), action, images: imgs.map(takeKey) };
  });
  const rlist = Array.isArray(body.refs) ? body.refs.slice(0, 7) : [];
  if (rlist.length > 6) throw new Error("參考圖最多 6 張");
  const refs = rlist.map((r) => {
    if (!CMP_REF_ROLES.includes(r?.role)) throw new Error("請幫每張參考圖選用途");
    return { key: takeKey(r.key), role: r.role, note: clean(r.note, 60) };
  });
  const people = clean(body.people, 300);
  if (!people) throw new Error("請寫人物設定（幾個人、外型、穿著）");
  const assets = [
    ...layouts.flatMap((l) => l.images.map((key, j) => ({ key, role: `格局${l.label}`, note: j ? `參考${j}` : "平面圖" }))),
    ...refs,
  ];
  return {
    space: pick(body.space, CMP_SPACES, "主臥套房"),
    people,
    layouts,
    assets,
    style: pick(body.style, STYLES, "不指定"),
    time: pick(body.time, TIMES, "清晨"),
    kelvin: pickKelvin(body.kelvin),
    transition: pick(body.transition, TRANSITIONS, "VS 碎片轉場"),
    ending: clean(body.ending, 60) || "你選 A 還是 B？",
    ratio: pick(body.ratio, RATIOS, "9:16 直式"),
  };
}
export const BGM = ["要製作新的", "用資產庫現有的", "不需要"];
export const VOCALS = ["女聲（小玥）", "男聲（小則）", "小玥小則對唱", "不限"];

// ---------- 登入驗證（沿用 xmoto-admin 的 Cloudflare Access 做法） ----------
let jwksCache = { at: 0, keys: [] };
const b64urlToBytes = (s) => {
  s = s.replace(/-/g, "+").replace(/_/g, "/");
  while (s.length % 4) s += "=";
  return Uint8Array.from(atob(s), (c) => c.charCodeAt(0));
};
const decodePart = (s) => JSON.parse(new TextDecoder().decode(b64urlToBytes(s)));

async function getKeys(env, now) {
  if (now - jwksCache.at < 36e5 && jwksCache.keys.length) return jwksCache.keys;
  const r = await fetch(`https://${env.TEAM_DOMAIN}/cdn-cgi/access/certs`);
  if (!r.ok) throw new Error("無法取得登入憑證");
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
  try {
    header = decodePart(parts[0]);
    payload = decodePart(parts[1]);
  } catch {
    return { ok: false, reason: "登入資訊格式錯誤" };
  }
  if (header.alg !== "RS256") return { ok: false, reason: "不支援的簽章方式" };
  const keys = opts.keys ?? (await getKeys(env, now));
  const jwk = keys.find((k) => k.kid === header.kid);
  if (!jwk) return { ok: false, reason: "找不到對應的登入金鑰" };
  const key = await crypto.subtle.importKey("jwk", jwk, { name: "RSASSA-PKCS1-v1_5", hash: "SHA-256" }, false, ["verify"]);
  const valid = await crypto.subtle.verify("RSASSA-PKCS1-v1_5", key, b64urlToBytes(parts[2]), new TextEncoder().encode(`${parts[0]}.${parts[1]}`));
  if (!valid) return { ok: false, reason: "登入簽章無效" };
  const aud = Array.isArray(payload.aud) ? payload.aud : [payload.aud];
  if (!aud.includes(env.POLICY_AUD)) return { ok: false, reason: "登入對象不符" };
  if (typeof payload.exp !== "number" || payload.exp * 1e3 < now) return { ok: false, reason: "登入已過期，請重新整理" };
  if (payload.iss && payload.iss !== `https://${env.TEAM_DOMAIN}`) return { ok: false, reason: "登入來源不符" };
  const allowed = env.ALLOWED_EMAILS.split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);
  const email = String(payload.email || "").toLowerCase();
  if (!allowed.includes(email)) return { ok: false, reason: "此帳號沒有權限" };
  return { ok: true, email };
}

// ---------- 工具 ----------
const json = (data, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8", "cache-control": "no-store" } });
export const clean = (v, max) => String(v ?? "").replace(/[\u0000-\u0008\u000b-\u001f]/g, " ").trim().slice(0, max);
const nowIso = () => new Date().toISOString();
const parseList = (s) => {
  try {
    const v = JSON.parse(s || "[]");
    return Array.isArray(v) ? v : [];
  } catch {
    return [];
  }
};

export function buildRequest(body, email, now = new Date()) {
  const series = SERIES.includes(body?.series) ? body.series : null;
  if (!series) throw new Error("請選擇系列");
  const title = clean(body.title, 40);
  if (!title) throw new Error("請填標題");
  const type = body.type ? (TYPES.includes(body.type) ? body.type : null) : "影片";
  if (!type) throw new Error("工作類型不正確");
  const req = {
    type,
    series,
    title,
    topic: clean(body.topic, 500),
    length: clean(body.length, 20),
    must: clean(body.must, 300),
    avoid: clean(body.avoid, 300),
    budget: clean(body.budget, 40),
    deadline: clean(body.deadline, 40),
  };
  if (type === "影片" || type === "平面圖變實景" || type === "格局對比") {
    if (!BGM.includes(body.bgm)) throw new Error("請選擇要不要製作背景音樂");
    req.bgm = body.bgm;
  }
  if (type === "唱跳影片") req.vocal = VOCALS.includes(body.vocal) ? body.vocal : "不限";
  if (type === "平面圖變實景") Object.assign(req, buildPlanFields(body));
  if (type === "格局對比") Object.assign(req, buildCompareFields(body));
  const d = now.toISOString().slice(0, 10).replace(/-/g, "");
  const id = `${d}-${SERIES_CODE[series]}-${crypto.randomUUID().slice(0, 6)}`;
  return { id, req, email };
}

export function buildDecision(body, event) {
  const options = parseList(event.options_json);
  const decision = clean(body?.decision, 40);
  if (!decision) throw new Error("請選擇決定");
  if (options.length && !options.includes(decision)) throw new Error("選項不正確");
  return { decision, note: clean(body.note, 500) };
}

// ---------- 影片／圖片（R2，支援影片拖拉需要的 Range） ----------
async function serveMedia(request, env, key) {
  if (!/^projects\/[\w\-一-鿿]+\/[\w.\-一-鿿]+$/.test(key) && !UPLOAD_KEY.test(key)) return json({ error: "路徑不正確" }, 400);
  const range = request.headers.get("range");
  let opts = {};
  if (range) {
    const m = /^bytes=(\d*)-(\d*)$/.exec(range);
    if (m) {
      const start = m[1] ? Number(m[1]) : undefined;
      const end = m[2] ? Number(m[2]) : undefined;
      if (start !== undefined) opts.range = end !== undefined ? { offset: start, length: end - start + 1 } : { offset: start };
      else if (end !== undefined) opts.range = { suffix: end };
    }
  }
  const obj = await env.MEDIA.get(key, opts);
  if (!obj) return json({ error: "找不到檔案" }, 404);
  const h = new Headers();
  obj.writeHttpMetadata(h);
  h.set("accept-ranges", "bytes");
  h.set("cache-control", "private, max-age=3600");
  h.set("etag", obj.httpEtag);
  if (opts.range && obj.range) {
    const off = obj.range.offset ?? obj.size - obj.range.length;
    const len = obj.range.length ?? obj.size - off;
    h.set("content-range", `bytes ${off}-${off + len - 1}/${obj.size}`);
    h.set("content-length", String(len));
    return new Response(obj.body, { status: 206, headers: h });
  }
  h.set("content-length", String(obj.size));
  return new Response(obj.body, { headers: h });
}


// ---------- Email 通知：有「等你決定」的新事項就寄信（每 5 分鐘由排程檢查） ----------
const escHtml = (v) => String(v ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const emailList = (v) => String(v || "").split(",").map((s) => s.trim().toLowerCase()).filter(Boolean);

// ---------- App 有事才叫醒總監（Claude 排程任務的 API 觸發） ----------
// 每 5 分鐘（Cloudflare 免費排程）看有沒有「新交付的工作」或「老闆按了但還沒處理的決定」。
// 有新的待辦才呼叫一次；同一批待辦 90 分鐘內不重複叫，超過 90 分鐘還沒處理再叫一次。
// force：老闆在 App 按「立即叫醒總監」→ 不管時段與 90 分鐘規則，但 3 分鐘內不重複叫（避免連按）。
export async function wakeDirector(env, now = new Date(), opts = {}) {
  if (!env.CLAUDE_FIRE_URL || !env.CLAUDE_FIRE_TOKEN) return { fired: false, reason: "沒有設定叫醒網址或金鑰" };
  const hour = (now.getUTCHours() + 8) % 24; // 台灣時間
  if (!opts.force && (hour < 9 || hour > 21)) return { fired: false, reason: "不在 9～21 點" };
  const projects = (await env.DB.prepare("SELECT id FROM projects WHERE status='待接單'").all()).results;
  const events = (await env.DB.prepare(
    "SELECT id FROM events WHERE needs_decision=1 AND decision IS NOT NULL AND decision<>'已作廢' AND handled=0"
  ).all()).results;
  const keys = [...projects.map((r) => "p:" + r.id), ...events.map((r) => "e:" + r.id)];
  if (!keys.length) return { fired: false, reason: "沒有待辦" };
  const st = (await env.DB.prepare("SELECT fired_keys,fired_at FROM wake_state WHERE id=1").first()) || {};
  const before = new Set(parseList(st.fired_keys));
  const fresh = keys.filter((k) => !before.has(k));
  const stale = st.fired_at && now - new Date(st.fired_at) > 90 * 60000;
  if (opts.force) {
    const mins = st.fired_at ? (now - new Date(st.fired_at)) / 60000 : 999;
    if (mins < 3) return { fired: false, reason: `剛剛（${Math.max(1, Math.round(mins))} 分鐘內）已叫醒過，總監正在啟動，請稍等` };
  } else if (!fresh.length && !stale) return { fired: false, reason: "已叫醒過，等總監處理" };
  const text = `App 有待辦：新工作 ${projects.length} 件、老闆已決定 ${events.length} 件。`;
  let result;
  try {
    const r = await (env.FETCH || fetch)(env.CLAUDE_FIRE_URL, {
      method: "POST",
      headers: {
        authorization: "Bearer " + env.CLAUDE_FIRE_TOKEN,
        "anthropic-beta": "experimental-cc-routine-2026-04-01",
        "anthropic-version": "2023-06-01",
        "content-type": "application/json",
      },
      body: JSON.stringify({ text }),
    });
    result = r.ok ? "ok" : "HTTP " + r.status;
  } catch (e) {
    result = "連線失敗 " + String(e.message || e).slice(0, 100);
  }
  const t = now.toISOString();
  if (result === "ok") {
    await env.DB.prepare("INSERT INTO wake_state (id,fired_keys,fired_at,last_result) VALUES (1,?,?,?) ON CONFLICT(id) DO UPDATE SET fired_keys=excluded.fired_keys,fired_at=excluded.fired_at,last_result=excluded.last_result")
      .bind(JSON.stringify(keys), t, "ok " + t).run();
  } else {
    await env.DB.prepare("INSERT INTO wake_state (id,fired_keys,last_result) VALUES (1,'[]',?) ON CONFLICT(id) DO UPDATE SET last_result=excluded.last_result")
      .bind(result + " " + t).run();
  }
  return { fired: result === "ok", reason: result, keys };
}

// 老闆在「驗收」選了通過（驗收通過、通過交件…）＝整個專案完成
export function isFinalPass(kind, decision) {
  return kind === "驗收" && /通過/.test(decision || "") && !/不通過|未通過/.test(decision || "");
}

export async function notifyPending(env) {
  if (!env.EMAIL) return { sent: 0, reason: "沒有寄信設定" };
  const rows = (await env.DB.prepare(
    "SELECT e.id,e.kind,e.message,e.project_id,p.title,p.series,p.created_by FROM events e JOIN projects p ON p.id=e.project_id " +
    "WHERE e.needs_decision=1 AND e.decision IS NULL AND e.notified=0 ORDER BY e.id LIMIT 20"
  ).all()).results;
  if (!rows.length) return { sent: 0, reason: "沒有新事項" };
  const all = emailList(env.NOTIFY_EMAILS || env.ALLOWED_EMAILS);
  if (!all.length) return { sent: 0, reason: "沒有收件人" };
  const allowed = new Set([...all, ...emailList(env.ALLOWED_EMAILS)]);
  // 誰送件誰收通知：專案的送件人在名單內就只寄給他；查不到送件人才寄給全部人
  const groups = new Map();
  for (const r of rows) {
    const owner = String(r.created_by || "").trim().toLowerCase();
    const key = owner && allowed.has(owner) ? owner : "*";
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key).push(r);
  }
  const site = env.SITE_URL || "https://studio.xmotofy.com";
  let sent = 0; const errors = []; const doneIds = []; const recipients = [];
  for (const [key, list] of groups) {
    const to = key === "*" ? all : [key];
    const subject = `【AI 影片工作室】${list.length} 件等你決定：${list[0].title}${list.length > 1 ? " 等" : ""}`;
    const text = list.map((r) => `【${r.kind}】${r.series}｜${r.title}\n${r.message}\n${site}/#/p/${encodeURIComponent(r.project_id)}`).join("\n\n") +
      `\n\n打開 App 處理：${site}`;
    const html = `<div style="font-family:sans-serif;font-size:15px;line-height:1.6">` + list.map((r) =>
      `<p><b>【${escHtml(r.kind)}】${escHtml(r.series)}｜${escHtml(r.title)}</b><br>${escHtml(r.message).replace(/\n/g, "<br>")}<br>` +
      `<a href="${site}/#/p/${encodeURIComponent(r.project_id)}">打開這個專案</a></p>`).join("") +
      `<p><a href="${site}">打開 AI 影片工作室</a></p></div>`;
    let ok = 0;
    for (const addr of to) {
      try {
        await env.EMAIL.send({ from: { email: env.MAIL_FROM || "studio@xmotofy.com", name: "AI 影片工作室" }, to: addr, subject, text, html });
        ok++; recipients.push(addr);
      } catch (e) { errors.push(`${addr}: ${e.message}`); }
    }
    sent += ok;
    if (ok) doneIds.push(...list.map((r) => r.id));
  }
  if (doneIds.length) {
    await env.DB.prepare(`UPDATE events SET notified=1 WHERE id IN (${doneIds.map(() => "?").join(",")})`).bind(...doneIds).run();
  }
  if (errors.length) console.log("寄信失敗", errors);
  return { sent, items: rows.length, errors };
}

// ---------- 專案操作：停止、繼續、移到回收桶、還原、永久刪除 ----------
export const TRASHED = "已刪除";
export const ACTIONS = { stop: "停止", resume: "繼續", trash: "移到回收桶", restore: "還原", purge: "永久刪除" };

// 停止或刪除時，還沒決定、或決定了但還沒開始做的事項一律作廢，避免之後又被拿去執行
const voidOpen = (env, id, why, email, t) =>
  env.DB.prepare(
    "UPDATE events SET decision_note=CASE WHEN decision IS NULL THEN ? ELSE ?||'，原決定：'||decision END,decision='已作廢',decided_by=?,decided_at=?,handled=1 " +
    "WHERE project_id=? AND needs_decision=1 AND (decision IS NULL OR (handled=0 AND decision<>'已作廢'))"
  ).bind(why, why, email, t, id);

async function purgeMedia(env, project) {
  const keys = [];
  let cursor;
  do {
    const r = await env.MEDIA.list({ prefix: `projects/${project.id}/`, cursor });
    keys.push(...r.objects.map((o) => o.key));
    cursor = r.truncated ? r.cursor : undefined;
  } while (cursor);
  try {
    for (const a of JSON.parse(project.request_json || "{}").assets || []) if (UPLOAD_KEY.test(a?.key || "")) keys.push(a.key);
  } catch {}
  for (let i = 0; i < keys.length; i += 1000) await env.MEDIA.delete(keys.slice(i, i + 1000));
  return keys.length;
}

export async function projectAction(env, id, action, email) {
  const fail = (status, error) => ({ status, body: { error } });
  if (!Object.hasOwn(ACTIONS, action)) return fail(400, "操作不正確");
  const p = await env.DB.prepare("SELECT * FROM projects WHERE id=?").bind(id).first();
  if (!p) return fail(404, "找不到專案");
  const t = nowIso();
  const log = (message, prev = null) =>
    env.DB.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,options_json) VALUES (?,?,'老闆',?,'操作',?,?)").bind(id, t, p.stage, message, prev);
  const setStatus = (st) => env.DB.prepare("UPDATE projects SET status=?,updated_at=? WHERE id=?").bind(st, t, id);
  const inTrash = p.status === TRASHED;

  if (action === "stop") {
    if (inTrash || ["完成", "取消", "暫停"].includes(p.status)) return fail(409, `專案目前是「${p.status}」，不用停止`);
    await env.DB.batch([voidOpen(env, id, "老闆停止專案", email, t), log("老闆停止專案"), setStatus("暫停")]);
  } else if (action === "resume") {
    if (p.status !== "暫停") return fail(409, "只有暫停中的專案可以繼續");
    // 寫成一筆「老闆已決定」，總監的待辦和自動叫醒才看得到
    await env.DB.batch([
      env.DB.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,options_json,needs_decision,decision,decided_by,decided_at,notified) VALUES (?,?,'老闆',?,'決定',?,?,1,'繼續製作',?,?,1)").bind(
        id, t, p.stage, "老闆要繼續這個專案。停止時作廢的估價或確認要重新送給老闆，不可沿用舊的同意。", JSON.stringify(["繼續製作"]), email, t
      ),
      setStatus("等總監處理"),
    ]);
  } else if (action === "trash") {
    if (inTrash) return fail(409, "已經在回收桶");
    await env.DB.batch([voidOpen(env, id, "老闆刪除專案", email, t), log("老闆把專案移到回收桶", JSON.stringify([p.status])), setStatus(TRASHED)]);
  } else if (action === "restore") {
    if (!inTrash) return fail(409, "專案不在回收桶");
    const ev = await env.DB.prepare("SELECT options_json FROM events WHERE project_id=? AND kind='操作' AND options_json IS NOT NULL ORDER BY id DESC LIMIT 1").bind(id).first();
    const prev = parseList(ev?.options_json)[0];
    // 完成、取消照舊；其他一律先回到暫停，老闆按「繼續」才會動工
    await env.DB.batch([log("老闆從回收桶還原專案"), setStatus(["完成", "取消"].includes(prev) ? prev : "暫停")]);
  } else {
    if (!inTrash) return fail(409, "要先移到回收桶才能永久刪除");
    const files = await purgeMedia(env, p); // 先刪檔案：中途失敗時專案還在回收桶，可以再按一次
    await env.DB.batch([env.DB.prepare("DELETE FROM events WHERE project_id=?").bind(id), env.DB.prepare("DELETE FROM projects WHERE id=?").bind(id)]);
    return { status: 200, body: { ok: true, files } };
  }
  return { status: 200, body: { ok: true } };
}

// ---------- 主程式 ----------
export default {
  async scheduled(event, env, ctx) {
    ctx.waitUntil(Promise.all([notifyPending(env), wakeDirector(env)]));
  },
  async fetch(request, env) {
    const url = new URL(request.url);
    const icon = { "/apple-touch-icon.png": ICON_180, "/icon-512.png": ICON_512 }[url.pathname];
    if (icon) {
      return new Response(Uint8Array.from(atob(icon), (c) => c.charCodeAt(0)), {
        headers: { "content-type": "image/png", "cache-control": "public, max-age=86400" },
      });
    }
    if (url.pathname === "/manifest.webmanifest") {
      return new Response(
        JSON.stringify({ name: "AI 影片工作室", short_name: "工作室", start_url: "/", display: "standalone", background_color: "#15191b", theme_color: "#15191b", lang: "zh-Hant",
          icons: [{ src: "/apple-touch-icon.png", sizes: "180x180", type: "image/png" }, { src: "/icon-512.png", sizes: "512x512", type: "image/png" }] }),
        { headers: { "content-type": "application/manifest+json" } }
      );
    }
    const auth = await verifyAccess(request, env);
    if (!auth.ok) {
      if (url.pathname.startsWith("/api/") || url.pathname.startsWith("/media/")) return json({ error: auth.reason }, 401);
      return new Response(PAGE.replace("__MSG__", auth.reason).replace("__EMAIL__", ""), {
        status: 401,
        headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
      });
    }
    const p = url.pathname;
    try {
      if ((p === "/" || p === "/index.html") && request.method === "GET") {
        return new Response(PAGE.replace("__MSG__", "").replace("__EMAIL__", auth.email), {
          headers: { "content-type": "text/html; charset=utf-8", "cache-control": "no-store" },
        });
      }
      if (p.startsWith("/media/") && request.method === "GET") return serveMedia(request, env, decodeURIComponent(p.slice(7)));

      if (p === "/api/overview" && request.method === "GET") {
        const projects = (await env.DB.prepare("SELECT id,series,title,stage,status,credits,updated_at,json_extract(request_json,'$.type') AS type FROM projects ORDER BY updated_at DESC LIMIT 300").all()).results;
        const pending = (
          await env.DB.prepare(
            "SELECT e.id,e.project_id,e.kind,e.message,e.at,p.title FROM events e JOIN projects p ON p.id=e.project_id WHERE e.needs_decision=1 AND e.decision IS NULL ORDER BY e.id"
          ).all()
        ).results;
        return json({ email: auth.email, stages: STAGES, projects, pending });
      }
      const mProj = /^\/api\/projects\/([\w\-]+)$/.exec(p);
      if (mProj && request.method === "GET") {
        const project = await env.DB.prepare("SELECT * FROM projects WHERE id=?").bind(mProj[1]).first();
        if (!project) return json({ error: "找不到專案" }, 404);
        const events = (await env.DB.prepare("SELECT * FROM events WHERE project_id=? ORDER BY id DESC LIMIT 200").bind(mProj[1]).all()).results;
        return json({ project, events, stages: STAGES });
      }
      const mAct = /^\/api\/projects\/([\w\-]+)\/action$/.exec(p);
      if (mAct && request.method === "POST") {
        if (!request.headers.get("content-type")?.includes("application/json")) return json({ error: "格式錯誤" }, 415);
        const body = await request.json().catch(() => null);
        const r = await projectAction(env, mAct[1], String(body?.action || ""), auth.email);
        return json(r.body, r.status);
      }
      if (p === "/api/wake" && request.method === "POST") {
        // 老闆按「立即叫醒總監」：不用等每 5 分鐘的排程
        const r = await wakeDirector(env, new Date(), { force: true });
        return json({ ok: r.fired, reason: r.reason });
      }
      if (p === "/api/notify-test" && request.method === "POST") {
        // 老闆按「寄測試通知信」：立刻寄一封給自己，並回報結果（方便檢查寄信設定）
        if (!env.EMAIL) return json({ ok: false, error: "App 沒有寄信設定" }, 500);
        try {
          const r = await env.EMAIL.send({
            from: { email: env.MAIL_FROM || "studio@xmotofy.com", name: "AI 影片工作室" }, to: auth.email,
            subject: "【AI 影片工作室】測試通知信", text: "收到這封信，代表 App 的 Email 通知設定正常。",
            html: "<p>收到這封信，代表 App 的 Email 通知設定正常。</p>",
          });
          return json({ ok: true, to: auth.email, id: r?.messageId || "" });
        } catch (e) {
          return json({ ok: false, to: auth.email, error: `${e.code || ""} ${e.message}`.trim() }, 502);
        }
      }
      if (p === "/api/uploads" && request.method === "POST") {
        // 老闆上傳平面圖、材質圖：先存到 R2 的 uploads/，送出需求單時再帶上這些檔名
        const len = Number(request.headers.get("content-length") || 0);
        if (len > MAX_UPLOAD) return json({ error: "圖片太大（上限 12MB）" }, 413);
        const bytes = new Uint8Array(await request.arrayBuffer());
        if (!bytes.length) return json({ error: "沒有收到圖片" }, 400);
        if (bytes.length > MAX_UPLOAD) return json({ error: "圖片太大（上限 12MB）" }, 413);
        const ext = imageExt(bytes);
        if (!ext) return json({ error: "只能上傳 JPG、PNG、WebP 圖片" }, 415);
        const key = `uploads/${nowIso().slice(0, 10).replace(/-/g, "")}/${crypto.randomUUID()}.${ext}`;
        await env.MEDIA.put(key, bytes, { httpMetadata: { contentType: ext === "jpg" ? "image/jpeg" : "image/" + ext }, customMetadata: { by: auth.email } });
        return json({ ok: true, key });
      }
      if (p === "/api/options" && request.method === "GET") {
        return json({ cmpSpaces: CMP_SPACES, cmpRefRoles: CMP_REF_ROLES, transitions: TRANSITIONS, roles: ASSET_ROLES, spaces: SPACES, styles: STYLES, times: TIMES, kelvins: KELVINS, cameras: CAMERAS, openings: OPENINGS, ratios: RATIOS });
      }
      if (p === "/api/requests" && request.method === "POST") {
        if (!request.headers.get("content-type")?.includes("application/json")) return json({ error: "格式錯誤" }, 415);
        let r;
        try {
          r = buildRequest(await request.json(), auth.email);
        } catch (e) {
          return json({ error: e.message }, 400);
        }
        const keys = (r.req.assets || []).map((a) => a.key);
        for (const k of keys) if (!(await env.MEDIA.head(k))) return json({ error: "有圖片沒有上傳成功，請刪掉重傳" }, 400);
        const t = nowIso();
        await env.DB.batch([
          env.DB.prepare("INSERT INTO projects (id,series,title,stage,status,request_json,created_by,created_at,updated_at) VALUES (?,?,?,0,'待接單',?,?,?,?)").bind(
            r.id, r.req.series, r.req.title, JSON.stringify(r.req), auth.email, t, t
          ),
          env.DB.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,media_json) VALUES (?,?,?,0,'需求',?,?)").bind(
            r.id, t, "老闆", `交付新工作：${r.req.title}` + (keys.length ? `\n附上 ${keys.length} 張圖：` + r.req.assets.map((a) => a.role + (a.note ? `（${a.note}）` : "")).join("、") : "") +
              (r.req.layouts || []).map((l) => `\n格局 ${l.label}${l.name ? "｜" + l.name : ""}：${l.action}`).join(""),
            keys.length ? JSON.stringify(keys) : null
          ),
        ]);
        return json({ ok: true, id: r.id });
      }
      const mDec = /^\/api\/events\/(\d+)\/decision$/.exec(p);
      if (mDec && request.method === "POST") {
        if (!request.headers.get("content-type")?.includes("application/json")) return json({ error: "格式錯誤" }, 415);
        const ev = await env.DB.prepare("SELECT * FROM events WHERE id=?").bind(Number(mDec[1])).first();
        if (!ev || !ev.needs_decision) return json({ error: "這一項不需要決定" }, 404);
        if (ev.decision) return json({ error: "這一項已經決定過了" }, 409);
        let d;
        try {
          d = buildDecision(await request.json(), ev);
        } catch (e) {
          return json({ error: e.message }, 400);
        }
        const t = nowIso();
        const res = await env.DB.prepare("UPDATE events SET decision=?,decision_note=?,decided_by=?,decided_at=? WHERE id=? AND decision IS NULL")
          .bind(d.decision, d.note, auth.email, t, ev.id)
          .run();
        if (!res.meta.changes) return json({ error: "這一項已經決定過了" }, 409);
        await env.DB.batch([
          env.DB.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message) VALUES (?,?,?,?,'決定',?)").bind(
            ev.project_id, t, "老闆", ev.stage, `${ev.kind}：${d.decision}${d.note ? "（" + d.note + "）" : ""}`
          ),
          isFinalPass(ev.kind, d.decision)
            ? env.DB.prepare("UPDATE projects SET status='完成',stage=8,updated_at=? WHERE id=?").bind(t, ev.project_id)
            : env.DB.prepare("UPDATE projects SET status='等總監處理',updated_at=? WHERE id=?").bind(t, ev.project_id),
        ]);
        return json({ ok: true });
      }
      return json({ error: "找不到" }, 404);
    } catch (e) {
      return json({ error: "伺服器錯誤：" + (e.message || "未知") }, 500);
    }
  },
};
