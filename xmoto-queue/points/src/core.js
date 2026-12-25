// 集點系統核心邏輯（不含網路與 LINE 連線，方便在本機測試）
import { normalizePlate, displayPlate, findPlateInText } from "./plate.js";
import { isoNow, taipeiDate, minutesBetween } from "./time.js";

export const DEFAULTS = {
  pointsPerReward: 10, // 幾點換一張券
  minGapMinutes: 60, // 同一台車多久內重複洗只算一次
  maxPlatesPerUser: 3, // 一個 LINE 帳號最多綁幾台車
  lowStock: 3, // 當天可用的券剩這麼多張時通知店家
  publicBase: "", // 優惠券圖片網址開頭，例如 https://points.xmotofy.com
  adminUserId: "", // 店家的 LINE 使用者 ID（收補券通知），沒填就不通知
};

export function config(env = {}) {
  const num = (v, d) => (v === undefined || v === "" ? d : Number(v));
  return {
    pointsPerReward: num(env.POINTS_PER_REWARD, DEFAULTS.pointsPerReward),
    minGapMinutes: num(env.MIN_GAP_MINUTES, DEFAULTS.minGapMinutes),
    maxPlatesPerUser: num(env.MAX_PLATES_PER_USER, DEFAULTS.maxPlatesPerUser),
    lowStock: num(env.LOW_STOCK, DEFAULTS.lowStock),
    publicBase: (env.PUBLIC_BASE || DEFAULTS.publicBase).replace(/\/$/, ""),
    adminUserId: env.ADMIN_LINE_USER_ID || DEFAULTS.adminUserId,
  };
}

function randomToken() {
  const b = new Uint8Array(24);
  crypto.getRandomValues(b);
  return Array.from(b, (x) => x.toString(16).padStart(2, "0")).join("");
}

const one = (db, sql, ...args) => db.prepare(sql).bind(...args).first();
const all = async (db, sql, ...args) => (await db.prepare(sql).bind(...args).all()).results || [];
const run = (db, sql, ...args) => db.prepare(sql).bind(...args).run();

async function ensureMember(db, userId, now) {
  await run(db, "INSERT OR IGNORE INTO members (line_user_id, created_at) VALUES (?, ?)", userId, isoNow(now));
}

export async function balanceOf(db, userId) {
  const r = await one(db, "SELECT COALESCE(SUM(delta), 0) AS b FROM ledger WHERE line_user_id = ?", userId);
  return Number(r?.b || 0);
}

async function activePlates(db, userId) {
  return all(db, "SELECT plate FROM vehicles WHERE line_user_id = ? AND status = 'active' ORDER BY id", userId);
}

// ---------- 客人在 LINE 輸入的指令 ----------

export function parseCommand(text) {
  if (typeof text !== "string") return null;
  const t = text.normalize("NFKC").trim();
  if (!t) return null;
  const plate = findPlateInText(t);
  if (/(取消|解除|刪除)\s*(綁定|車牌)/.test(t)) return { type: "unbind", plate };
  // 沒有車牌的長句（例如「集點怎麼用？」）交給 AI 客服回答
  if (/(綁定|集點|登記|綁車牌)/.test(t) && (plate || t.length <= 6)) return { type: "bind", plate, raw: t };
  if (/(查|我的)?\s*點數/.test(t) && t.length <= 12) return { type: "status" };
  if (/我的\s*(優惠券|券)|查\s*(優惠券|券)/.test(t)) return { type: "coupons" };
  return null;
}

export async function handleCommand(db, cfg, userId, text, now) {
  const cmd = parseCommand(text);
  if (!cmd) return { handled: false };
  if (!userId || typeof userId !== "string") return { handled: true, reply: "無法辨識您的 LINE 帳號，請稍後再試。" };
  if (cmd.type === "bind") return { handled: true, ...(await bindPlate(db, cfg, userId, cmd.plate, now)) };
  if (cmd.type === "unbind") return { handled: true, ...(await unbindPlate(db, userId, cmd.plate, now)) };
  if (cmd.type === "status") return { handled: true, ...(await statusReply(db, cfg, userId)) };
  if (cmd.type === "coupons") return { handled: true, ...(await couponsReply(db, cfg, userId, now)) };
  return { handled: false };
}

