import { test } from "node:test";
import assert from "node:assert/strict";
import { makeDb } from "./d1shim.js";
import * as core from "../src/core.js";
import { normalizePlate, displayPlate, findPlateInText } from "../src/plate.js";

const cfg = core.config({ PUBLIC_BASE: "https://points.example", ADMIN_LINE_USER_ID: "Uadmin" });
const U1 = "U1111";
const U2 = "U2222";
// 測試時間：2026-11-15（台灣時間）
const t = (min = 0) => new Date(Date.UTC(2026, 10, 15, 2, 0) + min * 60000).toISOString();

async function seedCoupons(db, n, from = "2026-11-01", to = "2026-11-30", prefix = "TEST") {
  for (let i = 1; i <= n; i++) {
    const r = await core.addCoupon(db, { code: `${prefix}${String(i).padStart(4, "0")}`, validFrom: from, validTo: to, imageKey: `k${prefix}${i}`, previewKey: `p${prefix}${i}` }, t());
    assert.ok(r.ok);
  }
}
const outbox = (db, to) => db.raw.prepare("SELECT messages FROM outbox WHERE to_user = ? ORDER BY id").all(to).map((r) => JSON.parse(r.messages));
async function wash(db, plate, min, key) {
  return core.recordWash(db, cfg, { plate, washedAt: t(min), eventKey: key || `ev-${plate}-${min}`, source: "test" }, t(min));
}

test("車牌格式", () => {
  assert.equal(normalizePlate("abc-1234"), "ABC1234");
  assert.equal(normalizePlate("ＡＢＣ－１２３４"), "ABC1234");
  assert.equal(normalizePlate("123-abc"), "123ABC");
  assert.equal(normalizePlate("ABCDEF"), null);
  assert.equal(normalizePlate("12"), null);
  assert.equal(displayPlate("ABC1234"), "ABC-1234");
  assert.equal(displayPlate("123ABC"), "123-ABC");
  assert.equal(findPlateInText("綁定 abc-1234"), "ABC1234");
  assert.equal(findPlateInText("集點ABC1234"), "ABC1234");
  assert.equal(findPlateInText("查點數"), null);
});

test("指令判斷：只接集點相關，其他交回 AI 客服", () => {
  assert.equal(core.parseCommand("綁定 ABC-1234").type, "bind");
  assert.equal(core.parseCommand("集點 ABC1234").type, "bind");
  assert.equal(core.parseCommand("集點").type, "bind");
  assert.equal(core.parseCommand("查點數").type, "status");
  assert.equal(core.parseCommand("取消綁定 ABC-1234").type, "unbind");
  assert.equal(core.parseCommand("我的優惠券").type, "coupons");
  assert.equal(core.parseCommand("集點怎麼用？可以換什麼"), null);
  assert.equal(core.parseCommand("排隊"), null);
  assert.equal(core.parseCommand("洗一次多少錢"), null);
  assert.equal(core.parseCommand("我要參加抽獎"), null);
});

test("綁定、洗 10 次、自動發券", async () => {
  const db = makeDb();
  await seedCoupons(db, 2);
  const r = await core.handleCommand(db, cfg, U1, "綁定 abc-1234", t());
  assert.ok(r.handled);
  assert.match(r.reply, /綁定成功：ABC-1234/);

  for (let i = 0; i < 9; i++) {
    const w = await wash(db, "ABC1234", i * 120);
    assert.equal(w.status, "counted");
    assert.equal(w.balance, i + 1);
  }
  const msgs = outbox(db, U1);
  assert.equal(msgs.length, 9);
  assert.match(msgs[8][0].text, /目前 9 點，再洗 1 次/);

  const last = await wash(db, "ABC-1234", 9 * 120);
  assert.equal(last.balance, 0);
  assert.deepEqual(last.issued, ["2026-11-30"]);
  const m = outbox(db, U1).at(-1);
  assert.match(m[0].text, /集滿 10 點/);
  assert.equal(m[1].type, "image");
  assert.match(m[1].originalContentUrl, /^https:\/\/points\.example\/c\/[0-9a-f]{48}$/);
  assert.match(m[2].text, /使用期限到 2026-11-30/);

  const issued = db.raw.prepare("SELECT COUNT(*) n FROM coupons WHERE status='issued'").get().n;
  assert.equal(issued, 1);
  const s = await core.handleCommand(db, cfg, U1, "查點數", t(2000));
  assert.match(s.reply, /目前點數：0 點/);
  const c = await core.handleCommand(db, cfg, U1, "我的優惠券", t(2000));
  assert.equal(c.images.length, 1);
});

