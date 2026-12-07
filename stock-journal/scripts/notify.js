// 手機推播通知：測試交易有進場、停利、出場時通知手機
// 用法：
//   node notify.js live     盤中（每 5 分鐘）：看 data/live.json 有沒有新的進場、突破、停利、出場
//   node notify.js eval     收盤後：今天的測試交易成績
//   node notify.js picks    早上選股後：今日10檔
//   node notify.js test     送一則測試通知
// 需要 GitHub Secrets 的 PUSH_SUBSCRIPTION（手機按「開啟通知」後複製的通知代碼）；沒設定就跳過，不會出錯。
// 同一件事只通知一次：已通知過的記在 stock-data 分支的 latest/notified.json。

const fs = require('fs');
const path = require('path');
const W = require('./webpush.js');

const DATA = path.join(__dirname, '..', 'data');
const TRACK = process.env.TRACK_DIR || path.join(__dirname, '..', '..', 'track');
const SENT_FILE = path.join(TRACK, 'latest', 'notified.json');
const readJson = (f) => { try { return JSON.parse(fs.readFileSync(f, 'utf8')); } catch { return null; } };
// 測試用：LIVE_AT=2026-12-04T10:30 會假裝是那個時間
const nowTpe = () => (process.env.LIVE_AT ? `${process.env.LIVE_AT}:00.000Z` : new Date(Date.now() + 8 * 3600 * 1000).toISOString());

// ---------- 金額（和網頁「設定」的預設值相同：本金 50 萬、單筆最多虧 1%、國泰 2.8 折） ----------
const S = { feeRate: 0.1425, discount: 0.28, minFee: 1, tax: 0.3, dayTax: 0.15, etfTax: 0.1, capital: 500000, risk: 1 };
const isEtf = (c) => /^00/.test(c);
const fee = (amt) => (amt ? Math.max(Math.floor(amt * S.feeRate / 100 * S.discount), S.minFee) : 0);
function qtyOf(type, entry, stop, code) {
  const taxRate = isEtf(code) ? S.etfTax : type === 'daytrade' ? S.dayTax : S.tax;
  const perShare = Math.abs(entry - stop) + entry * (2 * S.feeRate * S.discount + taxRate) / 100;
  if (!perShare) return 0;
  const q = Math.min(Math.floor(S.capital * S.risk / 100 / perShare), Math.floor(S.capital / entry));
  return q >= 1000 ? Math.floor(q / 1000) * 1000 : q;
}
function money(type, side, code, qty, fill, exitPx) {
  if (!qty || fill == null || exitPx == null) return null;
  const buy = side === 'short' ? exitPx : fill, sell = side === 'short' ? fill : exitPx;
  const taxRate = isEtf(code) ? S.etfTax : type === 'daytrade' ? S.dayTax : S.tax;
  return Math.round((sell - buy) * qty - fee(fill * qty) - fee(exitPx * qty) - Math.floor(sell * qty * taxRate / 100));
}
const ntd = (v) => (v == null ? '-' : `${v > 0 ? '+' : ''}${v.toLocaleString('en-US')} 元`);
const px = (v) => (v == null ? '-' : String(+(+v).toFixed(2)));
const lots = (q) => (q >= 1000 && q % 1000 === 0 ? `${q / 1000} 張` : `${q} 股`);
const REASON = { stop: '停損', breakeven: '保本出場', t2: '停利 2', close: '收盤出場', t1: '停利 1' };
const avgExit = (exits, rest) => {
  const done = (exits || []).reduce((s, e) => s + e.px * e.w, 0), w = (exits || []).reduce((s, e) => s + e.w, 0);
  return done + (1 - w) * (rest == null ? 0 : rest);
};