export async function bindPlate(db, cfg, userId, plate, now) {
  if (!plate) {
    return { reply: "請輸入「綁定」加上完整車牌，例如：綁定 ABC-1234" };
  }
  const shown = displayPlate(plate);
  await ensureMember(db, userId, now);
  const existing = await one(db, "SELECT line_user_id FROM vehicles WHERE plate = ? AND status = 'active'", plate);
  if (existing && existing.line_user_id === userId) {
    return { reply: `${shown} 已經綁定在您的帳號，洗車後會自動集點。` };
  }
  const mine = await activePlates(db, userId);
  if (mine.length >= cfg.maxPlatesPerUser) {
    return { reply: `每個 LINE 帳號最多綁定 ${cfg.maxPlatesPerUser} 台車。要換車請先輸入「取消綁定 車牌」。` };
  }
  const ts = isoNow(now);
  if (existing) {
    const dup = await one(db, "SELECT id FROM vehicles WHERE plate = ? AND line_user_id = ? AND status = 'pending'", plate, userId);
    if (!dup) {
      await run(db, "INSERT INTO vehicles (plate, line_user_id, status, created_at, updated_at) VALUES (?, ?, 'pending', ?, ?)", plate, userId, ts, ts);
      if (cfg.adminUserId) {
        await queueMessage(db, cfg.adminUserId, [{ type: "text", text: `【集點】車牌 ${shown} 已有人綁定，另一個帳號也申請綁定，請到後台確認。` }], now);
      }
    }
    return { reply: `${shown} 已經被其他帳號綁定，已通知店家確認，確認後會再通知您。` };
  }
  await run(db, "INSERT INTO vehicles (plate, line_user_id, status, created_at, updated_at) VALUES (?, ?, 'active', ?, ?)", plate, userId, ts, ts);
  const bal = await balanceOf(db, userId);
  return {
    reply:
      `綁定成功：${shown}\n` +
      `之後每次洗車會自動集 1 點，集滿 ${cfg.pointsPerReward} 點自動送一張洗車優惠券。\n` +
      `目前點數：${bal} 點\n` +
      `輸入「查點數」可隨時查詢。\n` +
      `※ 本店以攝影機辨識車牌，只記錄車牌文字與洗車時間，用於集點。`,
  };
}

export async function unbindPlate(db, userId, plate, now) {
  if (!plate) return { reply: "請輸入「取消綁定」加上車牌，例如：取消綁定 ABC-1234" };
  const r = await run(
    db,
    "UPDATE vehicles SET status = 'removed', updated_at = ? WHERE plate = ? AND line_user_id = ? AND status IN ('active','pending')",
    isoNow(now), plate, userId,
  );
  if (!r.meta?.changes) return { reply: `您的帳號沒有綁定 ${displayPlate(plate)}。` };
  return { reply: `已取消綁定 ${displayPlate(plate)}。已累積的點數會保留在您的帳號。` };
}

async function statusReply(db, cfg, userId) {
  const plates = await activePlates(db, userId);
  const bal = await balanceOf(db, userId);
  if (!plates.length && bal === 0) {
    return { reply: "您還沒有綁定車牌。請輸入「綁定」加上完整車牌，例如：綁定 ABC-1234" };
  }
  const left = cfg.pointsPerReward - (bal % cfg.pointsPerReward);
  return {
    reply:
      `目前點數：${bal} 點\n` +
      `再洗 ${left} 次就送一張洗車優惠券。\n` +
      (plates.length ? `綁定車牌：${plates.map((p) => displayPlate(p.plate)).join("、")}` : "目前沒有綁定車牌。"),
  };
}

