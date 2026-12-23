// 本機測試：用 Node 內建 SQLite 模擬 D1、用記憶體模擬 R2、自己簽登入憑證，實際呼叫 Worker
import { DatabaseSync } from "node:sqlite";
import { readFileSync } from "node:fs";
import assert from "node:assert/strict";
import worker, { verifyAccess, notifyPending, wakeDirector } from "../src/index.js";

export function makeEnv(allowed = "boss@example.com,staff@example.com") {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("../schema.sql", import.meta.url), "utf8"));
  const stmt = (sql, args = []) => ({
    bind: (...a) => stmt(sql, a),
    all: async () => ({ results: db.prepare(sql).all(...args) }),
    first: async () => db.prepare(sql).get(...args) ?? null,
    run: async () => ({ meta: { changes: Number(db.prepare(sql).run(...args).changes) } }),
  });
  const store = new Map();
  const MEDIA = {
    put: async (k, v, o) => store.set(k, { data: Buffer.from(v), type: o?.httpMetadata?.contentType }),
    list: async ({ prefix, cursor }) => {
      const all = [...store.keys()].filter((k) => k.startsWith(prefix)).sort(), at = Number(cursor || 0); // 每頁 2 筆，測分頁
      return { objects: all.slice(at, at + 2).map((key) => ({ key })), truncated: at + 2 < all.length, cursor: String(at + 2) };
    },
    delete: async (ks) => { for (const k of [].concat(ks)) store.delete(k); },
    head: async (k) => (store.has(k) ? { size: store.get(k).data.length } : null),
    get: async (k, opts = {}) => {
      const o = store.get(k);
      if (!o) return null;
      let data = o.data, range;
      if (opts.range) {
        const off = opts.range.offset ?? o.data.length - opts.range.suffix;
        const len = opts.range.length ?? o.data.length - off;
        data = o.data.subarray(off, off + len);
        range = { offset: off, length: len };
      }
      return { body: data, size: o.data.length, range, httpEtag: '"x"', writeHttpMetadata: (h) => o.type && h.set("content-type", o.type) };
    },
  };
  return {
    db,
    env: {
      DB: { prepare: (sql) => stmt(sql), batch: async (list) => { for (const s of list) await s.run(); } },
      MEDIA,
      TEAM_DOMAIN: "team.example.com",
      POLICY_AUD: "aud123",
      ALLOWED_EMAILS: allowed,
    },
  };
}

// 產生登入憑證（RS256）並攔截取憑證的網路請求
const kp = await crypto.subtle.generateKey({ name: "RSASSA-PKCS1-v1_5", modulusLength: 2048, publicExponent: new Uint8Array([1, 0, 1]), hash: "SHA-256" }, true, ["sign", "verify"]);
const pub = { ...(await crypto.subtle.exportKey("jwk", kp.publicKey)), kid: "k1" };
globalThis.fetch = async (u) => {
  if (String(u).endsWith("/cdn-cgi/access/certs")) return new Response(JSON.stringify({ keys: [pub] }));
  throw new Error("測試中不應連外：" + u);
};
const b64u = (b) => Buffer.from(b).toString("base64url");
export async function token(email, { aud = "aud123", exp = Date.now() / 1000 + 3600 } = {}) {
  const h = b64u(JSON.stringify({ alg: "RS256", kid: "k1" }));
  const p = b64u(JSON.stringify({ email, aud: [aud], exp, iss: "https://team.example.com" }));
  const sig = await crypto.subtle.sign("RSASSA-PKCS1-v1_5", kp.privateKey, new TextEncoder().encode(`${h}.${p}`));
  return `${h}.${p}.${b64u(new Uint8Array(sig))}`;
}
export { worker };

async function call(env, path, { email = "boss@example.com", method = "GET", body, raw, headers = {}, tok } = {}) {
  const h = { ...headers };
  if (email) h["Cf-Access-Jwt-Assertion"] = tok ?? (await token(email));
  if (body) h["content-type"] = "application/json";
  const r = await worker.fetch(new Request("https://studio.test" + path, { method, headers: h, body: raw ?? (body ? JSON.stringify(body) : undefined) }), env);
  const ct = r.headers.get("content-type") || "";
  return { status: r.status, headers: r.headers, data: ct.includes("json") ? await r.json() : await r.text() };
}

