// 實盤追蹤（紙上交易）：每天記下「今日10檔」，收盤後用真實走勢評估，連續追蹤 40 個交易日（約 8 週）
//
// 用法（GitHub Actions 每天自動執行，TRACK_DIR 指向 stock-data 分支的資料夾）：
//   node forward.js save       早上選股後：把 data/picks.json 存成 TRACK_DIR/picks/<資料日期>.json，並備份最新的資料檔
//   node forward.js restore    下午評估時：把早上的 picks / snapshot / backtest 還原到 data/（網頁才會顯示早上的選股）
//   node forward.js evaluate   評估所有已記錄的選股，產生 data/forward.json
//
// 評估規則和回測完全相同（scripts/backtest.js）：
//   當沖用當天 5 分 K 精算；短線掛單 3 天、收盤停損、停利 1 出一半、最多持有 20 天，每天更新直到出場

const fs = require('fs');
const path = require('path');
const L = require('./daily-picks.js');
const B = require('./backtest.js');
const A = require('./account.js');

const DATA = path.join(__dirname, '..', 'data');
const TRACK = process.env.TRACK_DIR || path.join(__dirname, '..', '..', 'track');
const PICKS_DIR = path.join(TRACK, 'picks');
const LATEST = path.join(TRACK, 'latest');
const WINDOW = 40; // 約 8 週 = 40 個交易日
const LATEST_FILES = ['picks.json', 'snapshot.json', 'backtest.json', 'forward.json', 'orb.json'];

const readJson = (f) => JSON.parse(fs.readFileSync(f, 'utf8'));
const r2 = (v, d = 2) => (v == null || !isFinite(v) ? null : +v.toFixed(d));

function save() {
  const picks = readJson(path.join(DATA, 'picks.json'));
  fs.mkdirSync(PICKS_DIR, { recursive: true });
  fs.mkdirSync(LATEST, { recursive: true });
  // 以「資料日期」命名：同一份收盤資料（例如週五收盤）在週末、週一早上重跑時會覆蓋成最新一次
  const slim = { date: picks.date, generatedAt: picks.generatedAt, shortBan: !!picks.shortBan, us: picks.us && { available: picks.us.available, predGap: picks.us.predGap },
    picks: picks.picks.map(({ code, name, market, kind, cheap, plan, estOpen, reasons, x }) => ({ code, name, market, kind, cheap: !!cheap, plan, estOpen, reasons, atr: x ? x.atr : null })) };
  fs.writeFileSync(path.join(PICKS_DIR, `${picks.date}.json`), JSON.stringify(slim, null, 1));
  for (const f of LATEST_FILES) if (fs.existsSync(path.join(DATA, f))) fs.copyFileSync(path.join(DATA, f), path.join(LATEST, f));
  console.log(`已記錄 ${picks.date} 收盤後的 ${picks.picks.length} 檔選股`);
}

function restore() {
  for (const f of LATEST_FILES) {
    const src = path.join(LATEST, f);
    if (fs.existsSync(src)) { fs.copyFileSync(src, path.join(DATA, f)); console.log('還原', f); }
  }
}

// Yahoo 的 5 分 K 最多只給最近 60 天；測試 40 個交易日會超過，所以把抓到的 5 分 K 存在 stock-data 的 intraday/<代號>.json，
// 之後 Yahoo 沒有的舊日期從這裡讀（今天還沒收盤的不存）
async function loadIntraday(code, market, keepDates) {
  const file = path.join(TRACK, 'intraday', `${code}.json`);
  let cache = {};
  try { cache = JSON.parse(fs.readFileSync(file, 'utf8')); } catch {}
  const byDate = {};
  try {
    const j = await L.getJson(`https://query1.finance.yahoo.com/v8/finance/chart/${code}.${market === '上市' ? 'TW' : 'TWO'}?interval=5m&range=60d`);
    const res = j.chart.result[0], q = res.indicators.quote[0];
    (res.timestamp || []).forEach((ts, k) => {
      if ([q.open[k], q.high[k], q.low[k], q.close[k]].some((v) => v == null)) return;
      const d = new Date((ts + 8 * 3600) * 1000).toISOString().slice(0, 10);
      (byDate[d] = byDate[d] || []).push({ open: q.open[k], high: q.high[k], low: q.low[k], close: q.close[k] });
    });
  } catch (e) { console.log(`${code} 5 分 K 讀取失敗，改用存下來的資料：`, e.message); }
  const nowTpe = new Date(Date.now() + 8 * 3600 * 1000).toISOString(), closed = (d) => d < nowTpe.slice(0, 10) || nowTpe.slice(11, 16) >= '13:35';
  const keep = {};
  for (const d of keepDates) {
    if (byDate[d] && byDate[d].length >= 50 && closed(d)) keep[d] = byDate[d]; // 收完整天才存
    else if (cache[d]) keep[d] = cache[d];
  }
  if (fs.existsSync(TRACK) && JSON.stringify(keep) !== JSON.stringify(cache)) {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, JSON.stringify(keep));
  }
  return { ...keep, ...byDate };
}

