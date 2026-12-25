// Xmoto 車牌集點服務（Cloudflare Worker + D1 + R2）
//
// POST /api/line/command   Make 轉來的 LINE 文字。回傳 { handled, reply, images }；handled=false 代表交回原本的 AI 客服。
// POST /api/wash           店內電腦回報洗車（車牌、時間、事件編號）。
// GET  /c/<token>          已發出的優惠券圖片（給 LINE 顯示用；?p=1 是縮圖）。
// /api/admin/...           店家後台（查會員、補點、核准綁定、補券）。
//
// 金鑰都是 Worker 機密，不寫在程式碼裡：MAKE_KEY、STORE_KEY、ADMIN_KEY、LINE_TOKEN。
// PUSH_ENABLED 不是 "1" 時，所有要傳給客人的訊息只記錄在 outbox，不會真的傳出去。
import * as core from "./core.js";

const json = (data, status = 200) =>
  new Response(JSON.stringify(data), { status, headers: { "content-type": "application/json; charset=utf-8" } });

function safeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || !a || !b) return false;
  const x = new TextEncoder().encode(a);
  const y = new TextEncoder().encode(b);
  let diff = x.length ^ y.length;
  for (let i = 0; i < Math.max(x.length, y.length); i++) diff |= (x[i % x.length] || 0) ^ (y[i % y.length] || 0);
  return diff === 0;
}

const authed = (req, secret) => safeEqual(req.headers.get("x-api-key") || "", secret || "");

async function readJson(req) {
  if ((Number(req.headers.get("content-length")) || 0) > 6_000_000) return null;
  try {
    // Make 用表單格式送，客人文字裡的引號或換行才不會弄壞 JSON
    if ((req.headers.get("content-type") || "").includes("application/x-www-form-urlencoded")) {
      return Object.fromEntries(new URLSearchParams(await req.text()));
    }
    return await req.json();
  } catch {
    return null;
  }
}

function lineSender(env) {
  if (env.PUSH_ENABLED !== "1" || !env.LINE_TOKEN) return null;
  return async (to, messages) => {
    try {
      const r = await fetch("https://api.line.me/v2/bot/message/push", {
        method: "POST",
        headers: { "content-type": "application/json", authorization: `Bearer ${env.LINE_TOKEN}` },
        body: JSON.stringify({ to, messages }),
      });
      return r.ok ? { ok: true } : { ok: false, error: `${r.status} ${(await r.text()).slice(0, 300)}` };
    } catch (e) {
      return { ok: false, error: String(e) };
    }
  };
}

function b64ToBytes(s) {
  const bin = atob(s);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

async function handle(req, env, ctx) {
  const url = new URL(req.url);
  const db = env.DB;
  const cfg = core.config(env);
  const flush = () => ctx.waitUntil(core.deliverOutbox(db, lineSender(env)));

  if (req.method === "GET" && url.pathname.startsWith("/c/")) {
    const token = url.pathname.slice(3);
    if (!/^[0-9a-f]{48}$/.test(token)) return new Response("not found", { status: 404 });
    const c = await db.prepare("SELECT image_key, preview_key FROM coupons WHERE view_token = ? AND status = 'issued'").bind(token).first();
    if (!c) return new Response("not found", { status: 404 });
    const obj = await env.COUPONS.get(url.searchParams.get("p") ? c.preview_key : c.image_key);
    if (!obj) return new Response("not found", { status: 404 });
    return new Response(obj.body, {
      headers: { "content-type": obj.httpMetadata?.contentType || "image/png", "cache-control": "private, max-age=3600", "x-robots-tag": "noindex" },
    });
  }

  if (req.method !== "POST" && !(req.method === "GET" && url.pathname === "/api/admin/overview")) {
    return json({ error: "not_found" }, 404);
  }

  if (url.pathname === "/api/line/command") {
    if (!authed(req, env.MAKE_KEY)) return json({ error: "unauthorized" }, 401);
    const body = await readJson(req);
    const res = await core.handleCommand(db, cfg, body?.userId, body?.text);
    // Make 的集點分流已經避開 AI 客服，看不懂時要給提示，不能沒有回覆
    if (!res.handled && body?.mustReply === "1") Object.assign(res, { handled: true, reply: core.HELP_TEXT });
    if (res.handled && body?.replyToken) res.lineBody = core.lineReplyBody(body.replyToken, res);
    flush();
    return json(res);
  }

  if (url.pathname === "/api/wash") {
    if (!authed(req, env.STORE_KEY)) return json({ error: "unauthorized" }, 401);
    const body = await readJson(req);
    const res = await core.recordWash(db, cfg, { plate: body?.plate, washedAt: body?.washedAt, eventKey: body?.eventKey, source: "store" });
    flush();
    return json(res, res.ok ? 200 : 400);
  }

  if (url.pathname.startsWith("/api/admin/")) {
    if (!authed(req, env.ADMIN_KEY)) return json({ error: "unauthorized" }, 401);
    const action = url.pathname.slice("/api/admin/".length);
    if (action === "overview") return json(await core.overview(db));
    const body = (await readJson(req)) || {};
    let res;
    if (action === "adjust") res = await core.adjustPoints(db, cfg, body.userId, Number(body.delta), body.note);
    else if (action === "wash") res = await core.manualWash(db, cfg, body);
    else if (action === "voidwash") res = await core.voidWash(db, Number(body.washId));
    else if (action === "approve") res = await core.approveVehicle(db, Number(body.vehicleId));
    else if (action === "reject") res = await core.rejectVehicle(db, Number(body.vehicleId));
    else if (action === "fulfill") res = await core.fulfillWaiting(db, cfg);
    else if (action === "flush") res = await core.deliverOutbox(db, lineSender(env));
    else if (action === "coupon") {
      // 新增一張優惠券：code、validFrom、validTo、image（base64 PNG）、preview（base64 JPEG，1MB 以內）
      if (!body.image || !body.preview) return json({ ok: false, error: "missing_image" }, 400);
      const id = crypto.randomUUID();
      const imageKey = `coupons/${id}.png`;
      const previewKey = `coupons/${id}-preview.jpg`;
      res = await core.addCoupon(db, { code: body.code, validFrom: body.validFrom, validTo: body.validTo, imageKey, previewKey });
      if (res.ok) {
        await env.COUPONS.put(imageKey, b64ToBytes(body.image), { httpMetadata: { contentType: "image/png" } });
        await env.COUPONS.put(previewKey, b64ToBytes(body.preview), { httpMetadata: { contentType: "image/jpeg" } });
      }
    } else return json({ error: "not_found" }, 404);
    flush();
    return json(res, res.ok === false ? 400 : 200);
  }

  return json({ error: "not_found" }, 404);
}

export default {
  async fetch(req, env, ctx) {
    try {
      return await handle(req, env, ctx);
    } catch (e) {
      console.error(e);
      return json({ error: "server_error" }, 500);
    }
  },
  // 每 5 分鐘重送一次還沒送出的訊息
  async scheduled(event, env, ctx) {
    ctx.waitUntil(core.deliverOutbox(env.DB, lineSender(env)));
  },
};
