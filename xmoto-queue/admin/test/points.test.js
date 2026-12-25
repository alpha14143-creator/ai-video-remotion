import { test } from "node:test";
import assert from "node:assert/strict";
import { setup } from "./env.js";
import admin from "../src/index.js";

const s = await setup();
const call = (path, { body, token = s.token, type = "application/json" } = {}) =>
  admin.fetch(new Request("https://admin.example" + path, {
    method: body ? "POST" : "GET", body: body && JSON.stringify(body),
    headers: { ...(token && { "Cf-Access-Jwt-Assertion": token }), ...(body && { "content-type": type }) } }), s.env);

await s.core.handleCommand(s.DB, s.cfg, "U1", "綁定 ABC-1234");
await s.core.handleCommand(s.DB, s.cfg, "U2", "綁定 ABC-1234");

test("沒登入：頁面和資料都拒絕", async () => {
  for (const p of ["/points", "/api/points/overview"]) assert.equal((await call(p, { token: null })).status, 401);
  assert.equal((await call("/api/points/adjust", { token: null, body: { userId: "U1", delta: 5 } })).status, 401);
  assert.equal(await s.core.balanceOf(s.DB, "U1"), 0);
});
test("頁面裡沒有金鑰，程式語法正確", async () => {
  const html = await (await call("/points")).text();
  assert.ok(!html.includes("secret"));
  new Function(html.match(/<script>([\s\S]*)<\/script>/)[1]);
});
test("加點、扣點、扣成負數會擋", async () => {
  assert.equal((await (await call("/api/points/adjust", { body: { userId: "U1", delta: 3, note: "測試" } })).json()).balance, 3);
  const r = await call("/api/points/adjust", { body: { userId: "U1", delta: -5 } });
  assert.equal(r.status, 400);
  assert.match((await r.json()).error, /負數/);
});
test("非 JSON 送出、沒開放的功能都拒絕", async () => {
  assert.equal((await call("/api/points/adjust", { body: { userId: "U1", delta: 3 }, type: "text/plain" })).status, 415);
  for (const p of ["coupon", "flush", "constructor"]) assert.equal((await call("/api/points/" + p, { body: {} })).status, 404);
});
test("核准申請後車牌轉移", async () => {
  const o = await (await call("/api/points/overview")).json();
  assert.equal(o.pending.length, 1);
  assert.equal((await call("/api/points/approve", { body: { vehicleId: o.pending[0].id } })).status, 200);
  assert.equal((await (await call("/api/points/overview")).json()).members.find((m) => m.line_user_id === "U2").plates, "ABC1234");
  assert.equal((await call("/api/points/reject", { body: { vehicleId: o.pending[0].id } })).status, 400);
});
test("登記洗車、取消", async () => {
  const at = new Date(Date.now() - 60000).toISOString();
  const w = await (await call("/api/points/wash", { body: { plate: "abc-1234", washedAt: at, eventKey: "manual-1" } })).json();
  assert.equal(w.status, "counted");
  assert.equal(w.balance, 1);
  assert.equal((await call("/api/points/voidwash", { body: { washId: w.washId } })).status, 200);
  assert.equal(await s.core.balanceOf(s.DB, "U2"), 0);
  const bad = await call("/api/points/wash", { body: { plate: "12", washedAt: at, eventKey: "manual-2" } });
  assert.equal(bad.status, 400);
  assert.match((await bad.json()).error, /車牌格式/);
});
