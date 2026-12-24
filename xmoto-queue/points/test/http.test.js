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