async function couponsReply(db, cfg, userId, now) {
  const today = taipeiDate(now);
  const rows = await all(
    db,
    `SELECT c.valid_to, c.view_token FROM coupons c JOIN rewards r ON r.id = c.reward_id
     WHERE r.line_user_id = ? AND c.status = 'issued' AND c.valid_to >= ? ORDER BY c.valid_to LIMIT 3`,
    userId, today,
  );
  const waiting = await one(db, "SELECT COUNT(*) AS n FROM rewards WHERE line_user_id = ? AND status = 'waiting'", userId);
  if (!rows.length) {
    return { reply: Number(waiting?.n) ? "您的優惠券正在準備中，備妥後會自動傳給您。" : "目前沒有可使用的優惠券。" };
  }
  return {
    reply: `您有 ${rows.length} 張可使用的優惠券（各張使用期限見圖片），使用時在 kiosk 選「我有來店禮券」並掃描 QR Code。`,
    images: rows.map((r) => couponImage(cfg, r.view_token)),
  };
}

function couponImage(cfg, token) {
  return { original: `${cfg.publicBase}/c/${token}`, preview: `${cfg.publicBase}/c/${token}?p=1` };
}

export const HELP_TEXT =
  "車牌格式看不懂，請再試一次。\n綁定車牌：綁定 ABC-1234\n取消綁定：取消綁定 ABC-1234\n查詢點數：查點數\n查詢優惠券：我的優惠券";

// 組成 LINE 回覆 API 的完整內容，Make 直接轉送即可（一次最多 5 則訊息）
export function lineReplyBody(replyToken, res) {
  const messages = [
    { type: "text", text: res.reply },
    ...(res.images || []).map((i) => ({ type: "image", originalContentUrl: i.original, previewImageUrl: i.preview })),
  ];
  return JSON.stringify({ replyToken, messages: messages.slice(0, 5) });
}

// ---------- 店內電腦回報洗車 ----------

export async function recordWash(db, cfg, { plate, washedAt, eventKey, source }, now) {
  const p = normalizePlate(plate || "");
  if (!p) return { ok: false, error: "bad_plate" };
  if (!eventKey || typeof eventKey !== "string" || eventKey.length > 200) return { ok: false, error: "bad_event_key" };
  const when = washedAt && !isNaN(Date.parse(washedAt)) ? new Date(washedAt).toISOString() : isoNow(now);
  const ts = isoNow(now);

  const dup = await one(db, "SELECT id, status FROM washes WHERE event_key = ?", eventKey);
  if (dup) return { ok: true, status: "duplicate", washId: dup.id };

  const owner = await one(db, "SELECT line_user_id FROM vehicles WHERE plate = ? AND status = 'active'", p);
  // 跟每一筆比，不只最後一筆：手動補登時順序不一定
  let status = owner ? "counted" : "unbound";
  const near = await all(db, "SELECT washed_at FROM washes WHERE plate = ? AND status = ?", p, status);
  if (near.some((w) => minutesBetween(w.washed_at, when) < cfg.minGapMinutes)) status = "too_soon";
  const ins = await run(
    db,
    "INSERT OR IGNORE INTO washes (event_key, plate, washed_at, source, line_user_id, status, created_at) VALUES (?, ?, ?, ?, ?, ?, ?)",
    eventKey, p, when, source || "store", owner?.line_user_id || null, status, ts,
  );
  if (!ins.meta?.changes) return { ok: true, status: "duplicate" };
  const washId = ins.meta.last_row_id;
  if (status !== "counted") return { ok: true, status, washId };

  const userId = owner.line_user_id;
  await run(db, "INSERT INTO ledger (line_user_id, delta, reason, wash_id, created_at) VALUES (?, 1, 'wash', ?, ?)", userId, washId, ts);
  const result = await settleRewards(db, cfg, userId, now);
  const bal = await balanceOf(db, userId);

  const messages = [];
  if (result.issued.length || result.waiting) {
    messages.push({ type: "text", text: `${displayPlate(p)} 洗車完成，集滿 ${cfg.pointsPerReward} 點！` });
  } else {
    const left = cfg.pointsPerReward - bal;
    messages.push({ type: "text", text: `${displayPlate(p)} 洗車完成，集點 +1\n目前 ${bal} 點，再洗 ${left} 次送一張洗車優惠券。` });
  }
  for (const c of result.issued) messages.push(...couponMessages(cfg, c));
  if (result.waiting) messages.push({ type: "text", text: "優惠券正在準備中，備妥後會自動傳給您。" });
  await queueMessage(db, userId, messages.slice(0, 5), now);
  return { ok: true, status, washId, balance: bal, issued: result.issued.map((c) => c.valid_to), waiting: result.waiting };
}

