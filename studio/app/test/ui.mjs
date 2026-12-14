// 手機畫面測試：本機架一個伺服器（自動帶登入），用 Playwright 以 iPhone 尺寸截圖並實際點擊
import http from "node:http";
import { readFileSync } from "node:fs";
import { createRequire } from "node:module";
import { makeEnv, token, worker } from "./test.mjs";
const require = createRequire("/usr/lib/node_modules/");
const { chromium, devices } = require("playwright");
const OUT = process.argv[2];
const IMG = process.argv[3];
const { db, env } = makeEnv();
const tok = await token("boss@example.com");
const t = (m) => new Date(Date.now() - m * 60000).toISOString();
const ins = (pid, actor, stage, kind, msg, extra = {}) =>
  db.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,options_json,needs_decision,media_json) VALUES (?,?,?,?,?,?,?,?,?)")
    .run(pid, t(extra.ago ?? 5), actor, stage, kind, msg, extra.opts ? JSON.stringify(extra.opts) : null, extra.need ? 1 : 0, extra.media ? JSON.stringify(extra.media) : null);
db.prepare("INSERT INTO projects VALUES (?,?,?,?,?,?,?,?,?,?)").run("20261214-xmoto-a1b2c3", "XMOTO", "天冷也要洗車", 3, "等你決定", JSON.stringify({ topic: "冬天騎車很冷，洗車 3 分鐘就好", length: "15 秒", must: "男店長、女店長" }), "FUN 0 點（待確認 120 點）", "boss@example.com", t(300), t(3));
db.prepare("INSERT INTO projects VALUES (?,?,?,?,?,?,?,?,?,?)").run("20261213-xyxz-d4e5f6", "小玥小則", "學刷牙（幼兒版）", 7, "等你決定", "{}", "FUN 180 點、產圖 6 張", "boss@example.com", t(3000), t(30));
db.prepare("INSERT INTO projects VALUES (?,?,?,?,?,?,?,?,?,?)").run("20261210-xyxz-777777", "小玥小則", "下雨天的紙船", 8, "完成", "{}", "FUN 210 點", "boss@example.com", t(9000), t(5000));
ins("20261214-xmoto-a1b2c3", "老闆", 0, "需求", "交付新工作：天冷也要洗車", { ago: 300 });
ins("20261214-xmoto-a1b2c3", "企劃部", 1, "進度", "企劃書完成：開場女店長搓手喊冷，男店長推薦 3 分鐘洗車", { ago: 200 });
ins("20261214-xmoto-a1b2c3", "編劇部", 2, "進度", "分鏡完成：4 鏡，共 15 秒", { ago: 120, media: ["projects/20261214-xmoto-a1b2c3/分鏡.jpg"] });
ins("20261214-xmoto-a1b2c3", "美術部", 3, "估價", "FUN 4 鏡 × 約 30 點 = 約 120 點\n產圖 2 張（ChatGPT 訂閱，不另外收費）\n聲音素材：女店長＋男店長，共 2 檔、9.7 秒 ✅", { ago: 3, need: true, opts: ["同意", "不同意"] });
ins("20261213-xyxz-d4e5f6", "品管部", 7, "驗收", "成品完成：32 秒、16:9。品管 7 項全部通過。", { ago: 30, need: true, opts: ["通過", "退回"], media: ["projects/20261213-xyxz-d4e5f6/成品.mp4", "projects/20261213-xyxz-d4e5f6/鏡01.jpg", "projects/20261213-xyxz-d4e5f6/鏡02.jpg"] });
const img = readFileSync(IMG);
for (const k of ["projects/20261214-xmoto-a1b2c3/分鏡.jpg", "projects/20261213-xyxz-d4e5f6/鏡01.jpg", "projects/20261213-xyxz-d4e5f6/鏡02.jpg"]) await env.MEDIA.put(k, img, { httpMetadata: { contentType: "image/jpeg" } });
await env.MEDIA.put("projects/20261213-xyxz-d4e5f6/成品.mp4", Buffer.alloc(10), { httpMetadata: { contentType: "video/mp4" } });

const server = http.createServer(async (req, res) => {
  const chunks = []; for await (const c of req) chunks.push(c);
  const h = { ...req.headers, "cf-access-jwt-assertion": tok };
  const r = await worker.fetch(new Request("http://127.0.0.1" + req.url, { method: req.method, headers: h, body: chunks.length ? Buffer.concat(chunks) : undefined }), env);
  res.writeHead(r.status, Object.fromEntries(r.headers)); res.end(Buffer.from(await r.arrayBuffer()));
}).listen(0);
const base = `http://127.0.0.1:${server.address().port}`;
const browser = await chromium.launch();
const ctx = await browser.newContext({ ...devices["iPhone 13"] });
const page = await ctx.newPage();
const errors = []; page.on("pageerror", (e) => errors.push(e.message)); page.on("console", (m) => m.type() === "error" && !m.text().includes("Failed to load resource") && errors.push(m.text()));
await page.goto(base + "/"); await page.waitForSelector(".item");
await page.screenshot({ path: `${OUT}/1_首頁.png`, fullPage: true });
await page.click("text=天冷也要洗車 >> nth=0"); await page.waitForSelector(".ev");
await page.click('[data-opt="同意"]'); await page.fill("textarea", "預算內，可以開始");
await page.screenshot({ path: `${OUT}/2_估價審核.png`, fullPage: true });
await page.click("text=送出決定"); await page.waitForSelector("text=已決定：同意", { timeout: 5000 });
await page.screenshot({ path: `${OUT}/3_送出後.png`, fullPage: true });
await page.goto(base + "/#/p/20261213-xyxz-d4e5f6"); await page.waitForSelector("video");
await page.screenshot({ path: `${OUT}/4_驗收.png`, fullPage: true });
await page.click(".media img"); await page.waitForSelector(".lb img");
await page.screenshot({ path: `${OUT}/4b_看大圖.png` });
await page.click(".lb button"); console.log("大圖關閉後還在專案頁：", (await page.locator(".lb").count()) === 0 && page.url().includes("#/p/"));
await page.goto(base + "/#/new"); await page.waitForSelector("#series");
await page.selectOption("#series", "小玥小則"); await page.fill("#title", "學洗手"); await page.fill("#length", "30 秒");
await page.click("#send"); await page.waitForSelector("text=工作紀錄", { timeout: 5000 });
await page.screenshot({ path: `${OUT}/5_交付後.png`, fullPage: true });
const ev = db.prepare("SELECT decision,decision_note FROM events WHERE kind='估價'").get();
console.log("資料庫裡的決定：", ev.decision, "／", ev.decision_note);
console.log("新專案：", db.prepare("SELECT title,status FROM projects WHERE title='學洗手'").get());
console.log("畫面錯誤：", errors.length ? errors : "無");
await browser.close(); server.close();