// ---------- 盤中：找出新的事件 ----------
function liveEvents(lv, sent = {}) {
  const ev = [], d = lv.date;
  for (const t of lv.daytrade || []) {
    const name = `${t.code} ${t.name}`, k = (x) => `${d}|${t.code}|${x}`;
    // 還沒進場：證交所即時最高價超過 09:30 最高價 → 可能已經突破（約 5 分鐘內通知）
    if (t.status === 'nofill' && t.H != null && ((t.rtHigh != null && t.rtHigh > t.H) || (t.lastPrice != null && t.lastPrice >= t.H))) {
      ev.push({ key: k('brk'), line: `⚡ ${name} 即時已漲破 09:30 最高 ${px(t.H)}（現價 ${px(t.lastPrice)}），可能已進場（5 分 K 確認中）` });
      // 突破後很快就到停利：用 09:30 的區間先算停利價（進場價＝最高價，停利 1／2＝加 1／2 倍區間）
      const R0 = t.L != null ? t.H - t.L : null;
      if (R0 > 0 && t.rtHigh != null && t.rtHigh >= t.H + R0) {
        ev.push({ key: k(t.rtHigh >= t.H + 2 * R0 ? 'rt_t2' : 'rt_t1'), line: `⚡🎯 ${name} 即時已到停利 ${t.rtHigh >= t.H + 2 * R0 ? `2（${px(t.H + 2 * R0)}）：全部賣出` : `1（${px(t.H + R0)}）：賣一半，剩下的停損移到進場價 ${px(t.H)}`}` });
      }
    }
    if (t.status !== 'open' && t.status !== 'filled') continue;
    const qty = qtyOf('daytrade', t.fill, t.stop, t.code), long = t.side !== 'short', side = long ? '買進' : '先賣';
    ev.push({ key: k('entry'), line: `🟢 ${name} 當沖${side} ${px(t.fill)}（${t.entryTime || ''}）${qty ? lots(qty) : ''}，停損 ${px(t.stop)}、停利 ${px(t.t1)} / ${px(t.t2)}` });
    const half = (t.exits || []).some((e) => e.w === 0.5 && Math.abs(e.px - t.t1) < 1e-6);
    // 已進場、還沒出場：用證交所即時的最高／最低／現價先通知（5 分 K 要延遲約 20 分鐘才確認）
    // 進場後才可能碰到停利價（停利在進場價之上），所以今天的最高價到了就是到了；停損只看現價（今天的最低價可能是進場前的）
    if (t.status === 'open') {
      const hit = (lvl) => (long ? t.rtHigh != null && t.rtHigh >= lvl : t.rtLow != null && t.rtLow <= lvl);
      const rtHalf = half || !!sent[k('rt_t1')] || hit(t.t1);
      const curStop = rtHalf ? t.fill : t.stop;
      if (!half && hit(t.t1)) ev.push({ key: k('rt_t1'), line: `⚡🎯 ${name} 即時已到停利 1（${px(t.t1)}）：賣一半，剩下的停損移到進場價 ${px(t.fill)}` });
      if (hit(t.t2)) ev.push({ key: k('rt_t2'), line: `⚡🎯 ${name} 即時已到停利 2（${px(t.t2)}）：全部賣出` });
      else if (t.lastPrice != null && (long ? t.lastPrice <= curStop : t.lastPrice >= curStop)) {
        ev.push({ key: k('rt_stop'), line: `⚡${rtHalf ? '🟡' : '🛑'} ${name} 即時現價 ${px(t.lastPrice)} 跌到${rtHalf ? '保本價' : '停損'} ${px(curStop)}：剩下的全部賣出` });
      }
    }
    if (half && !sent[k('rt_t1')]) {
      ev.push({ key: k('t1'), line: `🎯 ${name} 到停利 1（${px(t.t1)}）賣一半，剩下的停損移到進場價 ${px(t.fill)}` });
    }
    if (t.status === 'filled') {
      const m = money('daytrade', t.side, t.code, qty, t.fill, avgExit(t.exits));
      const early = sent[k('rt_t2')] || sent[k('rt_stop')] ? '（確認）' : '';
      ev.push({ key: k('exit'), line: `${m > 0 ? '✅' : '❌'} ${name} ${REASON[t.reason] || '出場'}${early} ${t.exits.map((e) => px(e.px)).join('、')}，賺賠 ${ntd(m)}` });
    } else if (t.lastPrice != null) {
      // 即時已到停利 1、5 分 K 還沒確認時，也當作一半已經在停利 1 賣掉
      const ex = !half && (sent[k('rt_t1')] || ev.some((e) => e.key === k('rt_t1'))) ? [{ px: t.t1, w: 0.5 }] : t.exits;
      const m = money('daytrade', t.side, t.code, qty, t.fill, avgExit(ex, t.lastPrice));
      // 還沒出場：在最後一行附上目前賺賠（不另外通知）
      ev[ev.length - 1].extra = `目前 ${px(t.lastPrice)}，${ntd(m)}`;
    }
  }
  // 短線持有中：盤中碰到停損（以收盤價確認，每天最多提醒一次）、碰到停利 1（每筆只提醒一次）
  for (const s of lv.swing || []) {
    if (s.lastPrice == null) continue;
    const name = `${s.code} ${s.name}`, long = s.side !== 'short';
    if (long ? s.lastPrice <= s.stop : s.lastPrice >= s.stop) {
      ev.push({ key: `${d}|${s.code}|swstop`, line: `⚠️ 短線 ${name} 盤中 ${px(s.lastPrice)} 碰到停損 ${px(s.stop)}（以收盤價確認是否出場）` });
    }
    if (s.t1 != null && (long ? s.lastPrice >= s.t1 : s.lastPrice <= s.t1)) {
      ev.push({ key: `${s.tradeDate}|${s.code}|swt1`, line: `🎯 短線 ${name} 盤中 ${px(s.lastPrice)} 到停利 1（${px(s.t1)}）` });
    }
  }
  return ev;
}

