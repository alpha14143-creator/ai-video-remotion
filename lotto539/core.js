// 今彩539 共用邏輯：選號方法、逐期統計、回測（網頁和推播程式都用這一份）
(function (root) {
const PRIZE = {2:50, 3:300, 4:20000, 5:8000000};
const COST = 50, START = 200, RECENT = 30;

// ---------- 選號方法 ----------
// 每個方法收到「某一期之前」的統計 st，回傳每個號碼的分數，取最高 5 個
const METHODS = [
  { id:"hot",  name:"近期熱號",   desc:`最近 ${RECENT} 期開出次數最多的 5 個號碼。`,
    score: st => st.recent },
  { id:"cold", name:"冷號（遺漏最久）", desc:"目前最久沒開出的 5 個號碼。",
    score: st => st.gap },
  { id:"due",  name:"遺漏回補",   desc:"目前遺漏期數 ÷ 該號碼平均間隔，比值最高的 5 個（「該出來了」的號碼）。",
    score: st => st.gap.map((g,n)=> n ? g / (st.total / Math.max(st.all[n],1)) : 0) },
  { id:"long", name:"長期熱號",   desc:"從 2007 年到該期為止，總開出次數最多的 5 個號碼。",
    score: st => st.all },
  { id:"mix",  name:"綜合加權",   desc:"近期熱度（近 30 期次數 ÷ 期望次數）＋ 0.5 × 遺漏回補比值，分數最高的 5 個。",
    score: st => st.recent.map((r,n)=> n ? r/(RECENT*5/39) + 0.5*st.gap[n]/(st.total/Math.max(st.all[n],1)) : 0) },
  { id:"rand", name:"電腦隨機（對照組）", desc:"完全隨機選 5 個號碼，用來跟上面的方法比較。",
    random:true },
];

function top5(sc){ return [...Array(39)].map((_,i)=>i+1).sort((a,b)=> sc[b]-sc[a] || a-b).slice(0,5).sort((a,b)=>a-b); }

// 可重現的亂數（回測用），選號時用真正亂數
function rng(seed){ return () => (seed = (seed*1664525 + 1013904223) >>> 0) / 4294967296; }
function randPick(r){ const a=[...Array(39)].map((_,i)=>i+1); for(let i=38;i>0;i--){const j=Math.floor(r()*(i+1));[a[i],a[j]]=[a[j],a[i]];} return a.slice(0,5).sort((x,y)=>x-y); }

// 逐期累積統計
function makeStats(){ return { all:Array(40).fill(0), last:Array(40).fill(-1), recent:Array(40).fill(0), gap:Array(40).fill(0), total:0, win:[] }; }
function refresh(st){ for(let n=1;n<=39;n++) st.gap[n] = st.total-1-st.last[n]; }
function push(st, nums){
  st.win.push(nums); nums.forEach(n=>{ st.all[n]++; st.recent[n]++; st.last[n]=st.total; });
  if (st.win.length > RECENT) st.win.shift().forEach(n=> st.recent[n]--);
  st.total++;
}

function comb(n,k){ let r=1; for(let i=0;i<k;i++) r=r*(n-i)/(i+1); return r; }
const THEORY = [0,1,2,3,4,5].map(k=> comb(5,k)*comb(34,5-k)/comb(39,5));
const THEORY_AVG = 25/39;
const THEORY_RET = [2,3,4,5].reduce((s,k)=> s + THEORY[k]*PRIZE[k], 0) / COST;

function backtest(draws){
  const st = makeStats(), r = rng(20261217);
  const res = Object.fromEntries(METHODS.map(m=>[m.id, {dist:[0,0,0,0,0,0], hits:[]}]));
  draws.forEach((d,i)=>{
    if (i >= START){
      refresh(st); const s = new Set(d.n);
      METHODS.forEach(m=>{
        const p = m.random ? randPick(r) : top5(m.score(st));
        const h = p.filter(x=>s.has(x)).length;
        res[m.id].dist[h]++; res[m.id].hits.push(h);
      });
    }
    push(st, d.n);
  });
  refresh(st);
  return { res, st, T: draws.length - START };
}


// 用全部資料算出目前統計，給「下一期參考號碼」用
function statsOf(draws){ const st = makeStats(); draws.forEach(d=>push(st, d.n)); refresh(st); return st; }
function nextPicks(draws){ const st = statsOf(draws); return METHODS.filter(m=>!m.random).map(m=>({ id:m.id, name:m.name, picks: top5(m.score(st)) })); }

const api = { PRIZE, COST, START, RECENT, METHODS, top5, rng, randPick, makeStats, refresh, push, comb, THEORY, THEORY_AVG, THEORY_RET, backtest, statsOf, nextPicks };
if (typeof module !== "undefined" && module.exports) module.exports = api; else Object.assign(root, api);
})(typeof window !== "undefined" ? window : globalThis);