if (import.meta.url === `file://${process.argv[1]}`) {
  let n = 0;
  const ok = (name) => console.log(`✅ ${++n}. ${name}`);
  const { db, env } = makeEnv();

  // 登入
  assert.equal((await call(env, "/api/overview", { email: null })).status, 401); ok("沒登入 → 擋下");
  assert.equal((await call(env, "/api/overview", { email: "hacker@example.com" })).status, 401); ok("不在名單的信箱 → 擋下");
  assert.equal((await call(env, "/api/overview", { tok: await token("boss@example.com", { aud: "別的" }) })).status, 401); ok("登入對象不符 → 擋下");
  assert.equal((await call(env, "/api/overview", { tok: await token("boss@example.com", { exp: 1 }) })).status, 401); ok("登入過期 → 擋下");
  assert.equal((await call(env, "/api/overview", { tok: (await token("boss@example.com")).slice(0, -4) + "AAAA" })).status, 401); ok("簽章被竄改 → 擋下");
  assert.equal((await call(env, "/api/overview", { email: "STAFF@example.com" })).status, 200); ok("第二組帳號（大小寫不同）→ 可登入");
  const page = await call(env, "/", { email: null });
  assert.equal(page.status, 401); assert.match(page.data, /請先登入/); ok("沒登入看首頁 → 顯示「請先登入」");

  // 交付工作
  assert.equal((await call(env, "/api/requests", { method: "POST", body: { series: "別的", title: "x" } })).status, 400); ok("系列錯誤 → 拒絕");
  assert.equal((await call(env, "/api/requests", { method: "POST", body: { series: "XMOTO", title: "" } })).status, 400); ok("沒標題 → 拒絕");
  const r1 = await call(env, "/api/requests", { method: "POST", body: { series: "XMOTO", bgm: "不需要", title: "天冷也要洗車", topic: "<script>alert(1)</script>", length: "15 秒" } });
  assert.equal(r1.status, 200); const pid = r1.data.id; assert.match(pid, /^\d{8}-xmoto-[0-9a-f]{6}$/); ok("交付新工作 → 建立專案 " + pid);
  let ov = await call(env, "/api/overview");
  assert.equal(ov.data.projects.length, 1); assert.equal(ov.data.projects[0].status, "待接單"); assert.equal(ov.data.pending.length, 0); ok("首頁看得到新專案（待接單）");

  // 唱跳影片
  assert.equal((await call(env, "/api/requests", { method: "POST", body: { type: "背景音樂", series: "小玥小則", title: "x" } })).status, 400); ok("工作類型錯誤（背景音樂已不是單獨類型）→ 拒絕");
  const song = await call(env, "/api/requests", { method: "POST", body: { type: "唱跳影片", series: "小玥小則", title: "小玥小則刷牙歌", topic: "教小朋友刷牙，輕快可愛", vocal: "小玥小則對唱", length: "60 秒" } });
  assert.equal(song.status, 200);
  let req = JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(song.data.id).request_json);
  assert.equal(req.type, "唱跳影片"); assert.equal(req.vocal, "小玥小則對唱"); assert.equal(req.topic, "教小朋友刷牙，輕快可愛"); ok("唱跳影片 → 存下方向、誰來唱");
  assert.equal((await call(env, "/api/requests", { method: "POST", body: { series: "小玥小則", title: "沒選音樂" } })).status, 400); ok("影片沒選背景音樂 → 拒絕，請老闆選");
  const v2 = await call(env, "/api/requests", { method: "POST", body: { series: "小玥小則", title: "學洗手", bgm: "要製作新的", vocal: "男聲（小則）" } });
  req = JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(v2.data.id).request_json);
  assert.equal(req.type, "影片"); assert.equal(req.bgm, "要製作新的"); assert.equal(req.vocal, undefined); ok("小玥小則影片 → 存下背景音樂選擇，不存人聲欄位");
  ov = await call(env, "/api/overview");
  assert.deepEqual(ov.data.projects.map((p) => p.type).sort(), ["唱跳影片", "影片", "影片"].sort()); ok("首頁清單帶出工作類型");
  db.prepare("DELETE FROM events WHERE project_id IN (?,?)").run(song.data.id, v2.data.id);
  db.prepare("DELETE FROM projects WHERE id IN (?,?)").run(song.data.id, v2.data.id);

  // 平面圖變實景：上傳平面圖、材質圖，選色調等細節
  {
    const jpg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4]);
    const png = Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0]);
    const up = async (raw, ct = "image/jpeg", email) => call(env, "/api/uploads", { method: "POST", raw, headers: { "content-type": ct }, email });
    assert.equal((await up(jpg, "image/jpeg", null)).status, 401); ok("沒登入不能上傳圖片");
    assert.equal((await up(Buffer.from("<html>不是圖片</html>"), "image/jpeg")).status, 415); ok("假裝成圖片的檔案 → 拒絕");
    assert.equal((await up(Buffer.alloc(0))).status, 400); ok("空檔案 → 拒絕");
    assert.equal((await up(Buffer.concat([jpg, Buffer.alloc(13 * 1024 * 1024)]))).status, 413); ok("超過 12MB → 拒絕");
    const u1 = await up(jpg), u2 = await up(png, "image/png"), u3 = await up(jpg);
    assert.equal(u1.status, 200); assert.match(u1.data.key, /^uploads\/\d{8}\/[0-9a-f-]{36}\.jpg$/); assert.match(u2.data.key, /\.png$/); ok("上傳 JPG、PNG → 存到 R2 uploads/");
    assert.equal((await call(env, "/media/" + u1.data.key)).status, 200); ok("上傳的圖在 App 看得到");
    const opt = await call(env, "/api/options");
    assert.ok(opt.data.roles.includes("風格參考") && opt.data.times.includes("黃昏") && opt.data.kelvins.includes("3000K 暖白")); ok("表單選項（用途、時段、燈光色溫…）由後端提供");
    const base = { type: "平面圖變實景", series: "日常所", title: "林宅 3 房 2 廳", bgm: "不需要", spaces: ["客廳", "主臥"] };
    const assets = [{ key: u1.data.key, role: "平面圖", note: "1F" }, { key: u2.data.key, role: "牆面", note: "客廳主牆" }, { key: u3.data.key, role: "地板" }];
    const bad = async (body, re, name) => { const r = await call(env, "/api/requests", { method: "POST", body }); assert.equal(r.status, 400); assert.match(r.data.error, re); ok(name); };
    await bad({ ...base, assets: assets.slice(1) }, /平面圖/, "沒有平面圖 → 拒絕");
    await bad({ ...base, assets, spaces: [] }, /空間/, "沒選空間 → 拒絕");
    await bad({ ...base, assets: [...assets.slice(0, 2), { key: u3.data.key, role: "亂填" }] }, /用途/, "圖片用途不在清單 → 拒絕");
    await bad({ ...base, assets: [...assets, { key: "projects/別人/秘密.jpg", role: "牆面" }] }, /重新上傳/, "偷塞其他路徑 → 拒絕");
    await bad({ ...base, assets: [...assets, { key: "uploads/20261216/00000000-0000-0000-0000-000000000000.jpg", role: "牆面" }] }, /沒有上傳成功/, "沒上傳過的檔名 → 拒絕");
    await bad({ ...base, bgm: undefined, assets }, /背景音樂/, "沒選背景音樂 → 拒絕");
    const ok1 = await call(env, "/api/requests", { method: "POST", body: { ...base, assets, style: "北歐", time: "黃昏", kelvin: "2700K 暖黃", camera: "極速 FPV（快慢變速）", opening: "平面圖長出牆面家具", ratio: "9:16 直式", spaces: ["主臥", "客廳", "客廳", "外星"] } });
    assert.equal(ok1.status, 200); assert.match(ok1.data.id, /^\d{8}-nan-[0-9a-f]{6}$/); ok("日常所平面圖變實景 → 建立專案 " + ok1.data.id);
    const rq = JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(ok1.data.id).request_json);
    assert.deepEqual(rq.spaces, ["主臥", "客廳"]); assert.equal(rq.time, "黃昏"); assert.equal(rq.kelvin, "2700K 暖黃"); assert.equal(rq.ratio, "9:16 直式");
    assert.equal(rq.followRef, false); assert.equal(rq.style, "北歐"); assert.equal(rq.assets.length, 3); assert.equal(rq.assets[1].note, "客廳主牆");
    ok("存下空間、時段、燈光色溫、比例、風格");
    const ev = db.prepare("SELECT message,media_json FROM events WHERE project_id=?").get(ok1.data.id);
    assert.equal(JSON.parse(ev.media_json).length, 3); assert.match(ev.message, /平面圖（1F）、牆面（客廳主牆）、地板/); ok("交付紀錄附上 3 張圖與用途，總監看得到");
    const df = await call(env, "/api/requests", { method: "POST", body: { ...base, assets: [assets[0]], style: "外星風", time: "半夜", kelvin: "99999K" } });
    const rq2 = JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(df.data.id).request_json);
    assert.equal(rq2.style, "不指定"); assert.equal(rq2.time, "中午"); assert.equal(rq2.kelvin, "3000K 暖白"); ok("沒選或亂填的項目用預設值（不指定風格、中午、3000K）");
    const ck = await call(env, "/api/requests", { method: "POST", body: { ...base, assets: [assets[0]], kelvin: "3500" } });
    assert.equal(JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(ck.data.id).request_json).kelvin, "3500K（自訂）");
    const ck2 = await call(env, "/api/requests", { method: "POST", body: { ...base, assets: [assets[0]], kelvin: "1500" } });
    assert.equal(JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(ck2.data.id).request_json).kelvin, "3000K 暖白");
    ok("燈光色溫可自己輸入（3500 → 3500K（自訂）），超出 1800～10000 用預設 3000K");
    await bad({ ...base, assets, followRef: true }, /風格參考/, "選了照參考圖卻沒有參考圖 → 拒絕");
    const u4 = await up(jpg);
    const fr = await call(env, "/api/requests", { method: "POST", body: { ...base, assets: [...assets, { key: u4.data.key, role: "風格參考", note: "IG 收藏的客廳" }], followRef: true, style: "北歐" } });
    const rq3 = JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(fr.data.id).request_json);
    assert.equal(rq3.followRef, true); assert.equal(rq3.style, "照參考圖"); ok("照參考圖 → 風格改記「照參考圖」，存下參考圖");
    for (const id of [ok1.data.id, df.data.id, fr.data.id]) { db.prepare("DELETE FROM events WHERE project_id=?").run(id); db.prepare("DELETE FROM projects WHERE id=?").run(id); }
  }

  // 格局對比：上傳格局 A＋人物動作、格局 B＋人物動作
  {
    const jpg = Buffer.from([0xff, 0xd8, 0xff, 0xe0, 1, 2, 3, 4]);
    const up = async () => (await call(env, "/api/uploads", { method: "POST", raw: jpg, headers: { "content-type": "image/jpeg" } })).data.key;
    const [ka, ka2, kb, kr] = [await up(), await up(), await up(), await up()];
    const opt = await call(env, "/api/options");
    assert.ok(opt.data.cmpSpaces.includes("主臥套房") && opt.data.transitions.includes("VS 碎片轉場")); ok("格局對比的選項（空間、轉場）由後端提供");
    const A = { name: "乾濕分離", action: "男生起床走進浴室洗臉，\n再繞回更衣間", images: [ka, ka2] };
    const B = { name: "一條線", action: "男生穿過更衣間到浴室，回床邊依偎", images: [kb] };
    const base = { type: "格局對比", series: "日常所", title: "主臥 A vs B", bgm: "用資產庫現有的", people: "30 歲夫妻，男炭灰衣、女酒紅睡衣", layouts: [A, B] };
    const bad = async (body, re, name) => { const r = await call(env, "/api/requests", { method: "POST", body }); assert.equal(r.status, 400); assert.match(r.data.error, re); ok(name); };
    await bad({ ...base, layouts: [A] }, /兩個格局/, "只給一個格局 → 拒絕");
    await bad({ ...base, layouts: [A, { ...B, images: [] }] }, /格局 B 的平面圖/, "格局 B 沒上傳平面圖 → 拒絕");
    await bad({ ...base, layouts: [{ ...A, action: "  " }, B] }, /格局 A 的人物動作/, "格局 A 沒寫人物動作 → 拒絕");
    await bad({ ...base, people: "" }, /人物設定/, "沒寫人物設定 → 拒絕");
    await bad({ ...base, layouts: [A, { ...B, images: [ka] }] }, /重新上傳/, "同一張圖用在 A 和 B → 拒絕");
    await bad({ ...base, layouts: [A, { ...B, images: ["projects/別人/秘密.jpg"] }] }, /重新上傳/, "偷塞其他路徑 → 拒絕");
    await bad({ ...base, refs: [{ key: kr, role: "地板" }] }, /用途/, "參考圖用途不在清單 → 拒絕");
    await bad({ ...base, bgm: undefined }, /背景音樂/, "沒選背景音樂 → 拒絕");
    const r1 = await call(env, "/api/requests", { method: "POST", body: { ...base, space: "主臥套房", time: "清晨", kelvin: "3200", transition: "左右滑動", ending: "你住哪一間？", refs: [{ key: kr, role: "人物參考", note: "男主穿著" }] } });
    assert.equal(r1.status, 200); assert.match(r1.data.id, /-nan-/); ok("日常所格局對比 → 建立專案 " + r1.data.id);
    const rq = JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(r1.data.id).request_json);
    assert.equal(rq.layouts.length, 2); assert.equal(rq.layouts[0].label, "A"); assert.equal(rq.layouts[1].label, "B");
    assert.equal(rq.layouts[0].action, "男生起床走進浴室洗臉，\n再繞回更衣間"); assert.deepEqual(rq.layouts[0].images, [ka, ka2]); assert.equal(rq.layouts[1].name, "一條線");
    ok("存下格局 A、B 各自的平面圖與人物動作提示詞（保留換行）");
    assert.deepEqual(rq.assets.map((a) => a.role + "/" + a.note), ["格局A/平面圖", "格局A/參考1", "格局B/平面圖", "人物參考/男主穿著"]);
    ok("圖片也整理進素材清單（下載素材時檔名標格局A、格局B）");
    assert.equal(rq.space, "主臥套房"); assert.equal(rq.kelvin, "3200K（自訂）"); assert.equal(rq.transition, "左右滑動"); assert.equal(rq.ending, "你住哪一間？"); assert.equal(rq.ratio, "9:16 直式");
    ok("存下空間、色溫、轉場、片尾提問，比例預設 9:16 直式");
    const ev = db.prepare("SELECT media_json FROM events WHERE project_id=?").get(r1.data.id);
    assert.equal(JSON.parse(ev.media_json).length, 4); ok("交付紀錄附上 4 張圖，總監看得到");
    const msg = db.prepare("SELECT message FROM events WHERE project_id=?").get(r1.data.id).message;
    assert.match(msg, /格局 A｜乾濕分離：男生起床/); assert.match(msg, /格局 B｜一條線：男生穿過更衣間/); ok("交付紀錄寫出 A、B 的人物動作");
    const r2 = await call(env, "/api/requests", { method: "POST", body: { ...base, layouts: [{ ...A, images: [ka] }, { ...B, images: [kb] }], transition: "爆炸", space: "外星" } });
    const rq2 = JSON.parse(db.prepare("SELECT request_json FROM projects WHERE id=?").get(r2.data.id).request_json);
    assert.equal(rq2.transition, "VS 碎片轉場"); assert.equal(rq2.space, "主臥套房"); assert.equal(rq2.ending, "你選 A 還是 B？"); ok("亂填的項目用預設值（VS 碎片轉場、主臥套房、「你選 A 還是 B？」）");
    for (const id of [r1.data.id, r2.data.id]) { db.prepare("DELETE FROM events WHERE project_id=?").run(id); db.prepare("DELETE FROM projects WHERE id=?").run(id); }
  }

  // 總監回報估價（模擬總監寫入資料庫）
  db.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,options_json,needs_decision,media_json) VALUES (?,?,?,?,?,?,?,1,?)")
    .run(pid, new Date().toISOString(), "美術部", 3, "估價", "4 鏡 FUN，約 120 點", JSON.stringify(["同意", "不同意"]), JSON.stringify([`projects/${pid}/鏡01.jpg`]));
  db.prepare("UPDATE projects SET stage=3,status='等你決定' WHERE id=?").run(pid);
  ov = await call(env, "/api/overview");
  assert.equal(ov.data.pending.length, 1); assert.equal(ov.data.pending[0].kind, "估價"); ok("待你處理出現估價單");
  const evId = ov.data.pending[0].id;

  // 決定
  assert.equal((await call(env, `/api/events/${evId}/decision`, { method: "POST", body: { decision: "亂選" } })).status, 400); ok("不在選項內 → 拒絕");
  const d1 = await call(env, `/api/events/${evId}/decision`, { method: "POST", body: { decision: "同意", note: "預算內" } });
  assert.equal(d1.status, 200); ok("按「同意」→ 成功");
  assert.equal((await call(env, `/api/events/${evId}/decision`, { method: "POST", body: { decision: "不同意" } })).status, 409); ok("重複決定 → 拒絕（不會被改掉）");
  const row = db.prepare("SELECT decision,decision_note,decided_by,handled FROM events WHERE id=?").get(evId);
  assert.deepEqual({ ...row }, { decision: "同意", decision_note: "預算內", decided_by: "boss@example.com", handled: 0 }); ok("資料庫記下：誰、決定什麼、總監尚未處理");
  const pd = await call(env, `/api/projects/${pid}`);
  assert.equal(pd.data.project.status, "等總監處理"); assert.equal(pd.data.events[0].kind, "決定"); ok("專案狀態變成「等總監處理」（還沒有人在做），紀錄多一筆「決定」");
  assert.equal((await call(env, `/api/events/1/decision`, { method: "POST", body: { decision: "好" } })).status, 404); ok("不需要決定的項目 → 拒絕");

  // 驗收通過 → 專案「完成」
  for (const [opt, want] of [["驗收通過", "完成"], ["要修改", "等總監處理"]]) {
    db.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,options_json,needs_decision) VALUES (?,?,?,?,?,?,?,1)")
      .run(pid, new Date().toISOString(), "總監", 6, "驗收", "請驗收", JSON.stringify(["驗收通過", "要修改"]));
    const vid = db.prepare("SELECT max(id) m FROM events").get().m;
    assert.equal((await call(env, `/api/events/${vid}/decision`, { method: "POST", body: { decision: opt } })).status, 200);
    const pr = db.prepare("SELECT status,stage FROM projects WHERE id=?").get(pid);
    assert.equal(pr.status, want); if (want === "完成") assert.equal(pr.stage, 8);
    ok(`驗收選「${opt}」→ 專案狀態「${want}」`);
  }
  db.prepare("UPDATE projects SET stage=3,status='等總監處理' WHERE id=?").run(pid);

  // 影片／圖片
  await env.MEDIA.put(`projects/${pid}/成品.mp4`, Buffer.from("0123456789"), { httpMetadata: { contentType: "video/mp4" } });
  const full = await call(env, `/media/projects/${pid}/${encodeURIComponent("成品.mp4")}`);
  assert.equal(full.status, 200); ok("登入後可以看影片");
  const part = await call(env, `/media/projects/${pid}/${encodeURIComponent("成品.mp4")}`, { headers: { range: "bytes=2-5" } });
  assert.equal(part.status, 206); assert.equal(part.headers.get("content-range"), "bytes 2-5/10"); assert.equal(part.data, "2345"); ok("影片拖拉（Range 206）正常");
  assert.equal((await call(env, `/media/projects/${pid}/${encodeURIComponent("成品.mp4")}`, { email: null })).status, 401); ok("沒登入看影片 → 擋下");
  assert.equal((await call(env, `/media/projects%2F..%2F..%2Fsecret`)).status, 400); ok("編碼過的 .. 路徑 → 拒絕");
  assert.notEqual((await call(env, `/media/../secret`)).status, 200); ok("一般 .. 路徑 → 拿不到檔案");

  // 安全：XSS 內容原樣存起來，畫面端用 esc() 顯示
  assert.equal(JSON.parse(pd.data.project.request_json).topic, "<script>alert(1)</script>"); ok("特殊字元原樣保存（畫面會跳脫）");
  // verifyAccess 未設定時
  assert.equal((await verifyAccess(new Request("https://x"), {})).ok, false); ok("沒設定登入名單 → 一律擋下");

  // Email 通知
  {
    const { db: ndb, env: nenv } = makeEnv("Boss@Example.com, staff@example.com");
    const now = "2026-12-14T00:00:00Z";
    ndb.prepare("INSERT INTO projects(id,series,title,stage,status,created_at,updated_at) VALUES('p1','XMOTO','天冷也要洗車',3,'等你決定',?,?)").run(now, now);
    const addEv = (kind, msg, need, decision = null) => ndb.prepare("INSERT INTO events(project_id,at,actor,kind,message,needs_decision,options_json,decision) VALUES('p1',?,'美術部',?,?,?,'[\"同意\",\"不同意\"]',?)").run(now, kind, msg, need, decision);
    addEv("進度", "分鏡完成", 0); addEv("估價", "FUN 約 120 點 <b>", 1); addEv("驗收", "已決定的", 1, "同意");
    assert.equal((await notifyPending(nenv)).reason, "沒有寄信設定"); ok("沒設定寄信 → 不寄、不出錯");
    const mails = [];
    nenv.EMAIL = { send: async (m) => { mails.push(m); return { messageId: "x" }; } };
    const r1 = await notifyPending(nenv);
    assert.equal(r1.sent, 2); assert.equal(r1.items, 1); ok("有一件等你決定 → 寄給 2 個帳號");
    assert.deepEqual(mails.map((m) => m.to), ["boss@example.com", "staff@example.com"]);
    assert.match(mails[0].subject, /1 件等你決定：天冷也要洗車/); assert.match(mails[0].text, /studio\.xmotofy\.com\/#\/p\/p1/);
    assert.ok(mails[0].html.includes("&lt;b&gt;") && !mails[0].html.includes("<b>FUN")); ok("信件有標題、連結，特殊字元已跳脫");
    assert.equal((await notifyPending(nenv)).sent, 0); ok("同一件不會重複寄");
    addEv("問題", "第 3 鏡要重做嗎", 1);
    nenv.EMAIL = { send: async () => { throw new Error("E_RECIPIENT_NOT_ALLOWED"); } };
    const r3 = await notifyPending(nenv);
    assert.equal(r3.sent, 0); assert.equal(r3.errors.length, 2);
    assert.equal(ndb.prepare("SELECT notified FROM events WHERE kind='問題'").get().notified, 0); ok("寄信失敗 → 不標記，下次再寄");
    nenv.EMAIL = { send: async (m) => { if (m.to === "staff@example.com") throw new Error("未驗證"); mails.push(m); } };
    assert.equal((await notifyPending(nenv)).sent, 1); ok("其中一個信箱失敗，另一個照寄");
    // 誰送件誰收通知
    nenv.EMAIL = { send: async (m) => { mails.push(m); } };
    mails.length = 0;
    ndb.prepare("INSERT INTO projects(id,series,title,stage,status,created_by,created_at,updated_at) VALUES('p2','日常所','客廳實景','2','等你決定','Staff@Example.com',?,?)").run(now, now);
    ndb.prepare("INSERT INTO events(project_id,at,actor,kind,message,needs_decision) VALUES('p2',?,'美術部','估價','約 NT$9',1)").run(now);
    ndb.prepare("INSERT INTO projects(id,series,title,stage,status,created_by,created_at,updated_at) VALUES('p3','XMOTO','老闆的單',2,'等你決定','boss@example.com',?,?)").run(now, now);
    ndb.prepare("INSERT INTO events(project_id,at,actor,kind,message,needs_decision) VALUES('p3',?,'美術部','估價','約 NT$5',1)").run(now);
    const r4 = await notifyPending(nenv);
    assert.equal(r4.sent, 2); assert.equal(r4.items, 2);
    const toStaff = mails.filter((m) => m.to === "staff@example.com"), toBoss = mails.filter((m) => m.to === "boss@example.com");
    assert.equal(toStaff.length, 1); assert.match(toStaff[0].text, /客廳實景/); assert.ok(!toStaff[0].text.includes("老闆的單"));
    assert.equal(toBoss.length, 1); assert.match(toBoss[0].text, /老闆的單/); assert.ok(!toBoss[0].text.includes("客廳實景")); ok("誰送件誰收通知：各自只收到自己的專案");
    mails.length = 0;
    ndb.prepare("INSERT INTO projects(id,series,title,stage,status,created_by,created_at,updated_at) VALUES('p4','XMOTO','外人的單',2,'等你決定','stranger@evil.com',?,?)").run(now, now);
    ndb.prepare("INSERT INTO events(project_id,at,actor,kind,message,needs_decision) VALUES('p4',?,'美術部','估價','x',1)").run(now);
    await notifyPending(nenv);
    assert.deepEqual(mails.map((m) => m.to), ["boss@example.com", "staff@example.com"]); ok("送件人不在名單內 → 改寄給全部帳號");
    // 寄測試通知信按鈕
    const tm = [];
    nenv.EMAIL = { send: async (m) => { tm.push(m); return { messageId: "m1" }; } };
    const nt = await call(nenv, "/api/notify-test", { method: "POST" });
    assert.equal(nt.status, 200); assert.equal(nt.data.ok, true); assert.equal(tm[0].to, "boss@example.com"); ok("按「寄測試通知信」→ 寄給登入的人");
    nenv.EMAIL = { send: async () => { const e = new Error("Recipient not allowed"); e.code = "E_RECIPIENT_NOT_ALLOWED"; throw e; } };
    const nt2 = await call(nenv, "/api/notify-test", { method: "POST" });
    assert.equal(nt2.data.ok, false); assert.match(nt2.data.error, /E_RECIPIENT_NOT_ALLOWED/); ok("寄信失敗 → 畫面顯示錯誤原因");
    assert.equal((await call(nenv, "/api/notify-test", { method: "POST", email: null })).status, 401); ok("沒登入不能按");
  }
  // App 有事才叫醒總監
  {
    const { env: wenv, db: wdb } = makeEnv();
    const calls = [];
    wenv.FETCH = async (url, opt) => { calls.push({ url, opt }); return { ok: wenv._fail ? false : true, status: wenv._fail ? 500 : 200 }; };
    const noon = new Date("2026-12-14T04:00:00Z"); // 台灣 12:00
    assert.equal((await wakeDirector(wenv, noon)).reason, "沒有設定叫醒網址或金鑰"); ok("沒設定金鑰 → 不叫醒");
    wenv.CLAUDE_FIRE_URL = "https://api.example/fire"; wenv.CLAUDE_FIRE_TOKEN = "tok";
    assert.equal((await wakeDirector(wenv, noon)).reason, "沒有待辦"); assert.equal(calls.length, 0); ok("沒有待辦 → 不叫醒、不花額度");
    const t = noon.toISOString();
    wdb.prepare("INSERT INTO projects (id,series,title,stage,status,request_json,created_by,created_at,updated_at) VALUES ('p1','小玥小則','x',0,'待接單','{}','b',?,?)").run(t, t);
    assert.equal((await wakeDirector(wenv, new Date("2026-12-14T14:30:00Z"))).reason, "不在 9～21 點"); ok("晚上 22:30 → 不叫醒");
    let r = await wakeDirector(wenv, noon);
    assert.equal(r.fired, true); assert.equal(calls.length, 1);
    assert.equal(calls[0].opt.headers.authorization, "Bearer tok"); assert.equal(calls[0].opt.headers["anthropic-beta"], "experimental-cc-routine-2026-04-01");
    ok("老闆交付新工作 → 叫醒總監一次（帶金鑰與正確標頭）");
    r = await wakeDirector(wenv, new Date(noon.getTime() + 5 * 60000));
    assert.equal(r.fired, false); assert.equal(calls.length, 1); ok("5 分鐘後同一件還沒處理 → 不重複叫醒");
    wdb.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,needs_decision,decision,handled) VALUES ('p1',?,'x',1,'估價','m',1,'同意',0)").run(t);
    r = await wakeDirector(wenv, new Date(noon.getTime() + 10 * 60000));
    assert.equal(r.fired, true); assert.equal(calls.length, 2); ok("老闆又按了一個決定 → 再叫醒一次");
    wdb.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,needs_decision,decision,handled) VALUES ('p1',?,'x',1,'估價','m',1,'已作廢',0)").run(t);
    r = await wakeDirector(wenv, new Date(noon.getTime() + 15 * 60000));
    assert.equal(r.fired, false); ok("作廢的事項不會叫醒");
    r = await wakeDirector(wenv, new Date(noon.getTime() + 105 * 60000));
    assert.equal(r.fired, true); assert.equal(calls.length, 3); ok("超過 90 分鐘還沒處理 → 再叫一次（備援）");
    wdb.prepare("UPDATE projects SET status='進行中'").run(); wdb.prepare("UPDATE events SET handled=1").run();
    wdb.prepare("INSERT INTO projects (id,series,title,stage,status,request_json,created_by,created_at,updated_at) VALUES ('p2','XMOTO','y',0,'待接單','{}','b',?,?)").run(t, t);
    wenv._fail = true;
    r = await wakeDirector(wenv, new Date(noon.getTime() + 110 * 60000));
    assert.equal(r.fired, false); assert.match(r.reason, /HTTP 500/);
    wenv._fail = false;
    r = await wakeDirector(wenv, new Date(noon.getTime() + 115 * 60000));
    assert.equal(r.fired, true); ok("叫醒失敗 → 5 分鐘後自動再試");
    // 老闆按「立即叫醒總監」（force）
    const base = noon.getTime() + 115 * 60000;
    r = await wakeDirector(wenv, new Date(base + 1 * 60000), { force: true });
    assert.equal(r.fired, false); assert.match(r.reason, /請稍等/); ok("按立即叫醒：剛叫過 3 分鐘內 → 不重複叫（避免連按）");
    r = await wakeDirector(wenv, new Date(base + 4 * 60000), { force: true });
    assert.equal(r.fired, true); assert.equal(calls.length, 6); ok("按立即叫醒：同一件已叫過也會馬上再叫");
    r = await wakeDirector(wenv, new Date("2026-12-14T15:00:00Z"), { force: true });
    assert.equal(r.fired, true); ok("按立即叫醒：晚上 23 點也會叫（老闆自己按的）");
    wdb.prepare("UPDATE projects SET status='進行中'").run();
    r = await wakeDirector(wenv, new Date("2026-12-14T16:00:00Z"), { force: true });
    assert.equal(r.reason, "沒有待辦"); ok("按立即叫醒：沒有待辦 → 不叫、不花額度");
    // API 路由
    wdb.prepare("UPDATE projects SET status='待接單' WHERE id='p2'").run();
    wdb.prepare("UPDATE wake_state SET fired_at='2000-01-01T00:00:00Z'").run();
    const wr = await call(wenv, "/api/wake", { method: "POST" });
    assert.equal(wr.data.ok, true); ok("App 的 /api/wake 按鈕可以叫醒");
  }

  // 停止、繼續、回收桶、還原、永久刪除
  {
    const { db: d, env: e } = makeEnv();
    const t = new Date().toISOString();
    const add = (id, st, rq = "{}") => d.prepare("INSERT INTO projects (id,series,title,stage,status,request_json,created_by,created_at,updated_at) VALUES (?,'XMOTO','專案',3,?,?,'boss@example.com',?,?)").run(id, st, rq, t, t);
    const ev = (pid, dec, handled = 0) => Number(d.prepare("INSERT INTO events (project_id,at,actor,stage,kind,message,options_json,needs_decision,decision,decided_by,handled) VALUES (?,?,'n8n',3,'估價','m','[\"同意\"]',1,?,?,?)").run(pid, t, dec, dec && "boss@example.com", handled).lastInsertRowid);
    const act = (id, action, o = {}) => call(e, `/api/projects/${id}/action`, { method: "POST", body: { action }, ...o });
    const st = (id) => d.prepare("SELECT status FROM projects WHERE id=?").get(id)?.status;
    const E = (id) => d.prepare("SELECT * FROM events WHERE id=?").get(id);
    const upKey = "uploads/20261224/00000000-0000-0000-0000-000000000001.jpg";
    add("a1", "等你決定", JSON.stringify({ assets: [{ key: upKey }, { key: "projects/b1/x.jpg" }] })); add("b1", "完成"); add("c1", "等你決定");
    const open = ev("a1", null), agreed = ev("a1", "同意"), done = ev("a1", "同意", 1), other = ev("c1", null);
    assert.equal((await act("a1", "stop", { email: null })).status, 401); assert.equal((await act("a1", "stop", { email: "hacker@example.com" })).status, 401); ok("沒登入或不在名單 → 不能操作專案");
    assert.equal((await act("a1", "亂打")).status, 400); assert.equal((await act("a1", "constructor")).status, 400); assert.equal((await act("zz", "stop")).status, 404); ok("操作名稱錯誤、專案不存在 → 拒絕");
    assert.equal((await act("a1", "purge")).status, 409); assert.equal(st("a1"), "等你決定"); ok("沒進回收桶 → 不能直接永久刪除");
    assert.equal((await act("a1", "stop")).status, 200); assert.equal(st("a1"), "暫停"); ok("停止專案 → 狀態變暫停");
    assert.equal(E(open).decision, "已作廢"); assert.equal(E(agreed).decision, "已作廢"); assert.match(E(agreed).decision_note, /原決定：同意/); assert.equal(E(done).decision, "同意"); assert.equal(E(other).decision, null);
    ok("停止時：未決定、同意但未開始的作廢；已執行的紀錄和別的專案不動");
    assert.equal((await call(e, "/api/overview")).data.pending.length, 1); ok("停止後不再出現在待你處理");
    assert.equal((await act("a1", "stop")).status, 409); assert.equal((await act("b1", "stop")).status, 409); assert.equal((await act("b1", "resume")).status, 409); ok("重複停止、停止已完成的、繼續沒暫停的 → 拒絕");
    let fired = 0; e.CLAUDE_FIRE_URL = "x"; e.CLAUDE_FIRE_TOKEN = "y"; e.FETCH = async () => { fired++; return new Response("{}"); };
    await wakeDirector(e, new Date("2026-12-24T04:00:00Z")); assert.equal(fired, 0);
    assert.equal((await act("a1", "resume")).status, 200); assert.equal(st("a1"), "等總監處理");
    await wakeDirector(e, new Date("2026-12-24T04:05:00Z")); assert.equal(fired, 1); ok("停止後不叫醒總監；按繼續 → 進待辦並叫醒");
    assert.equal((await act("a1", "trash")).status, 200); assert.equal(st("a1"), "已刪除");
    await wakeDirector(e, new Date("2026-12-24T07:00:00Z")); assert.equal(fired, 1); ok("移到回收桶 → 待辦作廢，不再叫醒");
    assert.equal((await act("a1", "restore")).status, 200); assert.equal(st("a1"), "暫停"); ok("未完成的專案還原 → 暫停，不會自己動工");
    await act("b1", "trash"); await act("b1", "restore"); assert.equal(st("b1"), "完成"); ok("已完成的專案還原 → 仍是完成");
    for (const k of ["projects/a1/1.mp4", "projects/a1/2.jpg", "projects/a1/3.jpg", "projects/a10/1.jpg", "projects/b1/x.jpg", upKey]) await e.MEDIA.put(k, "x");
    await act("a1", "trash"); const pr = await act("a1", "purge"); assert.equal(pr.status, 200); assert.equal(pr.data.files, 4);
    assert.equal(st("a1"), undefined); assert.equal(d.prepare("SELECT count(*) n FROM events WHERE project_id='a1'").get().n, 0);
    assert.equal(await e.MEDIA.head("projects/a1/3.jpg"), null); assert.equal(await e.MEDIA.head(upKey), null); ok("永久刪除 → 專案、紀錄、圖片影片都清掉（含分頁）");
    assert.ok(await e.MEDIA.head("projects/a10/1.jpg")); assert.ok(await e.MEDIA.head("projects/b1/x.jpg")); assert.equal(st("b1"), "完成"); ok("永久刪除不會動到其他專案的檔案");
  }

  console.log(`\n全部 ${n} 項通過`);
}
