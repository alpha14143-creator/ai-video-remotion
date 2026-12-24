import { test } from "node:test";
import assert from "node:assert/strict";
import { makeDb } from "./d1shim.js";
import worker from "../src/index.js";

const env = () => ({ DB: makeDb(), MAKE_KEY: "k", PUBLIC_BASE: "https://p.example" });
const ctx = { waitUntil: (p) => p };
const post = (e, form, key = "k") =>
  worker.fetch(new Request("https://p.example/api/line/command", { method: "POST", headers: { "x-api-key": key }, body: new URLSearchParams(form) }), e, ctx);

test("Make 表單格式：綁定並回傳可直接轉送的 LINE 內容", async () => {
  const r = await (await post(env(), { userId: "U1", text: "綁定 ABC-1234", replyToken: "rt" })).json();
  const b = JSON.parse(r.lineBody);
  assert.equal(b.replyToken, "rt");
  assert.match(b.messages[0].text, /綁定成功/);
});

test("引號、換行、& 都不會出錯，且交回 AI", async () => {
  const r = await (await post(env(), { userId: "U1", text: '他說"你好"\n&多少錢=?', replyToken: "rt" })).json();
  assert.deepEqual(r, { handled: false });
});

test("金鑰錯誤拒絕", async () => assert.equal((await post(env(), { userId: "U1", text: "查點數" }, "x")).status, 401));

// Make 正式流程「車牌集點」分流用的條件（要和 Make 裡的一致）
export const ROUTE = /^(?:(?:(?:取消|解除)?綁定(?:車牌)?|集點|登記車牌)[ :：]*[A-Za-z0-9Ａ-Ｚａ-ｚ０-９ \-－]{0,12}|(?:查|查詢|我的)?點數(?:查詢)?|(?:我的|查)優惠券)$/;

test("集點分流：符合的一定有回覆", async () => {
  const e = env();
  for (const t of ["綁定 ABC-1234", "綁定ABC1234", "綁定", "綁定 ABC", "綁定 ABCDEFGH", "綁定車牌 ＡＢＣ－１２３４", "取消綁定 ABC-1234", "取消綁定", "解除綁定 ABC1234", "集點", "登記車牌 MAB-123", "查點數", "查詢點數", "點數查詢", "點數", "我的點數", "我的優惠券", "查優惠券"]) {
    assert.match(t, ROUTE);
    const r = await (await post(e, { userId: "U1", text: t, replyToken: "rt", mustReply: "1" })).json();
    assert.ok(r.handled && JSON.parse(r.lineBody).messages[0].text, t);
  }
});

test("集點分流：不搶其他訊息", () => {
  for (const t of ["排隊", "現在幾台", "我要抽獎", "我要參加抽獎", "要抽獎", "轉真人", "集點怎麼用？", "洗車多少錢", "買洗車券", "優惠券怎麼用", "點數可以換什麼", "你好"]) assert.doesNotMatch(t, ROUTE);
});