test("同一台車 60 分鐘內重複洗只算一次；重送同一事件不重複給點", async () => {
  const db = makeDb();
  await core.handleCommand(db, cfg, U1, "綁定 ABC-1234", t());
  assert.equal((await wash(db, "ABC1234", 0, "e1")).status, "counted");
  assert.equal((await wash(db, "ABC1234", 0, "e1")).status, "duplicate");
  assert.equal((await wash(db, "ABC1234", 30, "e2")).status, "too_soon");
  assert.equal((await wash(db, "ABC1234", 61, "e3")).status, "counted");
  assert.equal(await core.balanceOf(db, U1), 2);
});

test("沒綁定的車牌只記錄、不給點", async () => {
  const db = makeDb();
  const w = await wash(db, "XYZ5678", 0);
  assert.equal(w.status, "unbound");
  assert.equal(db.raw.prepare("SELECT COUNT(*) n FROM outbox").get().n, 0);
});

test("車牌被別人綁過：要店家核准才轉移", async () => {
  const db = makeDb();
  await core.handleCommand(db, cfg, U1, "綁定 ABC-1234", t());
  const r = await core.handleCommand(db, cfg, U2, "綁定 ABC-1234", t(1));
  assert.match(r.reply, /其他帳號綁定/);
  assert.match(outbox(db, "Uadmin")[0][0].text, /請到後台確認/);
  assert.equal((await wash(db, "ABC1234", 5)).status, "counted");
  assert.equal(await core.balanceOf(db, U1), 1);

  const pending = db.raw.prepare("SELECT id FROM vehicles WHERE status='pending'").get();
  assert.ok((await core.approveVehicle(db, pending.id, t(10))).ok);
  await wash(db, "ABC1234", 200);
  assert.equal(await core.balanceOf(db, U2), 1);
  assert.equal(await core.balanceOf(db, U1), 1);
});

test("車牌綁定申請：店家不核准，原本的綁定不變，之後可以重新申請", async () => {
  const db = makeDb();
  await core.handleCommand(db, cfg, U1, "綁定 ABC-1234", t());
  await core.handleCommand(db, cfg, U2, "綁定 ABC-1234", t(1));
  const id = db.raw.prepare("SELECT id FROM vehicles WHERE status='pending'").get().id;
  assert.ok((await core.rejectVehicle(db, id, t(2))).ok);
  assert.equal((await core.rejectVehicle(db, id, t(3))).error, "not_pending");
  assert.match(outbox(db, U2).at(-1)[0].text, /未通過/);
  await wash(db, "ABC1234", 5);
  assert.equal(await core.balanceOf(db, U1), 1);
  assert.match((await core.handleCommand(db, cfg, U2, "綁定 ABC-1234", t(6))).reply, /其他帳號綁定/);
});

test("一個帳號最多 3 台車", async () => {
  const db = makeDb();
  for (const p of ["AAA1111", "BBB2222", "CCC3333"]) {
    assert.match((await core.handleCommand(db, cfg, U1, `綁定 ${p}`, t())).reply, /綁定成功/);
  }
  assert.match((await core.handleCommand(db, cfg, U1, "綁定 DDD4444", t())).reply, /最多綁定 3 台/);
  assert.match((await core.handleCommand(db, cfg, U1, "取消綁定 AAA-1111", t())).reply, /已取消綁定/);
  assert.match((await core.handleCommand(db, cfg, U1, "綁定 DDD4444", t())).reply, /綁定成功/);
});

