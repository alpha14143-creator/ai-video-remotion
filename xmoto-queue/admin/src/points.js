// 店長後台：車牌集點頁。瀏覽器只跟後台溝通，點數系統的金鑰留在 Worker 裡。
const ACTIONS = {
  adjust: (b) => ({ userId: String(b.userId || ""), delta: Number(b.delta), note: String(b.note || "").slice(0, 200) }),
  approve: (b) => ({ vehicleId: Number(b.vehicleId) }),
  reject: (b) => ({ vehicleId: Number(b.vehicleId) }),
  fulfill: () => ({}),
};

export async function handlePoints(request, env, url, json) {
  if (!env.POINTS || !env.POINTS_ADMIN_KEY) return json({ error: "點數系統尚未連接後台" }, 503);
  const action = url.pathname.slice("/api/points/".length);
  const call = (init) => env.POINTS.fetch(new Request(`https://points.xmotofy.com/api/admin/${action}`, {
    ...init, headers: { "x-api-key": env.POINTS_ADMIN_KEY, "content-type": "application/json" } }));
  let r;
  if (action === "overview" && request.method === "GET") r = await call({ method: "GET" });
  else if (Object.hasOwn(ACTIONS, action) && request.method === "POST") {
    // 只收 JSON，其他網站無法用表單冒用登入狀態送出
    if (request.headers.get("content-type")?.includes("application/json") !== true) return json({ error: "格式錯誤" }, 415);
    let body;
    try { body = ACTIONS[action](await request.json()); } catch { return json({ error: "資料錯誤" }, 400); }
    r = await call({ method: "POST", body: JSON.stringify(body) });
  } else return json({ error: "找不到" }, 404);
  const data = await r.json().catch(() => ({}));
  if (r.ok) return json(data);
  return json({ error: ERRORS[data.error] || "點數系統暫時沒有回應，請稍後再試" }, r.status === 400 ? 400 : 502);
}

const ERRORS = {
  bad_delta: "點數要填 1 到 100 的整數",
  no_member: "找不到這位會員",
  negative_balance: "扣除後會變成負數，請確認點數",
  not_pending: "這筆申請已經處理過了",
};