// 資料日期的下一個平日（＝這份選股交易的日子，不考慮國定假日）
const nextWeekday = (d) => { const t = new Date(d + 'T00:00:00Z'); do t.setUTCDate(t.getUTCDate() + 1); while ([0, 6].includes(t.getUTCDay())); return t.toISOString().slice(0, 10); };

// ---------- 10 萬帳戶的資金模擬：照時間順序，決定每一筆實際買幾股、賺賠多少；錢不夠就不進場 ----------
// 每天的順序：先把前一天以前出場的短線釋放現金 → 短線進場（照選股順序）→ 當沖（照進場先後）
function allocate(results, tradeDates) {
  const AC = A.ACCOUNT;
  const swings = [], days = [...results].sort((a, b) => (a.tradeDate < b.tradeDate ? -1 : 1));
  const dates = [...new Set([...days.map((d) => d.tradeDate), ...days.flatMap((d) => d.rows.map((r) => r.fillDate))].filter(Boolean))].sort();
  for (const r of days.flatMap((d) => d.rows)) { r.qty = null; r.pnl = null; r.skip = null; if (r.orb) { r.orb.qty = null; r.orb.pnl = null; r.orb.skip = null; } }
  let realized = 0, skipped = 0;
  const holding = [];
  for (const D of dates) {
    // 出場日在今天以前的短線：釋放現金
    for (let i = holding.length - 1; i >= 0; i--) {
      const h = holding[i];
      if (h.exitDate && h.exitDate < D) { realized += h.pnl; holding.splice(i, 1); }
    }
    const used = () => holding.reduce((s, h) => s + h.cost, 0);
    // 短線：今天成交的
    for (const d of days) for (const r of d.rows) {
      if (r.kind !== 'swing' || r.fillDate !== D || !['filled', 'open'].includes(r.status)) continue;
      if (holding.length >= AC.MAX_SWING) { r.skip = `已持有 ${AC.MAX_SWING} 檔`; skipped++; continue; }
      if (holding.some((h) => h.code === r.code)) { r.skip = '已經持有這檔'; skipped++; continue; }
      const q = A.swingQty(r.fill, r.stop, r.code, AC.CAPITAL - used());
      if (!q) { r.skip = '現金不夠'; skipped++; continue; }
      r.qty = q;
      r.pnl = A.pnl('swing', r.side, r.code, q, r.fill, r.exits, r.lastClose);
      holding.push({ code: r.code, cost: q * r.fill, exitDate: r.status === 'filled' ? r.exitDate : null, pnl: r.status === 'filled' ? r.pnl : 0 });
      swings.push(r);
    }
    // 當沖：照進場先後。當沖收盤前就賣掉、只結算差額，不占用短線的錢；同一天同時持有的當沖合計不超過本金
    const dts = days.flatMap((d) => (d.tradeDate === D ? d.rows : [])).filter((r) => r.orb && r.orb.status === 'filled')
      .sort((a, b) => (a.orb.entryIdx ?? 99) - (b.orb.entryIdx ?? 99));
    let dayUsed = 0;
    for (const r of dts) {
      const o = r.orb, cash = AC.CAPITAL - dayUsed;
      const q = A.dayQty(o.fill, o.stop, r.code, cash);
      if (!q) { o.skip = A.dayQtyReason(o.fill, o.stop, r.code, cash); skipped++; continue; }
      o.qty = q; o.pnl = A.pnl('daytrade', o.side, r.code, q, o.fill, o.exits);
      dayUsed += q * o.fill; realized += o.pnl;
    }
  }
  const unrealized = holding.filter((h) => !h.exitDate).reduce((s, h) => s + (swings.find((r) => r.code === h.code && r.status === 'open')?.pnl || 0), 0);
  // 還沒到出場日之後的已出場短線（最後一天出場）也算已實現
  realized += holding.filter((h) => h.exitDate).reduce((s, h) => s + h.pnl, 0);
  return { realized, unrealized, equity: AC.CAPITAL + realized + unrealized, skipped,
    holding: holding.filter((h) => !h.exitDate).length, cashUsed: Math.round(holding.filter((h) => !h.exitDate).reduce((s, h) => s + h.cost, 0)) };
}

