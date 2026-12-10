// 盤中即時：抓加權指數和今天的測試交易目前的狀況，產生 data/live.json
// 用法：node stock-journal/scripts/live.js   （cron-job.org 每 5 分鐘啟動一次，台北 09:00～13:55）
//
// 資料來源（依序嘗試）：
//   1. 證交所即時報價（約 5 秒更新）—— 能不能連得上要看執行的主機
//   2. Yahoo（約延遲 20 分鐘）
// 開盤突破法的進出場：有即時報價時用每次更新的即時最高／最低／現價判斷（rt-orb.js，約 5 分鐘內通知）；
// 即時報價連不上或 09:30 附近漏掉更新時，才改用 Yahoo 的 5 分 K（延遲約 20 分鐘）。

const fs = require('fs');
const path = require('path');
const L = require('./daily-picks.js');
const A = require('./account.js');
const RT = require('./rt-orb.js');

const DATA = path.join(__dirname, '..', 'data');
const UA = { 'User-Agent': 'Mozilla/5.0', Referer: 'https://mis.twse.com.tw/stock/fibest.jsp', 'Accept-Language': 'zh-TW' };
const readJson = (f) => { try { return JSON.parse(fs.readFileSync(path.join(DATA, f), 'utf8')); } catch { return null; } };
const r2 = (v) => (v == null || !isFinite(v) ? null : +v.toFixed(2));
// 測試用：LIVE_AT=2026-12-04T10:30 會假裝是那個時間（只用到那時為止的 5 分 K）
const LIVE_AT = process.env.LIVE_AT || null;
const nowTpe = () => LIVE_AT ? `${LIVE_AT}:00.000Z` : new Date(Date.now() + 8 * 3600 * 1000).toISOString();