// 店長手動登記：時間不能是未來，也不能超過 31 天前
export async function manualWash(db, cfg, { plate, washedAt, eventKey }, now) {
  const age = (Date.parse(isoNow(now)) - Date.parse(washedAt || "")) / 60000;
  if (!(age >= -5 && age <= 31 * 24 * 60)) return { ok: false, error: "bad_time" };
  return recordWash(db, cfg, { plate, washedAt, eventKey, source: "manual" }, now);
}

// 記錯時取消一筆洗車；有加點的話一併扣回
export async function voidWash(db, washId, now) {
  const w = await one(db, "SELECT id, line_user_id, status FROM washes WHERE id = ?", washId);
  if (!w || w.status === "void") return { ok: false, error: "no_wash" };
  if (w.status === "counted" && (await balanceOf(db, w.line_user_id)) < 1) return { ok: false, error: "negative_balance" };
  const u = await run(db, "UPDATE washes SET status = 'void' WHERE id = ? AND status = ?", w.id, w.status);
  if (!u.meta?.changes) return { ok: false, error: "no_wash" };
  if (w.status === "counted") {
    await run(db, "INSERT INTO ledger (line_user_id, delta, reason, wash_id, note, created_at) VALUES (?, -1, 'void', ?, '取消洗車紀錄', ?)", w.line_user_id, w.id, isoNow(now));
  }
  return { ok: true };
}

function couponMessages(cfg, c) {
  const img = couponImage(cfg, c.view_token);
  return [
    { type: "image", originalContentUrl: img.original, previewImageUrl: img.preview },
    { type: "text", text: `送您一張洗車優惠券，使用期限到 ${c.valid_to}。\n使用方式：在 kiosk 選「我有來店禮券」，掃描上面的 QR Code。` },
  ];
}

// 點數滿額就扣點並發券；沒有可用的券就先記為「等待中」
async function settleRewards(db, cfg, userId, now) {
  const issued = [];
  let waiting = 0;
  for (let guard = 0; guard < 5; guard++) {
    if ((await balanceOf(db, userId)) < cfg.pointsPerReward) break;
    const ts = isoNow(now);
    const rw = await run(db, "INSERT INTO rewards (line_user_id, status, created_at) VALUES (?, 'waiting', ?)", userId, ts);
    const rewardId = rw.meta.last_row_id;
    await run(db, "INSERT INTO ledger (line_user_id, delta, reason, reward_id, created_at) VALUES (?, ?, 'reward', ?, ?)", userId, -cfg.pointsPerReward, rewardId, ts);
    const c = await assignCoupon(db, cfg, rewardId, now);
    if (c) issued.push(c);
    else waiting++;
  }
  return { issued, waiting };
}

