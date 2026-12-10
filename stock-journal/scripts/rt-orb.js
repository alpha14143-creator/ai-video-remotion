// 開盤突破法（即時版）：用每次盤中更新抓到的即時報價（今天到目前為止的最高、最低、現價）判斷進出場，
// 不用等 Yahoo 的 5 分 K（約延遲 20 分鐘）。
//
// 每次更新（約每 5 分鐘）記下一筆快照，狀態存在 stock-data 的 latest/rt-state.json。
//   1. 09:30 後的第一次更新：今天到目前為止的最高、最低價 ＝ 開盤區間（09:00～09:30）。
//      如果這次更新晚於 09:33（中間漏掉），區間會被後面的走勢污染 → 這檔改回用 5 分 K 判斷。
//   2. 之後每次更新：今天的最高價比 09:30 最高價高（或現價到了）→ 以 09:30 最高價進場（突破買進的掛單價）。
//   3. 進場後：這段時間的最低價（創新低才看得到）或現價碰到停損 → 停損；最高價到停利 1 → 賣一半、停損移到進場價；到停利 2 → 全部賣出。
//      同一段時間裡停損和停利都碰到時，先算停損（和回測相同，保守）。
// 規則和 backtest.js 的 evalOrb 相同；收盤後的正式成績仍以 5 分 K（forward.js）為準。

const r2 = (v) => (v == null || !isFinite(v) ? null : +v.toFixed(2));
const LAST_ENTRY = '12:30'; // 和回測一樣：12:30 以後不再進場

// st：這檔今天的狀態（第一次是 {}）；q：即時報價 { price, high, low }；now：台北時間 'HH:MM:SS'
function stepRtOrb(st, q, atr, now, longOnly = true) {
  if (!q || !(q.high > 0) || !(q.low > 0)) return st;
  const p = q.price > 0 ? q.price : null, prev = st.last || null;
  const snap = { t: now, h: q.high, l: q.low, p };
  st.snaps = (st.snaps || 0) + 1;
  if (st.mode === 'bars') { st.last = snap; return st; }
  if (st.H == null) {
    if (now < '09:30:00') { st.status = 'waiting'; st.last = snap; return st; }
    if (now > '09:33:59') { st.mode = 'bars'; st.last = snap; return st; } // 09:30 附近沒有更新到，區間不準
    st.mode = 'rt'; st.H = q.high; st.L = q.low; st.rangeAt = now.slice(0, 5);
    const range = st.H - st.L;
    if (range === 0) { st.status = 'skip'; st.note = '開盤後價格沒有變動（可能鎖漲停或跌停），今天不做'; }
    else if (!(atr > 0) || range > 1.2 * atr) { st.status = 'skip'; st.note = '區間太寬，今天不做'; }
    else if (range < 0.15 * atr) { st.status = 'skip'; st.note = '區間太窄，今天不做'; }
    else { st.status = 'nofill'; st.note = '還沒漲破 09:30 的最高價'; }
    st.last = snap; return st;
  }
  // 這段時間（上次更新到現在）看得到的最高、最低價：今天的最高／最低有更新才算數，再加上現價
  const vals = [p, prev && prev.p].filter((v) => v != null);
  const hi = Math.max(...vals, prev && q.high > prev.h ? q.high : -Infinity);
  const lo = Math.min(...vals, prev && q.low < prev.l ? q.low : Infinity);
  const hm = now.slice(0, 5);
  if (st.status === 'nofill' && hm < LAST_ENTRY && (q.high > st.H || (p != null && p >= st.H))) {
    const fill = st.H, R0 = fill - st.L;
    Object.assign(st, { status: 'open', side: 'long', fill, stop: st.L, curStop: st.L, t1: fill + R0, t2: fill + 2 * R0, exits: [], half: false, entryTime: hm, note: null });
    // 進場那一段：現價已經跌回停損以下 → 當作停損（和回測「進場那根 K 收在停損以下」相同）
    if (p != null && p <= st.stop) { st.exits.push({ px: st.stop, w: 1 }); st.status = 'filled'; st.reason = 'stop'; st.exitTime = hm; }
    else {
      // 進場後才會碰到停利價（停利在進場價之上），所以今天的最高價到了就算到了
      if (q.high >= st.t1) { st.exits.push({ px: st.t1, w: 0.5 }); st.half = true; st.curStop = fill; }
      if (q.high >= st.t2) { st.exits.push({ px: st.t2, w: 0.5 }); st.status = 'filled'; st.reason = 't2'; st.exitTime = hm; }
    }
  } else if (st.status === 'open') {
    if (lo <= st.curStop) {
      st.exits.push({ px: st.curStop, w: st.half ? 0.5 : 1 }); st.status = 'filled'; st.reason = st.half ? 'breakeven' : 'stop'; st.exitTime = hm;
    } else {
      if (!st.half && hi >= st.t1) { st.exits.push({ px: st.t1, w: 0.5 }); st.half = true; st.curStop = st.fill; }
      if (st.half && hi >= st.t2) { st.exits.push({ px: st.t2, w: 0.5 }); st.status = 'filled'; st.reason = 't2'; st.exitTime = hm; }
    }
  }
  st.last = snap;
  return st;
}

// 轉成和 live.js orbLive 相同的輸出格式
function rtOrbResult(st) {
  if (!st || st.mode !== 'rt') return null;
  const base = { H: r2(st.H), L: r2(st.L), rt: true };
  if (st.status === 'open' || st.status === 'filled') {
    return { ...base, status: st.status, reason: st.status === 'open' ? (st.half ? 't1' : 'open') : st.reason, side: st.side,
      fill: r2(st.fill), stop: r2(st.stop), t1: r2(st.t1), t2: r2(st.t2), exits: st.exits.map((e) => ({ px: r2(e.px), w: e.w })), entryTime: st.entryTime };
  }
  return { ...base, status: st.status, note: st.note };
}

module.exports = { stepRtOrb, rtOrbResult };