// ---------- 證交所即時報價 ----------
async function misQuotes(chans, tries = 2) {
  for (let i = 1; i <= tries; i++) {
    const r = await misOnce(chans);
    if (r) return r;
    if (i < tries) await new Promise((ok) => setTimeout(ok, 3000));
  }
  return null;
}
async function misOnce(chans) {
  try {
    // 先開首頁拿 cookie，再查報價
    const home = await fetch('https://mis.twse.com.tw/stock/index.jsp', { headers: UA, signal: AbortSignal.timeout(10000) });
    const cookie = (home.headers.get('set-cookie') || '').split(',').map((c) => c.split(';')[0]).join('; ');
    const url = `https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=${encodeURIComponent(chans.join('|'))}&json=1&delay=0&_=${Date.now()}`;
    const r = await fetch(url, { headers: { ...UA, Cookie: cookie }, signal: AbortSignal.timeout(10000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const j = await r.json();
    const out = {};
    for (const m of j.msgArray || []) {
      const px = parseFloat(m.z) > 0 ? parseFloat(m.z) : null; // 最近成交價（還沒成交時是 "-"）
      out[m.c] = { price: px, prev: parseFloat(m.y) || null, high: parseFloat(m.h) || null, low: parseFloat(m.l) || null,
        time: m.t || null, date: m.d || null };
    }
    console.log(`證交所即時報價：取得 ${Object.keys(out).length}／${chans.length} 筆`);
    return out;
  } catch (e) {
    console.log('證交所即時報價連不上：', e.message, e.cause ? `（${e.cause.code || e.cause.message}）` : '');
    return null;
  }
}

// ---------- Yahoo 奇摩股市即時報價（證交所連不上時的備援，即時、不延遲） ----------
async function yahooTwQuotes(stocks, today) {
  try {
    const syms = ['^TWII', ...[...stocks].map(([c, m]) => `${c}.${m === '上櫃' ? 'TWO' : 'TW'}`)];
    const url = `https://tw.stock.yahoo.com/_td-stock/api/resource/StockServices.stockList;fields=avgPrice%2Corderbook;symbols=${encodeURIComponent(syms.join(','))}`;
    const r = await fetch(url, { headers: { 'User-Agent': 'Mozilla/5.0', 'Accept-Language': 'zh-TW' }, signal: AbortSignal.timeout(15000) });
    if (!r.ok) throw new Error(`HTTP ${r.status}`);
    const v = (o) => (o && o.raw != null && isFinite(+o.raw) && +o.raw > 0 ? +o.raw : null);
    const out = {};
    for (const x of await r.json()) {
      const t = x.regularMarketTime ? new Date(new Date(x.regularMarketTime).getTime() + 8 * 3600 * 1000).toISOString() : null;
      const code = x.symbol === '^TWII' ? 't00' : String(x.symbol).split('.')[0];
      out[code] = { price: v(x.price), prev: v(x.previousClose) || v(x.regularMarketPreviousClose), high: v(x.regularMarketDayHigh), low: v(x.regularMarketDayLow),
        time: t ? t.slice(11, 19) : null, date: t ? t.slice(0, 10).replace(/-/g, '') : null };
    }
    const ok = out.t00 && out.t00.price && out.t00.date === today.replace(/-/g, '');
    console.log(`Yahoo 奇摩即時報價：取得 ${Object.keys(out).length}／${syms.length} 筆${ok ? '' : '（不是今天的資料，不使用）'}`);
    return ok ? out : null;
  } catch (e) {
    console.log('Yahoo 奇摩即時報價也連不上：', e.message);
    return null;
  }
}

// ---------- Yahoo：最新報價和今天的 5 分 K ----------
async function yahooIntraday(symbol) {
  const j = await L.getJson(`https://query1.finance.yahoo.com/v8/finance/chart/${encodeURIComponent(symbol)}?interval=5m&range=1d`);
  const res = j.chart && j.chart.result && j.chart.result[0];
  if (!res) return null;
  const m = res.meta || {}, q = res.indicators.quote[0], today = nowTpe().slice(0, 10), bars = [];
  (res.timestamp || []).forEach((t, i) => {
    if ([q.open[i], q.high[i], q.low[i], q.close[i]].some((v) => v == null)) return;
    const d = new Date((t + 8 * 3600) * 1000).toISOString();
    if (d.slice(0, 10) === today && (!LIVE_AT || d.slice(11, 16) < LIVE_AT.slice(11, 16))) bars.push({ hm: d.slice(11, 16), open: q.open[i], high: q.high[i], low: q.low[i], close: q.close[i] });
  });
  const qt = m.regularMarketTime ? new Date((m.regularMarketTime + 8 * 3600) * 1000).toISOString() : null;
  return { price: m.regularMarketPrice || null, prev: m.chartPreviousClose || m.previousClose || null,
    time: qt ? qt.slice(11, 16) : null, date: qt ? qt.slice(0, 10) : null, bars };
}

// ---------- 開盤突破法（盤中版）：還沒出場的部位標成持有中 ----------
// 規則和 backtest.js 的 evalOrb 相同；差別是收盤前不會強制出場
function orbLive(bars, atr, longOnly) {
  const n = 6;
  if (!bars || bars.length < n || bars[0].hm !== '09:00') return { status: 'waiting', note: '還沒到 09:30，開盤區間還沒出來' };
  const H = Math.max(...bars.slice(0, n).map((b) => b.high)), Lo = Math.min(...bars.slice(0, n).map((b) => b.low));
  const range = H - Lo, base = { H: r2(H), L: r2(Lo) };
  if (range === 0) return { ...base, status: 'skip', note: '開盤後價格沒有變動（可能鎖漲停或跌停），今天不做' };
  if (!(atr > 0) || range > 1.2 * atr) return { ...base, status: 'skip', note: '區間太寬，今天不做' };
  if (range < 0.15 * atr) return { ...base, status: 'skip', note: '區間太窄，今天不做' };
  for (let k = n; k < Math.min(bars.length, 42); k++) {
    const b = bars[k], up = b.high >= H, dn = !longOnly && b.low <= Lo;
    if (!up && !dn) continue;
    const long = up && (!dn || b.open >= (H + Lo) / 2);
    const fill = long ? Math.max(b.open, H) : Math.min(b.open, Lo), stop0 = long ? Lo : H;
    const R0 = Math.abs(fill - stop0), t1 = long ? fill + R0 : fill - R0, t2 = long ? fill + 2 * R0 : fill - 2 * R0;
    const exits = []; let half = false, stop = stop0;
    const res = (status, reason) => ({ ...base, status, reason, side: long ? 'long' : 'short', fill: r2(fill), stop: r2(stop0),
      t1: r2(t1), t2: r2(t2), exits: exits.map(([px, w]) => ({ px: r2(px), w })), entryTime: b.hm });
    if (long ? b.close <= stop : b.close >= stop) { exits.push([stop, 1]); return res('filled', 'stop'); }
    for (let j = k + 1; j < bars.length; j++) {
      const c = bars[j];
      if (long ? c.low <= stop : c.high >= stop) { exits.push([stop, half ? 0.5 : 1]); return res('filled', half ? 'breakeven' : 'stop'); }
      if (!half && (long ? c.high >= t1 : c.low <= t1)) { exits.push([t1, 0.5]); half = true; stop = fill; }
      if (half && (long ? c.high >= t2 : c.low <= t2)) { exits.push([t2, 0.5]); return res('filled', 't2'); }
    }
    return res('open', half ? 't1' : 'open'); // 盤中還沒出場
  }
  return { ...base, status: 'nofill', note: '還沒漲破 09:30 的最高價' };
}

(async () => {
  let picks = readJson('picks.json');
  const fw = readJson('forward.json');
  if (!picks) throw new Error('讀不到 data/picks.json');
  const today = nowTpe().slice(0, 10);
  // 收盤後重新選股時，picks.json 會變成「明天」的選股（資料日期＝今天）。
  // 盤中即時一定要用「今天」的選股：改讀實盤追蹤紀錄裡，資料日期在今天之前的最新一份
  if (picks.date >= today) {
    const dir = path.join(process.env.TRACK_DIR || path.join(__dirname, '..', '..', 'track'), 'picks');
    const f = fs.existsSync(dir) ? fs.readdirSync(dir).filter((x) => /^\d{4}-\d{2}-\d{2}\.json$/.test(x) && x.slice(0, 10) < today).sort().pop() : null;
    if (!f) { console.log(`picks.json 是 ${picks.date} 收盤後選的（明天用），找不到今天的選股，不計算當沖`); picks = { ...picks, picks: [] }; }
    else { console.log(`picks.json 是明天的選股，改用今天的選股（${f}）`); picks = JSON.parse(fs.readFileSync(path.join(dir, f), 'utf8')); }
  }
  const dt = picks.picks.filter((p) => p.kind === 'daytrade');
  // 短線持有中的部位（之前的交易日進場、還沒出場）
  const swingOpen = [];
  // 只算 10 萬帳戶實際買了的（有股數）
  for (const d of (fw && fw.days) || []) for (const r of d.rows) if (r.kind === 'swing' && r.status === 'open' && !r.skip && r.qty !== null) swingOpen.push({ ...r, tradeDate: d.tradeDate });
  // 上市或上櫃：選股資料有的用選股資料，沒有的查全部股票名單（names.json）
  const names = readJson('names.json'), mk = new Map(((names && names.stocks) || []).map((s) => [s.c, s.m === 2 ? '上櫃' : '上市']));
  const stocks = new Map();
  for (const p of [...dt, ...swingOpen]) stocks.set(p.code, p.market || mk.get(p.code) || '上市');

  // 1. 證交所即時（加權指數＋所有相關股票）
  const chans = ['tse_t00.tw', ...[...stocks].map(([c, m]) => `${m === '上櫃' ? 'otc' : 'tse'}_${c}.tw`)];
  // 測試用：SKIP_MIS=1 假裝證交所連不上
  let mis = LIVE_AT || process.env.SKIP_MIS ? null : await misQuotes(chans), rtSource = '證交所即時';
  if (!(mis && mis.t00 && mis.t00.price && mis.t00.date === today.replace(/-/g, '')) && !LIVE_AT) { mis = await yahooTwQuotes(stocks, today); rtSource = 'Yahoo 奇摩即時'; }
  const misOk = !!(mis && mis.t00 && mis.t00.price && mis.t00.date === today.replace(/-/g, ''));
  if (!misOk) console.log('即時報價都連不上，改用 Yahoo（約延遲 20 分鐘）');

  // 2. Yahoo（大盤備援；當沖的 5 分 K 一定要用）
  const twii = await yahooIntraday('^TWII');
  const y = {};
  await L.mapLimit([...stocks.keys()], 4, async (code) => { y[code] = await yahooIntraday(`${code}.${stocks.get(code) === '上櫃' ? 'TWO' : 'TW'}`); });

  const taiex = misOk
    ? { price: mis.t00.price, prev: mis.t00.prev, time: mis.t00.time, source: rtSource, date: today }
    : { price: twii && twii.price, prev: twii && twii.prev, time: twii && twii.time, source: 'Yahoo（約延遲 20 分鐘）', date: twii && twii.date };
  // 昨收一律以證交所官方收盤為準（Yahoo 的昨收常常少一天，例如 12/04 用成 12/02 的收盤）
  if (!misOk) {
    try { const tx = (await L.loadTaiex('1mo')).filter((b2) => b2.date < (taiex.date || today)); if (tx.length) taiex.prev = tx[tx.length - 1].close; } catch (e) { console.log('證交所加權指數讀取失敗', e.message); }
  }
  taiex.chg = taiex.price && taiex.prev ? r2((taiex.price / taiex.prev - 1) * 100) : null;
  const lastPx = (code) => (misOk && mis[code] && mis[code].price) || (y[code] && y[code].price) || null;

  const longOnly = !!picks.shortBan;
  // 即時版開盤突破：讀上次的狀態、加上這次的即時報價（狀態存在 stock-data 的 latest/rt-state.json）
  const TRACK = process.env.TRACK_DIR || path.join(__dirname, '..', '..', 'track');
  const RT_FILE = path.join(TRACK, 'latest', 'rt-state.json');
  let rtState = null;
  try { rtState = JSON.parse(fs.readFileSync(RT_FILE, 'utf8')); } catch {}
  if (!rtState || rtState.date !== today || rtState.picksDate !== picks.date) rtState = { date: today, picksDate: picks.date, stocks: {} };
  const nowHms = nowTpe().slice(11, 19);
  const atrOf = (p) => (p.x && p.x.atr) || p.atr || Math.abs(p.plan.entry - p.plan.stop) / 0.3; // 和收盤後的正式計算用同一個 ATR
  if (misOk && !LIVE_AT) {
    for (const p of dt) rtState.stocks[p.code] = RT.stepRtOrb(rtState.stocks[p.code] || {}, mis[p.code], atrOf(p), nowHms, longOnly);
    rtState.updatedAt = nowHms;
    if (fs.existsSync(TRACK)) { fs.mkdirSync(path.dirname(RT_FILE), { recursive: true }); fs.writeFileSync(RT_FILE, JSON.stringify(rtState, null, 1)); }
  }
  const out = {
    date: today, generatedAt: new Date().toISOString(), picksDate: picks.date, taiex,
    quoteSource: misOk ? rtSource : 'Yahoo（約延遲 20 分鐘）',
    asOf: misOk ? nowHms.slice(0, 5) : null, // 即時報價的時間（通知標題用）
    barsAsOf: Object.values(y).map((v) => v && v.bars.length ? v.bars[v.bars.length - 1].hm : null).filter(Boolean).sort().pop() || null,
    daytrade: dt.map((p) => {
      const o = RT.rtOrbResult(rtState.stocks[p.code]) || orbLive(y[p.code] && y[p.code].bars, atrOf(p), longOnly);
      const q = misOk && mis[p.code]; // 證交所即時：今天到目前為止的最高、最低價（給即時通知用）
      return { code: p.code, name: p.name, market: p.market, lastPrice: r2(lastPx(p.code)), rtHigh: q ? r2(q.high) : null, rtLow: q ? r2(q.low) : null, ...o };
    }),
    swing: swingOpen.map((r) => ({ code: r.code, name: r.name, side: r.side, label: r.label, fill: r.fill, stop: r.stop, t1: r.t1, t2: r.t2,
      entry: r.entry, tradeDate: r.tradeDate, lastPrice: r2(lastPx(r.code)), qty: r.qty, exits: r.exits || [] })),
  };
  // 10 萬帳戶：當沖只能整張、1 張的風險要在每筆風險之內；照進場先後分配，同一天合計不超過本金（和收盤評估 forward.js 相同）
  let dayUsed = 0;
  for (const d of out.daytrade.filter((x) => x.fill != null).sort((a, b) => (a.entryTime || '').localeCompare(b.entryTime || ''))) {
    const cash = A.ACCOUNT.CAPITAL - dayUsed;
    d.qty = A.dayQty(d.fill, d.stop, d.code, cash);
    d.skip = d.qty ? null : A.dayQtyReason(d.fill, d.stop, d.code, cash);
    dayUsed += d.qty * d.fill;
  }
  fs.writeFileSync(path.join(DATA, 'live.json'), JSON.stringify(out, null, 1));
  console.log(`加權指數 ${taiex.price}（${taiex.chg}%，${taiex.time}，${taiex.source}）`);
  for (const d of out.daytrade) console.log(`  當沖 ${d.code} ${d.name}：${d.status}${d.rt ? '（即時）' : '（5 分 K）'} ${d.note || ''} 現價 ${d.lastPrice}${d.fill != null ? `，${d.qty ? `${d.qty} 股` : `不買（${d.skip}）`}` : ''}`);
  for (const s of out.swing) console.log(`  短線持有 ${s.code} ${s.name}：進場 ${s.fill}，現價 ${s.lastPrice}`);
})().catch((e) => { console.error(e); process.exit(1); });