async function assignCoupon(db, cfg, rewardId, now) {
  const today = taipeiDate(now);
  await run(db, "UPDATE coupons SET status = 'void' WHERE status = 'available' AND valid_to < ?", today);
  for (let tries = 0; tries < 3; tries++) {
    const c = await one(
      db,
      "SELECT code, valid_to FROM coupons WHERE status = 'available' AND valid_from <= ? AND valid_to >= ? ORDER BY valid_to, added_at, code LIMIT 1",
      today, today,
    );
    if (!c) {
      await notifyAdmin(db, cfg, `【集點】今天沒有可用的優惠券，有客人集滿點數在等券，請補券。`, now);
      return null;
    }
    const token = randomToken();
    const ts = isoNow(now);
    const u = await run(
      db,
      "UPDATE coupons SET status = 'issued', reward_id = ?, view_token = ?, issued_at = ? WHERE code = ? AND status = 'available'",
      rewardId, token, ts, c.code,
    );
    if (!u.meta?.changes) continue;
    await run(db, "UPDATE rewards SET status = 'issued', coupon_code = ?, issued_at = ? WHERE id = ?", c.code, ts, rewardId);
    const left = await one(
      db,
      "SELECT COUNT(*) AS n FROM coupons WHERE status = 'available' AND valid_from <= ? AND valid_to >= ?",
      today, today,
    );
    const n = Number(left?.n || 0);
    if (n === cfg.lowStock || n === 0) await notifyAdmin(db, cfg, `【集點】本期可發的優惠券剩 ${n} 張，請準備補券。`, now);
    return { code: c.code, valid_to: c.valid_to, view_token: token };
  }
  return null;
}

async function notifyAdmin(db, cfg, text, now) {
  if (!cfg.adminUserId) return;
  await queueMessage(db, cfg.adminUserId, [{ type: "text", text }], now);
}

// ---------- 訊息佇列 ----------

export async function queueMessage(db, to, messages, now) {
  await run(db, "INSERT INTO outbox (to_user, messages, status, created_at) VALUES (?, ?, 'queued', ?)", to, JSON.stringify(messages), isoNow(now));
}

// send(to, messages) 回傳 { ok, error }；沒有 send 就標記 dry_run（只記錄，不傳出去）
export async function deliverOutbox(db, send, now, limit = 20) {
  const rows = await all(db, "SELECT id, to_user, messages FROM outbox WHERE status = 'queued' ORDER BY id LIMIT ?", limit);
  let sent = 0;
  for (const r of rows) {
    if (!send) {
      await run(db, "UPDATE outbox SET status = 'dry_run' WHERE id = ?", r.id);
      continue;
    }
    const res = await send(r.to_user, JSON.parse(r.messages));
    await run(
      db,
      "UPDATE outbox SET status = ?, error = ?, sent_at = ? WHERE id = ?",
      res.ok ? "sent" : "failed", res.ok ? null : String(res.error || "").slice(0, 500), isoNow(now), r.id,
    );
    if (res.ok) sent++;
  }
  return { processed: rows.length, sent };
}

// ---------- 店家後台 ----------

export async function addCoupon(db, { code, validFrom, validTo, imageKey, previewKey }, now) {
  if (!/^[0-9A-Za-z]{4,64}$/.test(code || "")) return { ok: false, error: "bad_code" };
  if (!/^\d{4}-\d{2}-\d{2}$/.test(validFrom || "") || !/^\d{4}-\d{2}-\d{2}$/.test(validTo || "") || validFrom > validTo) {
    return { ok: false, error: "bad_dates" };
  }
  const r = await run(
    db,
    "INSERT OR IGNORE INTO coupons (code, valid_from, valid_to, image_key, preview_key, status, added_at) VALUES (?, ?, ?, ?, ?, 'available', ?)",
    code, validFrom, validTo, imageKey, previewKey, isoNow(now),
  );
  return r.meta?.changes ? { ok: true } : { ok: false, error: "duplicate" };
}

// 補券後，把等待中的兌換補發出去
export async function fulfillWaiting(db, cfg, now) {
  const rows = await all(db, "SELECT id, line_user_id FROM rewards WHERE status = 'waiting' ORDER BY id");
  let done = 0;
  for (const r of rows) {
    const c = await assignCoupon(db, cfg, r.id, now);
    if (!c) break;
    await queueMessage(db, r.line_user_id, couponMessages(cfg, c), now);
    done++;
  }
  return { waiting: rows.length, fulfilled: done };
}

