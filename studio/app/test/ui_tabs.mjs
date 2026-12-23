// 手機畫面測試：已完成分頁、停止、繼續、回收桶、還原、永久刪除（用法：node test/ui_tabs.mjs <截圖資料夾>）
import http from "node:http";
import assert from "node:assert/strict";
import { createRequire } from "node:module";
import { makeEnv, token, worker } from "./test.mjs";
const { chromium, devices } = createRequire(process.env.PW_ROOT || "/usr/lib/node_modules/")("playwright");
const OUT = process.argv[2];
const { db, env } = makeEnv();
const tok = await token("boss@example.com");
const t = new Date().toISOString();
const add = (id, title, stage, st) => db.prepare("INSERT INTO projects (id,series,title,stage,status,request_json,created_by,created_at,updated_at) VALUES (?,'小玥小則',?,?,?,'{}','boss@example.com',?,?)").run(id, title, stage, st, t, t);
add("p1", "主題曲", 4, "等你決定"); add("p2", "刷刷牙亮晶晶", 8, "完成"); add("p3", "等一首歌", 3, "暫停");
db.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,options_json,needs_decision) VALUES ('p1',?,'配音部',4,'進度','請選一首','[\"第1首\",\"第2首\"]',1)").run(t);
const server = http.createServer(async (req, res) => {
  const c = []; for await (const x of req) c.push(x);
  const r = await worker.fetch(new Request("http://127.0.0.1" + req.url, { method: req.method, headers: { ...req.headers, "cf-access-jwt-assertion": tok }, body: c.length ? Buffer.concat(c) : undefined }), env);
  res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(Buffer.from(await r.arrayBuffer()));
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch();
const page = await (await browser.newContext({ ...devices["iPhone 13"] })).newPage();
const errors = []; page.on("pageerror", (e) => errors.push(e.message));
const list = async () => (await page.locator("#plist .item b").allTextContents()).join("、");
const st = (id) => db.prepare("SELECT status FROM projects WHERE id=?").get(id)?.status;
const shot = (n) => page.screenshot({ path: `${OUT}/${n}.png`, fullPage: true });
const go = async (id) => { await page.goto("about:blank"); await page.goto(`${base}/#/p/${id}`); await page.waitForSelector("#acts button"); };
const until = async (id, want) => { for (let i = 0; i < 50 && st(id) !== want; i++) await page.waitForTimeout(50); assert.equal(st(id), want); };
await page.goto(base); await page.waitForSelector("#plist .item");
assert.equal(await list(), "主題曲、等一首歌"); await shot("1_進行中");
await page.click('[data-tab="done"]'); assert.equal(await list(), "刷刷牙亮晶晶"); await shot("2_已完成"); console.log("✅ 完成的專案移到「已完成」分頁");
await go("p1"); await page.click('[data-act="stop"]'); assert.equal(st("p1"), "等你決定"); await shot("3_停止確認");
await page.click("#actno"); assert.equal(st("p1"), "等你決定"); console.log("✅ 按「先不要」不會停止");
await page.click('[data-act="stop"]'); await page.click("#actyes"); await until("p1", "暫停"); await page.waitForSelector('[data-act="resume"]'); console.log("✅ 停止後出現「繼續專案」");
await page.click('[data-act="resume"]'); await page.click("#actyes"); await until("p1", "等總監處理"); console.log("✅ 繼續");
await go("p2"); await page.click('[data-act="trash"]'); await page.click("#actyes"); await until("p2", "已刪除"); await page.waitForSelector("#tabs");
await page.click('[data-tab="trash"]'); assert.equal(await list(), "刷刷牙亮晶晶"); await shot("4_回收桶"); console.log("✅ 刪除後進回收桶");
await go("p2"); await page.click('[data-act="restore"]'); await page.click("#actyes"); await until("p2", "完成"); await page.waitForSelector('[data-act="trash"]'); console.log("✅ 還原後回到完成");
await page.click('[data-act="trash"]'); await page.click("#actyes"); await until("p2", "已刪除"); await page.waitForSelector("#tabs");
await go("p2"); await page.click('[data-act="purge"]'); await shot("5_永久刪除確認"); await page.click("#actyes"); await until("p2", undefined); console.log("✅ 永久刪除");
// 按鈕在第一個畫面內（不用往下滑）
for (let i = 0; i < 30; i++) db.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message) VALUES ('p1',?,'x',4,'進度','很長的紀錄')").run(t);
await go("p1"); const y = (await page.locator('[data-act="trash"]').boundingBox()).y; assert.ok(y < 450, "刪除按鈕位置 " + y); await page.screenshot({ path: `${OUT}/6_專案頁按鈕在上方.png` }); console.log("✅ 紀錄很長時，刪除按鈕仍在第一個畫面");
// 批量
for (let i = 1; i <= 12; i++) add("d" + i, "完成的影片 " + i, 8, "完成");
await page.goto(base + "/#/"); await page.waitForSelector("#tabs button"); await page.click('[data-tab="done"]'); await page.click("#pickbtn");
assert.ok(await page.isDisabled('[data-bact="trash"]')); console.log("✅ 沒勾選時不能按刪除");
await page.check('[data-pick="d1"]'); await page.check('[data-pick="d2"]'); await page.screenshot({ path: `${OUT}/7_批量勾選.png` });
await page.click('[data-bact="trash"]'); await page.screenshot({ path: `${OUT}/8_批量確認.png` }); await page.click("#bno"); assert.equal(st("d1"), "完成");
await page.click('[data-bact="trash"]'); await page.click("#byes"); await page.waitForSelector("text=已移到回收桶 2 個"); assert.equal(st("d1"), "已刪除"); assert.equal(st("d2"), "已刪除"); assert.equal(st("d3"), "完成"); console.log("✅ 批量刪除 2 個，沒勾的不動");
await page.click("#pickbtn"); await page.click('[data-tab="trash"]'); assert.equal(await page.locator("#bar").count(), 0); console.log("✅ 換分頁會清掉勾選");
await page.click("#pickbtn"); await page.check('[data-pick="d1"]'); await page.click('[data-bact="restore"]'); await page.click("#byes"); await page.waitForSelector("text=已還原 1 個"); assert.equal(st("d1"), "完成"); console.log("✅ 批量還原");
await page.click('[data-tab="done"]'); await page.click("#pickbtn"); await page.click("#ball"); await page.click('[data-bact="trash"]'); await page.click("#byes"); await page.waitForSelector("text=已移到回收桶 11 個");
await page.click('[data-tab="trash"]'); await page.click("#pickbtn"); await page.click("#ball"); await page.locator('[data-pick]').last().scrollIntoViewIfNeeded(); await page.screenshot({ path: `${OUT}/9_回收桶批量.png` });
db.prepare("UPDATE projects SET status='完成' WHERE id='d5'").run(); // 模擬其中一個同時被還原
await page.click('[data-bact="purge"]'); await page.screenshot({ path: `${OUT}/10_永久刪除批量確認.png` }); await page.click("#byes"); await page.waitForSelector("text=完成 11 個，失敗 1 個");
assert.equal(st("d5"), "完成"); assert.equal(st("d6"), undefined); assert.equal(st("p1"), "等總監處理"); console.log("✅ 批量永久刪除；失敗的會列出，其他專案不動");
await page.click('[data-tab="run"]'); await page.click("#pickbtn"); await page.click('[data-nav="new"]'); await page.waitForSelector("#series"); assert.equal(await page.locator("#bar").count(), 0); console.log("✅ 離開首頁時操作列會消失");
assert.deepEqual(errors, []); console.log("✅ 畫面沒有程式錯誤");
await browser.close(); server.close();