export const POINTS_PAGE = `<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>車牌集點｜Xmoto 店長後台</title><style>
:root{--bg:#15191b;--panel:#1d2326;--line:#2c3438;--ink:#e8eeea;--mute:#93a69d;--amber:#f2c230}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Noto Sans TC","PingFang TC",sans-serif;border-left:6px solid #175e4c}
main{width:min(100% - 32px,560px);margin:0 auto;padding:22px 0 60px}h1{font-size:20px;margin:6px 0 16px}a{color:var(--amber)}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:18px;margin-bottom:14px}.card h2{margin:0 0 10px;font-size:16px;color:var(--amber)}
.row{padding:12px 0;border-top:1px solid var(--line)}.row:first-child{border-top:0;padding-top:0}.top{display:flex;justify-content:space-between;gap:12px;align-items:baseline}
.plate{font-weight:700;font-size:18px;overflow-wrap:anywhere}.pts{font-weight:700;white-space:nowrap}.sub{color:var(--mute);font-size:14px}
input{width:100%;min-width:0;font:inherit;color:var(--ink);background:#111517;border:1px solid #3a4448;border-radius:10px;padding:10px 12px}
button{min-height:44px;border-radius:10px;border:1px solid #3a4448;background:#111517;color:var(--ink);font:inherit;font-weight:700;padding:0 16px;cursor:pointer}
button.main{background:var(--amber);border-color:var(--amber);color:#15191b}button:disabled{opacity:.5}
.acts{display:flex;gap:8px;margin-top:10px;flex-wrap:wrap}.form{display:grid;grid-template-columns:90px 1fr;gap:8px;margin-top:10px}
#msg{position:sticky;top:8px;z-index:1;padding:12px 16px;border-radius:12px;font-weight:700;margin-bottom:14px;background:#163528;color:#7be3ae}#msg.err{background:#3a1c19;color:#ffb3ad}[hidden]{display:none!important}
</style></head><body><main>
<a href="/">← 回店長後台</a><h1>車牌集點</h1>
<div id="msg" role="status" hidden></div>
<div class="card" id="pendCard" hidden><h2>等你確認的綁定申請</h2><div id="pending"></div></div>
<div class="card"><h2>優惠券庫存</h2><div id="stock">讀取中…</div></div>
<div class="card"><h2>會員 <span id="count"></span></h2><input id="q" type="search" placeholder="搜尋車牌" aria-label="搜尋車牌"><div id="members" style="margin-top:14px"></div></div>
<div class="card"><h2>最近洗車紀錄</h2><div id="washes"></div></div>
</main><script>
{
const $=id=>document.getElementById(id);let data=null;
const el=(tag,cls,text)=>{const e=document.createElement(tag);if(cls)e.className=cls;if(text!==undefined)e.textContent=text;return e;};
const when=s=>{const d=new Date(s);return isNaN(d)?'':d.toLocaleString('zh-TW',{timeZone:'Asia/Taipei',month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});};
const norm=s=>s.normalize('NFKC').toUpperCase().replace(/[^A-Z0-9]/g,'');
const say=(t,bad)=>{$('msg').hidden=!t;$('msg').className=bad?'err':'';$('msg').textContent=t;};
async function api(path,body){const r=await fetch('/api/points/'+path,body?{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)}:{cache:'no-store'});
let d={};try{d=await r.json();}catch{throw new Error('登入可能已過期，請重新整理頁面');}if(!r.ok)throw new Error(d.error||'發生錯誤');return d;}
async function act(btn,path,body,done){const all=[...document.querySelectorAll('button')];all.forEach(b=>b.disabled=true);say('處理中…');
try{const d=await api(path,body);await load();say('✅ '+(typeof done==='function'?done(d):done));}catch(e){all.forEach(b=>b.disabled=false);say('❌ '+e.message,true);}}
const button=(text,cls,fn)=>{const b=el('button',cls,text);b.type='button';b.addEventListener('click',()=>fn(b));return b;};
function drawPending(){const box=$('pending');box.replaceChildren();$('pendCard').hidden=!data.pending.length;
for(const p of data.pending){const r=el('div','row');r.append(el('div','plate',p.plate),el('div','sub','這個車牌已被另一個帳號綁定　'+when(p.created_at)));
const a=el('div','acts');a.append(button('核准，改綁給新申請人','main',b=>{if(confirm(p.plate+' 會從原本的帳號移到新申請人，確定嗎？'))act(b,'approve',{vehicleId:p.id},p.plate+' 已核准');}),
button('不核准','',b=>{if(confirm('不核准 '+p.plate+' 的申請？'))act(b,'reject',{vehicleId:p.id},p.plate+' 已拒絕');}));r.append(a);box.append(r);}}
function drawStock(){const box=$('stock');box.replaceChildren();const sum=f=>data.stock.filter(f).reduce((n,s)=>n+Number(s.n),0);
const free=s=>s.status==='available'&&s.valid_to>=data.today;const now=sum(s=>free(s)&&s.valid_from<=data.today);
const t=el('div','top');t.append(el('span','','現在可以發的券'),el('span','pts',now+' 張'));box.append(t);
if(now<=3)box.append(el('div','sub','⚠️ 庫存偏低，請補新的優惠券'));
for(const s of data.stock.filter(free))box.append(el('div','sub',s.valid_from+' 到 '+s.valid_to+'：'+s.n+' 張'));
box.append(el('div','sub','已發出：'+sum(s=>s.status==='issued')+' 張'));
if(data.waitingRewards){box.append(el('div','sub','⚠️ 有 '+data.waitingRewards+' 位集滿但還沒拿到券'));const a=el('div','acts');a.append(button('補發優惠券','main',b=>act(b,'fulfill',{},d=>'補發 '+d.fulfilled+' 張，還有 '+(d.waiting-d.fulfilled)+' 位等待')));box.append(a);}}
function drawMembers(){const box=$('members');box.replaceChildren();const q=norm($('q').value);
const list=data.members.filter(m=>!q||norm(m.plates||'').includes(q));$('count').textContent='（'+data.members.length+'）';
if(!list.length)box.append(el('div','sub',data.members.length?'找不到這個車牌':'還沒有人綁定'));
for(const m of list){const r=el('div','row');const t=el('div','top');const name=(m.plates||'').split(',').filter(Boolean).join('、')||'（目前沒有綁定車牌）';
t.append(el('span','plate',name),el('span','pts',m.balance+' 點'));r.append(t,el('div','sub','加入：'+when(m.created_at)));
const f=el('div','form');f.hidden=true;const n=el('input');n.inputMode='numeric';n.placeholder='點數';n.setAttribute('aria-label','點數');const note=el('input');note.placeholder='原因（例：機器沒辨識到）';note.maxLength=200;note.setAttribute('aria-label','原因');f.append(n,note);
const send=(b,sign)=>{const v=Number(n.value.normalize('NFKC'));if(!Number.isInteger(v)||v<1||v>100){say('❌ 點數要填 1 到 100 的整數',true);n.focus();return;}
if(confirm(name+' 要'+(sign>0?'加 ':'扣 ')+v+' 點，確定嗎？'))act(b,'adjust',{userId:m.line_user_id,delta:sign*v,note:note.value},d=>name+' 現在 '+d.balance+' 點');};
const a=el('div','acts');a.hidden=true;a.append(button('加點','main',b=>send(b,1)),button('扣點','',b=>send(b,-1)));
const o=el('div','acts');o.append(button('調整點數','',()=>{f.hidden=a.hidden=!f.hidden;if(!f.hidden)n.focus();}));r.append(o,f,a);box.append(r);}}
function drawWashes(){const box=$('washes');box.replaceChildren();const st={counted:'已加 1 點',unbound:'沒有綁定',too_soon:'間隔太短，不重複加點'};
if(!data.recentWashes.length)box.append(el('div','sub','還沒有洗車紀錄（車牌攝影機裝好後才會有）'));
for(const w of data.recentWashes){const r=el('div','row');const t=el('div','top');t.append(el('span','plate',w.plate),el('span','sub',when(w.washed_at)));r.append(t,el('div','sub',st[w.status]||w.status));box.append(r);}}
async function load(){data=await api('overview');drawPending();drawStock();drawMembers();drawWashes();}
$('q').addEventListener('input',()=>data&&drawMembers());
load().catch(e=>{$('stock').textContent='';say('❌ 讀取失敗：'+e.message,true);});
}
</script></body></html>`;