async function evaluate() {
  const files = fs.existsSync(PICKS_DIR) ? fs.readdirSync(PICKS_DIR).filter((f) => /^\d{4}-\d{2}-\d{2}\.json$/.test(f)).sort() : [];
  const twii = await L.loadTaiex('6mo');
  const tradeDates = twii.map((b) => b.date);
  // 只算重新開始（A.ACCOUNT.START）之後的交易；之前的紀錄保存在 archive/，網頁不顯示
  const days = files.map((f) => {
    const p = readJson(path.join(PICKS_DIR, f));
    return { dataDate: p.date, tradeDate: tradeDates.find((d) => d > p.date) || null, us: p.us, picks: p.picks, shortBan: !!p.shortBan || p.date >= '2026-11-20' };
  });
  // 追蹤期間：第一個交易日開始的 40 個交易日
  const started = days.filter((d) => d.tradeDate && d.tradeDate >= A.ACCOUNT.START);
  const window = started.slice(0, WINDOW);

  const codes = new Map();
  const dtDates = new Map(); // 每檔當沖要用到的交易日（存 5 分 K 用）
  for (const d of window) for (const p of d.picks) {
    codes.set(p.code, p.market);
    if (p.kind === 'daytrade' && d.tradeDate) dtDates.set(p.code, [...(dtDates.get(p.code) || []), d.tradeDate]);
  }
  const daily = {}, intra = {};
  await L.mapLimit([...codes.keys()], 4, async (code) => {
    const sym = `${code}.${codes.get(code) === '上市' ? 'TW' : 'TWO'}`;
    daily[code] = await L.loadBars(sym, '6mo');
    intra[code] = await loadIntraday(code, codes.get(code), dtDates.get(code) || []);
  });

  // 盤中（台北 13:35 收盤前）不評估今天的交易，避免用半天的資料當成結果
  const nowTpe = new Date(Date.now() + 8 * 3600 * 1000).toISOString();
  const todayTpe = nowTpe.slice(0, 10), beforeClose = nowTpe.slice(11, 16) < '13:35';
  const results = [];
  for (const d of window) {
    const notYet = d.tradeDate === todayTpe && beforeClose;
    const rows = d.picks.map((pk) => {
      const base = { code: pk.code, name: pk.name, kind: pk.kind, cheap: !!pk.cheap, label: pk.plan.label, side: pk.plan.side,
        entry: pk.plan.entry, stop: pk.plan.stop, t1: pk.plan.t1, t2: pk.plan.t2 };
      let r, orb = null;
      if (pk.kind === 'daytrade') {
        const b5 = intra[pk.code] && intra[pk.code][d.tradeDate];
        r = notYet || !b5 || b5.length < 10 ? { status: 'waiting' } : B.evalDayIntraday(pk.plan, b5);
        // 當沖「開盤 30 分鐘突破法」：同一檔用新方法另外算一次（禁空令期間只做多）
        // 每日波動（ATR）：新紀錄有存實際的 ATR；舊紀錄用停損距離換算（停損＝0.3 個 ATR）
        const atr = pk.atr || Math.abs(pk.plan.entry - pk.plan.stop) / 0.3;
        const o = notYet || !b5 || b5.length < 10 ? { status: 'waiting' } : B.evalOrb(b5, atr, 6, { longOnly: d.shortBan });
        orb = { status: o.status, side: o.side || null, fill: o.fill ?? null, stop: o.stop ?? null, exits: o.status === 'filled' ? o.exits : null,
          R: r2(o.R), reason: o.reason || null, H: o.H != null ? +o.H.toFixed(2) : null, L: o.L != null ? +o.L.toFixed(2) : null, entryIdx: o.entryIdx ?? null };
      } else {
        const bars = daily[pk.code] || [];
        const jn = bars.findIndex((b) => b.date === d.tradeDate);
        // 盤中時去掉今天還沒收完的日 K
        const usable = beforeClose && bars.length && bars[bars.length - 1].date === todayTpe ? bars.slice(0, -1) : bars;
        r = notYet || jn < 0 || jn >= usable.length ? { status: 'waiting' } : B.evalSwing(pk.plan, usable, jn);
      }
      return { ...base, status: r.status, R: r2(r.R), ret: r2(r.ret != null ? r.ret * 100 : null), reason: r.reason || null, hold: r.hold ?? null,
        fill: r.fill ?? null, exits: r.status === 'filled' ? r.exits : r.status === 'open' ? r.openExits || [] : null, lastClose: r.lastClose ?? null,
        fillDate: r.fillDate || null, exitDate: r.exitDate || null, orb };
    });
    results.push({ dataDate: d.dataDate, tradeDate: d.tradeDate, usPredGap: d.us && d.us.available ? d.us.predGap : null, rows });
  }
  const pending = days.filter((d) => !d.tradeDate && nextWeekday(d.dataDate) >= A.ACCOUNT.START).map((d) => ({ dataDate: d.dataDate, n: d.picks.length }));
  const money = allocate(results, tradeDates);

  const flat = results.flatMap((d) => d.rows.map((r) => ({ ...r, date: d.tradeDate })));
  const statsOf = (kind) => B.stats(flat.filter((r) => r.kind === kind && ['filled', 'nofill', 'gap'].includes(r.status)).map((r) => ({ ...r, ret: r.ret / 100 })));
  const open = flat.filter((r) => r.status === 'open');
  let backtest = null;
  try {
    const bt = readJson(path.join(DATA, 'backtest.json'));
    backtest = { daytradeExpR: bt.intraday ? bt.intraday.exact.expR : null, daytradeWin: bt.intraday ? bt.intraday.exact.winRate : null,
      swingExpR: bt.summary.us.swing.expR, swingWin: bt.summary.us.swing.winRate };
  } catch { /* 沒有回測資料 */ }

  const out = {
    generatedAt: new Date().toISOString(),
    window: WINDOW,
    account: { ...A.ACCOUNT, riskAmt: A.riskAmt() },
    money,
    start: window.length ? window[0].tradeDate : A.ACCOUNT.START,
    progress: window.filter((d) => d.tradeDate <= tradeDates[tradeDates.length - 1]).length,
    lastTradeDate: tradeDates[tradeDates.length - 1],
    summary: {
      daytrade: statsOf('daytrade'),
      swing: statsOf('swing'),
      swingOpen: { n: open.length, R: r2(open.reduce((s, r) => s + (r.R || 0), 0)) },
      totalR: r2(flat.filter((r) => r.status === 'filled').reduce((s, r) => s + r.R, 0)),
    },
    backtest,
    days: results.reverse(),
    pending,
  };
  if (fs.existsSync(TRACK)) {
    // 重新開始前的紀錄另外保存一份（只存一次），網頁不顯示
    const old = path.join(LATEST, 'forward.json');
    if (fs.existsSync(old)) {
      const o = readJson(old);
      if (o.start && o.start < A.ACCOUNT.START) {
        const dst = path.join(TRACK, 'archive', `forward-${o.start}.json`);
        if (!fs.existsSync(dst)) { fs.mkdirSync(path.dirname(dst), { recursive: true }); fs.copyFileSync(old, dst); console.log('舊的測試紀錄另存到', path.relative(TRACK, dst)); }
      }
    }
  }
  fs.writeFileSync(path.join(DATA, 'forward.json'), JSON.stringify(out, null, 1));
  if (fs.existsSync(TRACK)) { fs.mkdirSync(LATEST, { recursive: true }); fs.copyFileSync(path.join(DATA, 'forward.json'), path.join(LATEST, 'forward.json')); }

  const s = out.summary;
  console.log(`實盤追蹤：第 ${out.progress} / ${WINDOW} 天（從 ${out.start || '-'} 開始），待開始 ${pending.length} 天`);
  console.log(`  當沖 已成交 ${s.daytrade.n || 0} 筆，勝率 ${s.daytrade.winRate ?? '-'}%，期望值 ${s.daytrade.expR ?? '-'}R`);
  console.log(`  短線 已出場 ${s.swing.n || 0} 筆，勝率 ${s.swing.winRate ?? '-'}%，期望值 ${s.swing.expR ?? '-'}R；持有中 ${s.swingOpen.n} 筆（未實現 ${s.swingOpen.R}R）`);
  console.log(`  已實現合計 ${s.totalR}R`);
  console.log(`  10 萬帳戶：已實現 ${money.realized} 元，未實現 ${money.unrealized} 元，目前資產 ${money.equity} 元；略過 ${money.skipped} 筆（資金或持股數量限制）`);
}

const cmd = process.argv[2];
(async () => {
  if (cmd === 'save') save();
  else if (cmd === 'restore') restore();
  else if (cmd === 'evaluate') await evaluate();
  else { console.log('用法：node forward.js save | restore | evaluate'); process.exit(1); }
})().catch((e) => { console.error(e); process.exit(1); });