// ---------- 收盤後：今天的成績 ----------
function evalMessage(fw, today, sent = {}) {
  const day = (fw.days || []).find((x) => x.tradeDate === today);
  if (!day) return null;
  const lines = [];
  let total = 0, n = 0;
  for (const r of day.rows) {
    if (r.kind !== 'daytrade' || !r.orb || r.orb.status !== 'filled') continue;
    const o = r.orb, qty = qtyOf('daytrade', o.fill, o.stop, r.code), m = money('daytrade', o.side, r.code, qty, o.fill, avgExit(o.exits));
    if (m != null) { total += m; n++; }
    lines.push(`當沖 ${r.code} ${r.name}：${o.side === 'short' ? '先賣' : '買'} ${px(o.fill)} → ${o.exits.map((e) => px(e.px)).join('、')}，${ntd(m)}`);
  }
  // 短線：今天出場的（之前沒通知過的）和還持有中的
  const swKeys = [];
  let openN = 0, openSum = 0;
  for (const d of fw.days || []) for (const r of d.rows) {
    if (r.kind !== 'swing' || r.fill == null || !['open', 'filled'].includes(r.status)) continue;
    const qty = qtyOf('swing', r.entry, r.stop, r.code), m = money('swing', r.side, r.code, qty, r.fill, avgExit(r.exits, r.lastClose));
    if (r.status === 'open') { openN++; openSum += m || 0; }
    else { const k = `${d.tradeDate}|${r.code}|swexit`; swKeys.push(k); if (!sent[k]) lines.push(`短線 ${r.code} ${r.name}：${REASON[r.reason] || '出場'}，${ntd(m)}`); }
  }
  if (openN) lines.push(`短線持有中 ${openN} 筆，合計目前 ${ntd(openSum)}`);
  if (!lines.length) lines.push('今天沒有成交的測試交易');
  return { title: `📊 ${today.slice(5).replace('-', '/')} 收盤測試成績${n ? `：當沖 ${ntd(total)}` : ''}`, body: lines.join('\n'), keys: swKeys };
}

// ---------- 早上：今日10檔 ----------
function picksMessage(p) {
  const dt = p.picks.filter((x) => x.kind === 'daytrade').map((x) => x.name), sw = p.picks.filter((x) => x.kind === 'swing' && !x.cheap).map((x) => x.name);
  const ch = p.picks.filter((x) => x.cheap).map((x) => x.name);
  return { title: '📋 今日選股已更新', body: `當沖：${dt.join('、') || '無'}\n短線：${sw.join('、') || '無'}${ch.length ? `\n百元內短線：${ch.join('、')}` : ''}` };
}