export async function adjustPoints(db, cfg, userId, delta, note, now) {
  if (!Number.isInteger(delta) || delta === 0 || Math.abs(delta) > 100) return { ok: false, error: "bad_delta" };
  const m = await one(db, "SELECT line_user_id FROM members WHERE line_user_id = ?", userId);
  if (!m) return { ok: false, error: "no_member" };
  if (delta < 0 && (await balanceOf(db, userId)) + delta < 0) return { ok: false, error: "negative_balance" };
  await run(db, "INSERT INTO ledger (line_user_id, delta, reason, note, created_at) VALUES (?, ?, 'manual', ?, ?)", userId, delta, String(note || "").slice(0, 200), isoNow(now));
  const result = delta > 0 ? await settleRewards(db, cfg, userId, now) : { issued: [], waiting: 0 };
  const bal = await balanceOf(db, userId);
  const messages = [{ type: "text", text: `店家已為您${delta > 0 ? "補登" : "調整"}點數 ${delta > 0 ? "+" : ""}${delta}，目前 ${bal} 點。` }];
  for (const c of result.issued) messages.push(...couponMessages(cfg, c));
  if (result.waiting) messages.push({ type: "text", text: "優惠券正在準備中，備妥後會自動傳給您。" });
  await queueMessage(db, userId, messages.slice(0, 5), now);
  return { ok: true, balance: bal };
}

export async function approveVehicle(db, vehicleId, now) {
  const v = await one(db, "SELECT id, plate, line_user_id, status FROM vehicles WHERE id = ?", vehicleId);
  if (!v || v.status !== "pending") return { ok: false, error: "not_pending" };
  const ts = isoNow(now);
  await run(db, "UPDATE vehicles SET status = 'removed', updated_at = ? WHERE plate = ? AND status = 'active'", ts, v.plate);
  await run(db, "UPDATE vehicles SET status = 'active', updated_at = ? WHERE id = ?", ts, v.id);
  await queueMessage(db, v.line_user_id, [{ type: "text", text: `店家已確認，${displayPlate(v.plate)} 已綁定到您的帳號，之後洗車會自動集點。` }], now);
  return { ok: true };
}

export async function rejectVehicle(db, vehicleId, now) {
  const v = await one(db, "SELECT id, plate, line_user_id, status FROM vehicles WHERE id = ?", vehicleId);
  if (!v || v.status !== "pending") return { ok: false, error: "not_pending" };
  await run(db, "UPDATE vehicles SET status = 'removed', updated_at = ? WHERE id = ?", isoNow(now), v.id);
  await queueMessage(db, v.line_user_id, [{ type: "text", text: `${displayPlate(v.plate)} 的綁定申請未通過，如有疑問請聯絡店家。` }], now);
  return { ok: true };
}

export async function overview(db, now) {
  const today = taipeiDate(now);
  const members = await all(
    db,
    `SELECT m.line_user_id, m.created_at,
            (SELECT COALESCE(SUM(delta),0) FROM ledger l WHERE l.line_user_id = m.line_user_id) AS balance,
            (SELECT GROUP_CONCAT(plate) FROM vehicles v WHERE v.line_user_id = m.line_user_id AND v.status = 'active') AS plates
     FROM members m ORDER BY m.created_at DESC LIMIT 200`,
  );
  const pending = await all(db, "SELECT id, plate, line_user_id, created_at FROM vehicles WHERE status = 'pending' ORDER BY id");
  const stock = await all(db, "SELECT valid_from, valid_to, status, COUNT(*) AS n FROM coupons GROUP BY valid_from, valid_to, status ORDER BY valid_from");
  const waiting = await one(db, "SELECT COUNT(*) AS n FROM rewards WHERE status = 'waiting'");
  const washes = await all(db, `SELECT id, plate, washed_at, status,
            (SELECT COUNT(*) FROM washes x WHERE x.plate = w.plate AND x.status IN ('counted','unbound') AND x.washed_at <= w.washed_at) AS visit
     FROM washes w WHERE status != 'void' ORDER BY washed_at DESC, id DESC LIMIT 50`);
  return { today, members, pending, stock, waitingRewards: Number(waiting?.n || 0), recentWashes: washes };
}