test("沒有當期的券：先記等待，補券後自動補發；過期券不會發出", async () => {
  const db = makeDb();
  await seedCoupons(db, 2, "2026-10-01", "2026-10-31", "OLD"); // 已過期
  await seedCoupons(db, 1, "2026-12-01", "2026-12-31", "NEXT"); // 還沒開始
  await core.handleCommand(db, cfg, U1, "綁定 ABC-1234", t());
  for (let i = 0; i < 10; i++) await wash(db, "ABC1234", i * 120);
  assert.equal(db.raw.prepare("SELECT COUNT(*) n FROM rewards WHERE status='waiting'").get().n, 1);
  assert.equal(db.raw.prepare("SELECT COUNT(*) n FROM coupons WHERE status='void'").get().n, 2);
  assert.equal(db.raw.prepare("SELECT COUNT(*) n FROM coupons WHERE status='issued'").get().n, 0);
  assert.match(outbox(db, U1).at(-1).at(-1).text, /準備中/);
  assert.ok(outbox(db, "Uadmin").some((m) => /沒有可用的優惠券/.test(m[0].text)));

  await seedCoupons(db, 1, "2026-11-01", "2026-11-30", "NOV");
  const f = await core.fulfillWaiting(db, cfg, t(3000));
  assert.deepEqual(f, { waiting: 1, fulfilled: 1 });
  assert.equal(outbox(db, U1).at(-1)[0].type, "image");
});

test("店家手動補點，滿 10 點一樣發券", async () => {
  const db = makeDb();
  await seedCoupons(db, 1);
  await core.handleCommand(db, cfg, U1, "綁定 ABC-1234", t());
  for (let i = 0; i < 8; i++) await wash(db, "ABC1234", i * 120);
  const r = await core.adjustPoints(db, cfg, U1, 2, "車牌沒拍到補點", t(5000));
  assert.ok(r.ok);
  assert.equal(r.balance, 0);
  assert.equal(outbox(db, U1).at(-1)[1].type, "image");
  assert.equal((await core.adjustPoints(db, cfg, U1, -1, "", t())).error, "negative_balance");
});

test("訊息佇列：未開啟推播時只記錄不傳送", async () => {
  const db = makeDb();
  await core.queueMessage(db, U1, [{ type: "text", text: "hi" }], t());
  assert.deepEqual(await core.deliverOutbox(db, null, t()), { processed: 1, sent: 0 });
  assert.equal(db.raw.prepare("SELECT status FROM outbox").get().status, "dry_run");
  await core.queueMessage(db, U1, [{ type: "text", text: "hi2" }], t());
  const sent = [];
  await core.deliverOutbox(db, async (to, m) => (sent.push([to, m]), { ok: true }), t());
  assert.equal(sent.length, 1);
});

test("店家總覽", async () => {
  const db = makeDb();
  await seedCoupons(db, 3);
  await core.handleCommand(db, cfg, U1, "綁定 ABC-1234", t());
  await wash(db, "ABC1234", 0);
  const o = await core.overview(db, t());
  assert.equal(o.members[0].balance, 1);
  assert.equal(o.members[0].plates, "ABC1234");
  assert.equal(o.stock[0].n, 3);
});

test("手動登記：補登順序、時間檢查、取消", async () => {
  const db = makeDb();
  await core.handleCommand(db, cfg, U1, "綁定 ABC-1234", t());
  const m = (plate, min, key = `m${plate}${min}`) => core.manualWash(db, cfg, { plate, washedAt: t(min), eventKey: key }, t(500));
  assert.equal((await m("ABC-1234", 400)).status, "counted");
  const early = await m("abc1234", 100);
  assert.equal(early.status, "counted");
  assert.equal((await m("ABC1234", 130)).status, "too_soon");
  assert.equal((await m("ABC1234", 100, "mabc1234100")).status, "duplicate");
  assert.equal(await core.balanceOf(db, U1), 2);
  assert.equal((await m("XYZ-5678", 100)).status, "unbound");
  assert.equal((await m("XYZ-5678", 110)).status, "too_soon");
  assert.equal((await m("ABC1234", 600)).error, "bad_time");
  assert.equal((await m("ABC1234", -40 * 24 * 60)).error, "bad_time");
  assert.equal((await core.manualWash(db, cfg, { plate: "ABC1234", eventKey: "x" }, t())).error, "bad_time");
  assert.equal((await m("王小明", 100)).error, "bad_plate");
  const o = await core.overview(db, t(500));
  assert.deepEqual(o.recentWashes.filter((w) => w.plate === "ABC1234" && w.status === "counted").map((w) => w.visit), [2, 1]);
  assert.ok((await core.voidWash(db, early.washId, t(500))).ok);
  assert.equal(await core.balanceOf(db, U1), 1);
  assert.equal((await core.voidWash(db, early.washId, t(500))).error, "no_wash");
  assert.equal((await m("ABC1234", 100, "again")).status, "counted"); // 取消後可以重新登記
});