async function pushAll(msg) {
  // 每支手機一個 Secret：PUSH_SUBSCRIPTION、PUSH_SUBSCRIPTION_2、PUSH_SUBSCRIPTION_3
  const subs = [];
  for (const name of ['PUSH_SUBSCRIPTION', 'PUSH_SUBSCRIPTION_2', 'PUSH_SUBSCRIPTION_3']) {
    const v = (process.env[name] || '').trim();
    if (!v) continue;
    try { const j = JSON.parse(v); subs.push(...(Array.isArray(j) ? j : [j])); } catch (e) { console.log(`${name} 格式不對（請重新複製通知代碼）：${e.message}`); }
  }
  if (!subs.length) { console.log('還沒設定 PUSH_SUBSCRIPTION（手機的通知代碼），跳過通知'); return false; }
  let ok = 0;
  for (const s of subs) {
    try { await W.send(s, { ...msg, url: 'https://alpha14143-creator.github.io/ai-video-remotion/stock-journal/' }); ok++; } catch (e) { console.log(e.message); }
  }
  console.log(`已送出通知 ${ok}／${subs.length} 支手機：${msg.title}`);
  if (!ok) process.exitCode = 1;
  return ok > 0;
}

if (require.main === module) (async () => {
  const cmd = process.argv[2];
  const sent = readJson(SENT_FILE) || {};
  const today = nowTpe().slice(0, 10);
  // 只留最近 40 天通知過的紀錄（短線最多持有 20 個交易日）
  for (const k of Object.keys(sent)) if (sent[k] < new Date(Date.now() - 40 * 864e5).toISOString()) delete sent[k];
  let msg = null, keys = [];

  if (cmd === 'test') {
    msg = { title: '🔔 測試通知', body: `台股助手的通知設定成功！（${nowTpe().slice(11, 16)}）` };
  } else if (cmd === 'live') {
    const lv = readJson(path.join(DATA, 'live.json'));
    if (!lv || lv.date !== today) { console.log('沒有今天的盤中資料'); return; }
    if (lv.picksDate >= lv.date) { console.log('盤中資料用的不是今天的選股，不通知'); return; }
    const ev = liveEvents(lv, sent).filter((e) => !sent[e.key]);
    // 已經進場的就不用再提醒「可能突破」
    const fresh = ev.filter((e) => !(e.key.endsWith('|brk') && sent[e.key.replace('|brk', '|entry')]));
    if (!fresh.length) { console.log('沒有新的事件'); return; }
    keys = ev.map((e) => e.key);
    msg = { title: `📈 測試交易更新（${lv.barsAsOf || ''}）`, body: fresh.map((e) => e.line + (e.extra ? `；${e.extra}` : '')).join('\n') };
  } else if (cmd === 'eval') {
    const fw = readJson(path.join(DATA, 'forward.json'));
    if (!fw || nowTpe().slice(11, 16) < '13:35') { console.log('還沒收盤'); return; }
    keys = [`${today}|summary`];
    if (sent[keys[0]]) { console.log('今天的成績已通知過'); return; }
    // 第一次執行：以前已經出場的短線交易當作通知過，不要一次全部跳出來
    if (!sent.__init) { for (const k of evalMessage(fw, today, sent)?.keys || []) sent[k] = new Date().toISOString(); sent.__init = new Date().toISOString(); }
    msg = evalMessage(fw, today, sent);
    if (!msg) { console.log('今天不是交易日或沒有資料'); return; }
    keys.push(...msg.keys); delete msg.keys;
  } else if (cmd === 'picks') {
    const p = readJson(path.join(DATA, 'picks.json'));
    if (!p) return;
    keys = [`${today}|picks`];
    if (sent[keys[0]]) { console.log('今天的選股已通知過'); return; }
    msg = picksMessage(p);
  } else {
    console.log('用法：node notify.js live | eval | picks | test');
    process.exit(1);
  }

  console.log(`${msg.title}\n${msg.body}`);
  if (process.env.DRY_RUN) return;
  if (await pushAll(msg)) {
    for (const k of keys) sent[k] = new Date().toISOString();
    if (keys.length && fs.existsSync(TRACK)) { fs.mkdirSync(path.dirname(SENT_FILE), { recursive: true }); fs.writeFileSync(SENT_FILE, JSON.stringify(sent, null, 1)); }
  }
})().catch((e) => { console.error('通知失敗（不影響其他功能）：', e.message); process.exitCode = 1; });

module.exports = { liveEvents, evalMessage, picksMessage, qtyOf, money };
