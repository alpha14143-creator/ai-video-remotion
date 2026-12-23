// 手機畫面（單頁，網址 # 切換：首頁 / 專案 / 交付新工作）
export const PAGE = `<!doctype html><html lang="zh-Hant"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover"><meta name="robots" content="noindex">
<meta name="theme-color" content="#15191b"><meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="工作室"><link rel="manifest" href="/manifest.webmanifest"><link rel="apple-touch-icon" href="/apple-touch-icon.png"><link rel="icon" href="/apple-touch-icon.png">
<title>AI 影片工作室</title><style>
:root{--bg:#15191b;--panel:#1d2326;--line:#2c3438;--ink:#e8eeea;--mute:#93a69d;--amber:#f2c230;--ok:#35c27f;--bad:#e0564f;--blue:#6fb3ff}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.6 system-ui,-apple-system,"Noto Sans TC","PingFang TC",sans-serif}
main{width:min(100% - 28px,640px);margin:0 auto;padding:14px 0 96px}
header{display:flex;align-items:center;justify-content:space-between;gap:8px;margin-bottom:12px}h1{font-size:20px;margin:0}.who{color:var(--mute);font-size:12px}
.card{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:14px;margin-bottom:12px}
.card h2{margin:0 0 8px;font-size:16px;color:var(--amber)}.mute{color:var(--mute);font-size:13px}
.item{display:block;color:inherit;text-decoration:none;padding:12px 0;border-top:1px solid var(--line)}.item:first-of-type{border-top:0}
.item b{display:block}.tag{display:inline-block;font-size:12px;padding:1px 8px;border-radius:99px;background:#2a3135;color:var(--mute);margin-right:6px}
.tag.wait{background:#3a2d0c;color:var(--amber)}.tag.ok{background:#123326;color:#5fd99c}#ptr{position:fixed;left:50%;top:-36px;margin-left:-70px;width:140px;text-align:center;padding:6px 0;border-radius:99px;background:#1c2327;color:var(--mute);font-size:13px;opacity:0;transition:opacity .15s;z-index:50;pointer-events:none}html,body{overscroll-behavior-y:contain}.tag.run{background:#10304a;color:#7cc4ff}.tag.xm{background:#13283d;color:var(--blue)}.tag.mu{background:#2d1838;color:#e3a6ff}
.steps{display:flex;gap:3px;margin:8px 0 2px}.steps i{flex:1;height:6px;border-radius:3px;background:#2c3438}.steps i.done{background:var(--ok)}.steps i.cur{background:var(--amber)}
.stepname{font-size:12px;color:var(--mute)}.item .mute{white-space:pre-line}
.ev{border-top:1px solid var(--line);padding:12px 0}.ev:first-child{border-top:0}.ev .meta{font-size:12px;color:var(--mute)}
.ev .msg{white-space:pre-wrap;word-break:break-word;margin-top:2px}.ev.need{background:#221d0c;margin:0 -14px;padding:12px 14px;border-radius:10px}
.media{display:grid;grid-template-columns:repeat(auto-fill,minmax(140px,1fr));gap:6px;margin-top:8px}.media img{width:100%;border-radius:8px;display:block}
.media video{grid-column:1/-1;width:100%;border-radius:8px;background:#000}.media audio{grid-column:1/-1;width:100%}.media img{cursor:zoom-in}
.lb{position:fixed;inset:0;z-index:50;background:rgba(0,0,0,.92);display:flex;flex-direction:column;align-items:center;justify-content:center;padding:12px;padding-top:calc(12px + env(safe-area-inset-top))}.lb img{max-width:100%;max-height:80vh;object-fit:contain;border-radius:8px}.lb button{margin-top:16px;min-height:50px;min-width:160px;border:0;border-radius:12px;background:var(--amber);color:#15191b;font:800 17px inherit}
.opts{display:flex;flex-wrap:wrap;gap:8px;margin-top:10px}.opts button{flex:1 1 40%;min-height:50px;border-radius:12px;border:2px solid var(--line);background:#111517;color:var(--ink);font:700 16px inherit}
.opts button[aria-pressed=true]{border-color:var(--amber);background:#2a2410}
label{display:block;font-size:14px;color:var(--mute);margin:12px 0 4px}input,textarea,select{width:100%;font:16px inherit;color:var(--ink);background:#111517;border:1px solid #3a4448;border-radius:10px;padding:12px}
textarea{min-height:76px;resize:vertical}.go{width:100%;min-height:52px;margin-top:14px;border:0;border-radius:12px;background:var(--amber);color:#15191b;font:800 17px inherit}
.go:disabled{opacity:.5}.out{margin-top:10px;font-weight:700}.out.ok{color:#5fd99c}.out.err{color:#ff8a82}
nav{position:fixed;left:0;right:0;bottom:0;display:flex;background:#101416;border-top:1px solid var(--line);padding-bottom:env(safe-area-inset-bottom)}
nav a{flex:1;text-align:center;padding:12px 0;color:var(--mute);text-decoration:none;font-weight:700}nav a.on{color:var(--amber)}
a{color:var(--amber)}.back{display:inline-block;margin-bottom:8px}[hidden]{display:none!important}.err-box{border-color:#6b2a26;background:#2d1816;color:#ffb3ad}
.ups{display:flex;flex-direction:column;gap:8px}.up{display:flex;gap:10px;align-items:flex-start;background:#111517;border:1px solid var(--line);border-radius:12px;padding:8px}
.up img{width:76px;height:76px;object-fit:cover;border-radius:8px;flex:none;background:#fff}.upf{flex:1;display:flex;flex-direction:column;gap:6px;min-width:0}.upf select,.upf input{padding:8px 10px;font-size:15px}
.ups-st{font-size:12px;color:var(--mute)}.ups-st.ok{color:#5fd99c}.ups-st.err{color:#ff8a82}.del{flex:none;width:36px;height:36px;border-radius:99px;border:0;background:#2a3135;color:var(--ink);font-size:16px}
.lay{border:1px solid var(--line);border-radius:12px;padding:10px;margin:12px 0 4px;background:#111517}.lay h3{margin:0 0 4px;font-size:15px;color:var(--amber)}
.upbtn{display:block;text-align:center;margin:8px 0 0;padding:12px;border:2px dashed #3a4448;border-radius:12px;color:var(--amber);font-weight:700;font-size:16px;cursor:pointer}
.opts.three button{flex:1 1 28%;min-height:48px;padding:4px 6px;font-size:14px;line-height:1.3}.opts.five button{flex:1 1 17%;min-height:44px;padding:4px 2px;font-size:14px}#kelvin button{font-size:13px}.kin{display:flex;align-items:center;gap:8px;margin-top:8px}.kin input{flex:1}.kd{display:inline-block;width:10px;height:10px;border-radius:99px;margin-right:5px;vertical-align:middle;border:1px solid #0006}
.pv{position:relative;border-radius:12px;overflow:hidden;aspect-ratio:16/10;background:#000}.pv img{width:100%;height:100%;object-fit:cover;display:block}.pv i{position:absolute;inset:0;mix-blend-mode:multiply;pointer-events:none}.pv i#pvT{mix-blend-mode:soft-light}
.pv span{position:absolute;left:8px;bottom:8px;background:#000a;color:#fff;font-size:13px;padding:2px 10px;border-radius:99px}
.sw{display:flex;align-items:center;gap:10px;color:var(--ink);font-size:15px;background:#111517;border:1px solid var(--line);border-radius:12px;padding:12px}.sw input{width:22px;height:22px;accent-color:var(--amber);margin:0}
.opts.chips button{flex:0 1 auto;min-height:42px;padding:0 14px;font-size:15px}
.link{background:none;border:0;color:var(--amber);font:600 14px inherit;padding:6px 0;margin-top:4px}.tag.nan{background:#2b2418;color:#e6c08a}
.tabs{display:flex;gap:6px;margin:0 0 6px}.tabs button{flex:1;min-height:44px;border-radius:10px;border:1px solid var(--line);background:#111517;color:var(--mute);font:700 15px inherit;padding:0 4px}.tabs button[aria-selected=true]{border-color:var(--amber);color:var(--amber);background:#2a2410}
.acts{display:flex;flex-wrap:wrap;gap:8px;margin-top:12px}.acts button{flex:1 1 40%;min-height:48px;border-radius:12px;border:1px solid #3a4448;background:#111517;color:var(--ink);font:700 15px inherit}.acts button.bad{border-color:#6b2a26;color:#ff8a82}.acts button.sure{background:var(--bad);border-color:var(--bad);color:#fff}.acts .ask{flex:1 1 100%;font-size:14px;white-space:pre-line}
.phead{display:flex;align-items:center;justify-content:space-between;gap:8px}.phead h2{margin:0}.phead button{min-height:44px;padding:0 12px;margin:-6px -8px 0 0;background:none;border:0;color:var(--amber);font:700 15px inherit}
.item.pick{display:flex;gap:12px;align-items:flex-start;margin:0;font-size:16px;color:var(--ink);cursor:pointer}.item.pick input{flex:none;width:24px;height:24px;margin:2px 0 0;accent-color:var(--amber)}.item.pick>div{flex:1;min-width:0}
#bar{position:fixed;left:0;right:0;bottom:calc(49px + env(safe-area-inset-bottom));z-index:40;background:#101416;border-top:1px solid var(--line);padding:4px 14px 10px}#bar .in{width:min(100%,640px);margin:0 auto}#bar .acts{margin-top:8px}#bar .acts button:disabled{opacity:.45}body.picking main{padding-bottom:230px}
.badge{background:var(--bad);color:#fff;border-radius:99px;font-size:12px;padding:0 7px;margin-left:4px}
</style></head><body><main>
<header><h1>AI 影片工作室</h1><span class="who">__EMAIL__</span></header>
<div class="card err-box" id="err" hidden>__MSG__</div>
<div id="view"></div>
</main>
<nav id="nav"><a href="#/" data-nav="home">首頁</a><a href="#/new" data-nav="new">交付工作</a></nav>
<script>
{
const $=id=>document.getElementById(id);
const esc=s=>String(s??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fmt=t=>{if(!t)return'';const d=new Date(t);return d.toLocaleString('zh-TW',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false});};
const view=$('view');let STAGES=[];
if($('err').textContent.trim()){$('err').hidden=false;$('nav').hidden=true;}
async function api(path,opt){const r=await fetch(path,Object.assign({cache:'no-store'},opt));const d=await r.json().catch(()=>({error:'讀取失敗'}));if(!r.ok)throw new Error(d.error||'讀取失敗');return d;}
const post=(path,body)=>api(path,{method:'POST',headers:{'content-type':'application/json'},body:JSON.stringify(body)});
function steps(stage){return '<div class="steps">'+STAGES.map((s,i)=>'<i class="'+(i<stage?'done':i===stage?'cur':'')+'"></i>').join('')+'</div><div class="stepname">目前：'+esc(STAGES[stage]||'')+'</div>';}
function typeTag(t){return t&&t!=='影片'?'<span class="tag mu">'+(t==='平面圖變實景'?'🏠 ':t==='格局對比'?'⚖️ ':'🎤 ')+esc(t)+'</span>':'';}
function seriesTag(s){return '<span class="tag '+(s==='XMOTO'?'xm':s==='日常所'?'nan':'')+'">'+esc(s)+'</span>';}
function statusTag(s){return '<span class="tag '+(s==='等你決定'?'wait':s==='完成'?'ok':s==='進行中'?'run':'')+'">'+(s==='進行中'?'⚙️ ':s==='等總監處理'||s==='等待中'?'⏸ ':'')+esc(s)+'</span>';}
function media(list){if(!list||!list.length)return'';return '<div class="media">'+list.map(k=>{const u='/media/'+encodeURIComponent(k).replace(/%2F/g,'/');
if(/\\.(mp4|mov|webm)$/i.test(k))return '<video src="'+u+'" controls playsinline preload="metadata"></video>';if(/\\.(mp3|wav|m4a)$/i.test(k))return '<audio src="'+u+'" controls preload="none"></audio>';return '<img src="'+u+'" loading="lazy" alt="" data-big="'+u+'">';}).join('')+'</div>';}
function bigImg(u){const d=document.createElement('div');d.className='lb';d.innerHTML='<img alt=""><button type="button">✕ 關閉</button>';d.querySelector('img').src=u;d.onclick=()=>d.remove();document.body.appendChild(d);}
document.addEventListener('click',e=>{const t=e.target;if(t.tagName==='IMG'&&t.dataset.big){e.preventDefault();bigImg(t.dataset.big);}});
const parse=s=>{try{const v=JSON.parse(s||'[]');return Array.isArray(v)?v:[];}catch{return[];}};
function setNav(n){document.querySelectorAll('[data-nav]').forEach(a=>a.classList.toggle('on',a.dataset.nav===n));}

async function notifyTest(){const b=document.getElementById('ntest'),o=document.getElementById('nout');b.disabled=true;o.className='out';o.textContent='寄送中…';const r=await fetch('/api/notify-test',{method:'POST'});const d=await r.json().catch(()=>({error:'讀取失敗'}));b.disabled=false;if(d.ok){o.className='out ok';o.textContent='已寄出到 '+d.to+'，請到信箱查看（也看一下垃圾郵件）';}else{o.className='out err';o.textContent='寄送失敗：'+(d.error||'未知錯誤');}}
async function wakeNow(btn,out){btn.disabled=true;out.className='out';out.textContent='叫醒中…';try{const r=await fetch('/api/wake',{method:'POST'});const d=await r.json().catch(()=>({reason:'讀取失敗'}));if(d.ok){out.className='out ok';out.textContent='✅ 已叫醒總監，約 1～2 分鐘內開始處理，往下拉可更新進度';}else{out.className='out err';out.textContent=(d.reason==='沒有待辦'?'目前沒有要總監處理的事':'⚠️ '+(d.reason||'叫醒失敗'));btn.disabled=false;}}catch(e){out.className='out err';out.textContent='❌ '+e.message;btn.disabled=false;}}
function wakeBox(){return '<div class="card"><div class="mute">你的決定已送出，總監 5 分鐘內會自動被叫醒；急的話可以直接叫醒。</div><button class="go" id="wakebtn">🔔 立即叫醒總監</button><div class="out" id="wakeout"></div></div>';}
function bindWake(){const b=document.getElementById('wakebtn');if(b)b.onclick=()=>wakeNow(b,document.getElementById('wakeout'));}
const TRASHED='已刪除';const TABS=[['run','進行中'],['done','已完成'],['trash','回收桶']];let tab='run';
const tabOf=s=>s===TRASHED?'trash':s==='完成'||s==='取消'?'done':'run';
const EMPTY={run:'目前沒有進行中的專案，按下方「交付工作」開始。',done:'還沒有完成的專案。',trash:'回收桶是空的。'};
function projItem(p){return '<a class="item" href="#/p/'+encodeURIComponent(p.id)+'">'+seriesTag(p.series)+typeTag(p.type)+statusTag(p.status)+'<b>'+esc(p.title)+'</b>'+(tabOf(p.status)==='run'?steps(p.stage):'')+'<span class="mute">更新：'+fmt(p.updated_at)+(p.credits?'　花費：'+esc(p.credits):'')+'</span></a>';}
let picking=false;const picked=new Set();
function endPick(){picking=false;picked.clear();document.body.classList.remove('picking');const b=$('bar');if(b)b.remove();}
function showTab(list){const by={run:[],done:[],trash:[]};list.forEach(p=>by[tabOf(p.status)].push(p));const cur=by[tab];
$('tabs').innerHTML=TABS.map(([k,n])=>'<button type="button" role="tab" data-tab="'+k+'" aria-selected="'+(k===tab)+'">'+n+' '+by[k].length+'</button>').join('');
$('tabs').querySelectorAll('button').forEach(b=>b.onclick=()=>{endPick();tab=b.dataset.tab;showTab(list);});
const pb=$('pickbtn');pb.hidden=!cur.length;pb.textContent=picking?'取消':'選取';pb.onclick=()=>{if(picking)endPick();else picking=true;showTab(list);};
$('plist').innerHTML=(picking?cur.map(p=>'<label class="item pick"><input type="checkbox" data-pick="'+esc(p.id)+'"'+(picked.has(p.id)?' checked':'')+'><div>'+seriesTag(p.series)+typeTag(p.type)+statusTag(p.status)+'<b>'+esc(p.title)+'</b><span class="mute">更新：'+fmt(p.updated_at)+'</span></div></label>'):cur.map(projItem)).join('')||'<p class="mute">'+EMPTY[tab]+'</p>';
if(picking)pickBar(cur);}
// 批量操作列：固定在畫面下方，不用滑到底；一個一個送出，失敗的會列出來
function pickBar(cur){document.body.classList.add('picking');let bar=$('bar');if(!bar){bar=document.createElement('div');bar.id='bar';document.body.appendChild(bar);}
bar.innerHTML='<div class="in"><div class="acts" id="bacts"></div><div class="out" id="bout" role="status"></div></div>';const box=$('bacts'),out=$('bout');const boxes=[...$('plist').querySelectorAll('[data-pick]')];
const menu=()=>{const n=picked.size,all=n===cur.length;box.innerHTML='<button type="button" id="ball">'+(all?'取消全選':'全選')+'</button>'+(tab==='trash'?['restore','purge']:['trash']).map(a=>'<button type="button" data-bact="'+a+'"'+(a==='restore'?'':' class="bad"')+(n?'':' disabled')+'>'+ACT[a][0]+'（'+n+'）</button>').join('');
$('ball').onclick=()=>{picked.clear();if(!all)cur.forEach(p=>picked.add(p.id));boxes.forEach(b=>b.checked=!all);menu();};box.querySelectorAll('[data-bact]').forEach(b=>b.onclick=()=>ask(b.dataset.bact));};
boxes.forEach(b=>b.onchange=()=>{if(b.checked)picked.add(b.dataset.pick);else picked.delete(b.dataset.pick);out.textContent='';menu();});
const ask=a=>{const ids=cur.filter(p=>picked.has(p.id));const n=ids.length;const lock=v=>boxes.forEach(b=>b.disabled=v);lock(true);out.textContent='';
const text={trash:'要刪除這 '+n+' 個專案嗎？\\n會先移到回收桶，可以還原。進行中的會停止，還沒決定的事項會作廢。',restore:'要還原這 '+n+' 個專案嗎？\\n還沒完成的會先停在「暫停」。',purge:'要永久刪除這 '+n+' 個專案嗎？無法還原！\\nApp 裡的紀錄、圖片、影片都會刪掉。電腦資料夾裡的檔案不會動。'}[a];
box.innerHTML='<div class="ask">'+esc(text)+'</div><button type="button" id="bno">先不要</button><button type="button" id="byes"'+(a==='restore'?'':' class="sure"')+'>確定'+{trash:'刪除',restore:'還原',purge:'永久刪除'}[a]+' '+n+' 個</button>';
$('bno').onclick=()=>{lock(false);menu();};
$('byes').onclick=async()=>{box.querySelectorAll('button').forEach(b=>b.disabled=true);const bad=[];out.className='out';for(let i=0;i<n;i++){out.textContent='處理中 '+(i+1)+'／'+n+'…';try{await post('/api/projects/'+encodeURIComponent(ids[i].id)+'/action',{action:a});}catch(e){bad.push(ids[i].title+'：'+e.message);}}
endPick();if((location.hash||'#/')!=='#/')return;await home();const m=$('pmsg');if(m){m.className='out '+(bad.length?'err':'ok');m.style.whiteSpace='pre-line';m.textContent=(bad.length?'完成 '+(n-bad.length)+' 個，失敗 '+bad.length+' 個：\\n'+bad.join('\\n'):'✅ 已'+{trash:'移到回收桶',restore:'還原',purge:'永久刪除'}[a]+' '+n+' 個');}};};menu();}
// 專案操作：第一下顯示說明，第二下才真的執行
const ACT={stop:['⏹ 停止專案','確定要停止嗎？\\n還沒決定、或同意了但還沒開始的事項會作廢。已經送出去生成的無法收回。'],resume:['▶️ 繼續專案','確定要繼續嗎？\\n總監會重新接手，要花錢的項目會再問你一次。'],trash:['🗑 刪除','確定要刪除嗎？\\n會先移到回收桶，之後可以還原。'],restore:['↩️ 還原','確定要還原嗎？\\n還沒完成的專案會先停在「暫停」。'],purge:['❌ 永久刪除','永久刪除後無法還原！\\nApp 裡的紀錄、圖片、影片都會刪掉。電腦資料夾裡的檔案不會動。']};
function actsOf(s){return s===TRASHED?['restore','purge']:s==='暫停'?['resume','trash']:s==='完成'||s==='取消'?['trash']:['stop','trash'];}
function actBox(){return '<div class="acts" id="acts"></div><div class="out" id="actout"></div>';}
function bindActs(p){const here=location.hash;const box=$('acts'),out=$('actout');const bad=a=>a==='trash'||a==='purge'?' class="bad"':'';
const menu=()=>{box.innerHTML=actsOf(p.status).map(a=>'<button type="button" data-act="'+a+'"'+bad(a)+'>'+ACT[a][0]+'</button>').join('');box.querySelectorAll('button').forEach(b=>b.onclick=()=>ask(b.dataset.act));};
const ask=a=>{out.textContent='';box.innerHTML='<div class="ask">'+esc(ACT[a][1])+'</div><button type="button" id="actno">先不要</button><button type="button" id="actyes" class="'+(bad(a)?'sure':'')+'">確定'+esc(ACT[a][0].replace(/^[^\u4e00-\u9fff]+/,''))+'</button>';$('actno').onclick=menu;
$('actyes').onclick=async()=>{box.querySelectorAll('button').forEach(b=>b.disabled=true);out.className='out';out.textContent='處理中…';try{await post('/api/projects/'+encodeURIComponent(p.id)+'/action',{action:a});if(location.hash!==here)return;if(a==='trash'||a==='purge'){tab=a==='purge'?'trash':tabOf(p.status);location.hash='#/';}else project(p.id);}catch(e){out.className='out err';out.textContent='❌ '+e.message;menu();}};};menu();}
async function home(){const here=location.hash;setNav('home');view.innerHTML='<div class="card mute">讀取中…</div>';
try{const d=await api('/api/overview');if(location.hash!==here)return;STAGES=d.stages;
const pend=d.pending.length?d.pending.map(e=>'<a class="item" href="#/p/'+encodeURIComponent(e.project_id)+'"><span class="tag wait">'+esc(e.kind)+'</span><b>'+esc(e.title)+'</b><span class="mute">'+esc(e.message.slice(0,60))+'</span></a>').join(''):'<p class="mute">目前沒有需要你處理的事 👍</p>';
const waiting=d.projects.some(p=>p.status==='等總監處理');
view.innerHTML=(waiting?wakeBox():'')+'<div class="card"><h2>待你處理'+(d.pending.length?'<span class="badge">'+d.pending.length+'</span>':'')+'</h2>'+pend+'</div><div class="card"><div class="phead"><h2>專案</h2><button type="button" id="pickbtn" hidden>選取</button></div><div class="out" id="pmsg" role="status"></div><div class="tabs" id="tabs" role="tablist"></div><div id="plist"></div></div><div class="card"><h2>通知</h2><div class="mute">有「等你決定」的事項時，會寄 Email 給你。</div><button class="go" id="ntest">寄測試通知信</button><div class="out" id="nout"></div></div>';document.getElementById('ntest').onclick=notifyTest;showTab(d.projects);bindWake();}
catch(e){view.innerHTML='<div class="card err-box">讀取失敗：'+esc(e.message)+'</div>';}}

async function project(id){const here=location.hash;setNav('');view.innerHTML='<div class="card mute">讀取中…</div>';
try{const d=await api('/api/projects/'+encodeURIComponent(id));if(location.hash!==here)return;STAGES=d.stages;const p=d.project;let req={};try{req=JSON.parse(p.request_json||'{}');}catch{}
if(req.followRef)req.followText='是（格局照平面圖）';const xa=(req.assets||[]).filter(a=>!/^格局/.test(a.role));
const reqHtml=['type:類型','bgm:背景音樂','vocal:誰來唱','space:空間','people:人物','spaces:要拍的空間','followText:照參考圖','style:風格','time:時段','kelvin:燈光色溫','camera:運鏡','opening:開場','transition:轉場','ending:片尾提問','ratio:比例','topic:主題／方向','length:長度','must:一定要有','avoid:不要出現','budget:預算','deadline:截止'].map(x=>{const[k,l]=x.split(':');const v=Array.isArray(req[k])?req[k].join('、'):req[k];return v?'<div style="white-space:pre-line"><span class="mute">'+l+'：</span>'+esc(v)+'</div>':'';}).join('')+(req.layouts||[]).map(L=>'<div class="lay"><h3>格局 '+esc(L.label)+(L.name?'｜'+esc(L.name):'')+'</h3><div style="white-space:pre-line"><span class="mute">人物動作：</span>'+esc(L.action)+'</div>'+media(L.images)+'</div>').join('')+(xa.length?'<div><span class="mute">附圖：</span>'+esc(xa.map(a=>a.role+(a.note?'（'+a.note+'）':'')).join('、'))+'</div>'+media(xa.map(a=>a.key)):'');
const evs=d.events.map(e=>{const need=e.needs_decision&&!e.decision;const opts=parse(e.options_json);
let dec='';if(need){dec='<div class="opts" data-ev="'+e.id+'">'+(opts.length?opts:['好','不好']).map(o=>'<button type="button" data-opt="'+esc(o)+'">'+esc(o)+'</button>').join('')+'</div><label>補充說明（例：退回第 3 鏡太暗）</label><textarea data-note="'+e.id+'" maxlength="500"></textarea><button class="go" data-send="'+e.id+'">送出決定</button><p class="out" data-out="'+e.id+'"></p>';}
else if(e.needs_decision){dec='<div class="mute">✅ 已決定：'+esc(e.decision)+(e.decision_note?'（'+esc(e.decision_note)+'）':'')+'　'+fmt(e.decided_at)+'</div>';}
return '<div class="ev'+(need?' need':'')+'"><div class="meta">'+fmt(e.at)+'　'+esc(e.actor)+'　<span class="tag'+(need?' wait':'')+'">'+esc(e.kind)+'</span></div><div class="msg">'+esc(e.message)+'</div>'+media(parse(e.media_json))+dec+'</div>';}).join('');
view.innerHTML='<a class="back" href="#/">← 回首頁</a><div class="card">'+seriesTag(p.series)+typeTag(req.type)+statusTag(p.status)+'<h2 style="margin-top:6px">'+esc(p.title)+'</h2>'+steps(p.stage)+(p.credits?'<div class="mute">花費：'+esc(p.credits)+'</div>':'')+actBox()+(reqHtml?'<details style="margin-top:8px"><summary class="mute">需求單</summary>'+reqHtml+'</details>':'')+'</div>'+(p.status==='等總監處理'?wakeBox():'')+'<div class="card"><h2>工作紀錄</h2>'+(evs||'<p class="mute">還沒有紀錄</p>')+'</div>';bindWake();bindActs(p);
view.querySelectorAll('.opts').forEach(g=>g.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{g.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));g.dataset.pick=b.dataset.opt;const o=view.querySelector('[data-out="'+g.dataset.ev+'"]');if(o.classList.contains('err'))o.textContent='';})));
view.querySelectorAll('[data-send]').forEach(btn=>btn.addEventListener('click',async()=>{const ev=btn.dataset.send;const g=view.querySelector('.opts[data-ev="'+ev+'"]');const out=view.querySelector('[data-out="'+ev+'"]');
if(!g.dataset.pick){out.className='out err';out.textContent='👆 請先點上面一個選項（例如「同意製作」或「要修改」），補充說明會一起送出';g.scrollIntoView({behavior:'smooth',block:'center'});return;}
btn.disabled=true;out.className='out';out.textContent='送出中…';try{await post('/api/events/'+ev+'/decision',{decision:g.dataset.pick,note:view.querySelector('[data-note="'+ev+'"]').value});out.className='out ok';out.textContent='✅ 已送出，總監 5 分鐘內會自動被叫醒（急的話可按「立即叫醒總監」）';setTimeout(()=>project(id),1200);}
catch(e){out.className='out err';out.textContent='❌ '+e.message;btn.disabled=false;}}));}
catch(e){view.innerHTML='<a class="back" href="#/">← 回首頁</a><div class="card err-box">讀取失敗：'+esc(e.message)+'</div>';}}

function newJob(){setNav('new');
view.innerHTML='<div class="card"><h2>交付新工作</h2><label>工作類型</label><div class="opts" id="types"><button type="button" data-t="影片">🎬 影片</button><button type="button" data-t="唱跳影片">🎤 唱跳影片</button><button type="button" data-t="平面圖變實景">🏠 平面圖變實景</button><button type="button" data-t="格局對比">⚖️ 格局對比</button></div>'+
'<label>系列</label><select id="series"><option value="">請選擇</option><option>小玥小則</option><option>XMOTO</option><option>日常所</option></select>'+
'<label>標題</label><input id="title" maxlength="40" placeholder="例：天冷也要洗車">'+
'<div data-for="平面圖變實景"><label>平面圖（必填，1～3 張）</label><div class="ups" id="planList"></div><label class="upbtn">📐 上傳平面圖<input type="file" accept="image/*" multiple id="planFile" hidden></label>'+
'<label>材質與參考圖</label><p class="mute" style="margin:0 0 6px">牆面、地板、天花板、櫃體、家具…每張選用途，可註明用在哪裡（例：客廳主牆）</p><div class="ups" id="matList"></div><label class="upbtn">🧱 上傳材質圖<input type="file" accept="image/*" multiple id="matFile" hidden></label>'+
'<label>要拍的空間（可多選，依序出場）</label><div class="opts chips" id="spaces"></div>'+
'<div id="refBox" hidden><label class="sw"><input type="checkbox" id="followRef"> 照參考圖的風格、色調製作</label><p class="mute" style="margin:2px 0 0">格局照平面圖；有標用途的材質照材質圖。</p></div>'+
'</div>'+
'<div data-for="格局對比"><label>空間</label><select id="cmpSpace"></select>'+
'<label>人物設定（必填）</label><textarea id="people" maxlength="300" placeholder="例：30 歲夫妻。男：黑短髮、炭灰短袖；女：及肩髮、酒紅睡衣"></textarea>'+
'<div class="lay"><h3>格局 A</h3><label>平面圖（必填，可再加 2 張參考照片）</label><div class="ups" id="layAList"></div><label class="upbtn">📐 上傳格局 A<input type="file" accept="image/*" multiple id="layAFile" hidden></label>'+
'<label>名稱／賣點（可不填）</label><input id="layAName" maxlength="40" placeholder="例：乾濕分離、有浴缸">'+
'<label>人物動作提示詞（必填）</label><textarea id="layAAct" maxlength="500" placeholder="例：女生睡在床上；男生起床走進浴室洗臉，再繞回臥室到更衣間拿襯衫"></textarea></div>'+
'<div class="lay"><h3>格局 B</h3><label>平面圖（必填，可再加 2 張參考照片）</label><div class="ups" id="layBList"></div><label class="upbtn">📐 上傳格局 B<input type="file" accept="image/*" multiple id="layBFile" hidden></label>'+
'<label>名稱／賣點（可不填）</label><input id="layBName" maxlength="40" placeholder="例：起床→更衣→洗漱一條線">'+
'<label>人物動作提示詞（必填）</label><textarea id="layBAct" maxlength="500" placeholder="例：男生起床穿過更衣間到浴室洗臉，順手拿襯衫，回到床邊坐下，女生醒來靠在他肩上"></textarea></div>'+
'<label>人物、風格參考圖（可不填）</label><div class="ups" id="cmpRefList"></div><label class="upbtn">🧑 上傳參考圖<input type="file" accept="image/*" multiple id="cmpRefFile" hidden></label>'+
'</div>'+
'<div data-for="平面圖變實景 格局對比">'+
'<div id="styleBox"><label>風格</label><select id="style"></select></div>'+
'<label>時段</label><div class="opts five" id="time"></div><label>室內燈光色溫</label><div class="opts three" id="kelvin"></div><div class="kin"><input id="kelvinIn" type="number" inputmode="numeric" min="1800" max="10000" step="100" placeholder="或自己輸入 K 值（1800～10000，例：3500）"><span class="mute">K</span></div>'+
'<label>效果預覽（示意，實際以產出的圖為準）</label><div class="pv" id="pv" hidden><img id="pvImg" alt=""><i id="pvK"></i><i id="pvT"></i><span id="pvTxt"></span></div>'+
'</div>'+
'<div data-for="平面圖變實景"><label>運鏡</label><div class="opts three" id="camera"></div><label>開場方式</label><div class="opts three" id="opening"></div></div>'+
'<div data-for="格局對比"><label>A、B 中間的轉場</label><div class="opts three" id="transition"></div><label>片尾提問</label><input id="ending" maxlength="60" placeholder="你選 A 還是 B？"></div>'+
'<div data-for="平面圖變實景 格局對比"><label>畫面比例</label><div class="opts" id="ratio"></div></div>'+
'<div data-for="影片 平面圖變實景 格局對比"><label>背景音樂</label><div class="opts" id="bgms"><button type="button" data-b="要製作新的">🎵 要製作新的</button><button type="button" data-b="用資產庫現有的">📁 用資產庫現有的</button><button type="button" data-b="不需要">🚫 不需要</button></div><p class="mute" id="bgmHint"></p></div>'+
'<div data-for="唱跳影片"><label>誰來唱</label><select id="vocal"><option>女聲（小玥）</option><option>男聲（小則）</option><option>小玥小則對唱</option><option>不限</option></select></div>'+
'<label id="topicL">主題／想講什麼</label><textarea id="topic" maxlength="500"></textarea>'+
'<label>長度</label><input id="length" maxlength="20" placeholder="例：15 秒"><label>一定要有</label><textarea id="must" maxlength="300" placeholder="例：男店長、女店長都要出現"></textarea>'+
'<label>不要出現</label><textarea id="avoid" maxlength="300"></textarea><label>預算上限（可不填）</label><input id="budget" maxlength="40"><label>截止日（可不填）</label><input id="deadline" maxlength="40">'+
'<button class="go" id="send">送出給總監</button><p class="out" id="out"></p><p class="mute" id="hint" style="white-space:pre-line"></p></div>';
let type='影片';
const hints={'影片':'送出後，總監下次檢查（每小時一次）會接單。\\n企劃書和分鏡會先給你看，這兩步不花錢。','唱跳影片':'給大概方向就好。送出後，編劇部會寫好歌詞、曲風提示詞給你確認（不花錢）。\\n你按同意才製作音樂（每次約 0.05 美元、2 首候選），選好歌、量好歌曲長度，再依歌曲做唱跳影片。','平面圖變實景':'送出後，美術部先用你的平面圖和材質圖做「俯視完工圖」和各空間的關鍵畫面給你看（ChatGPT 訂閱產圖，不另外收費）。\\n你確認材質、色調對了，才估價送 FUN 做成影片（每段最長 15 秒）。','格局對比':'送出後，美術部先用 ChatGPT 訂閱把兩個格局做成俯視完工圖、人物設定圖、每鏡起點圖給你看（不另外收費）。\\n你確認後才估價送 FUN，讓人物照你寫的動作在 A、B 裡生活，中間接轉場、最後問觀眾選哪個。'};
const ph={'影片':['例：天冷也要洗車','主題／想講什麼','','例：15 秒'],'唱跳影片':['例：小玥小則刷牙歌','大概方向（歌在講什麼、想要的感覺）','例：教小朋友刷牙，輕快可愛、適合跟著跳','例：60 秒左右（以做出來的歌為準）'],'平面圖變實景':['例：豐原林宅 3 房 2 廳','補充說明（案名、坪數、想強調的地方）','例：30 坪新成屋，重點是客廳的木紋主牆和開放式廚房','例：10 秒（一段最長 15 秒）'],'格局對比':['例：主臥格局 A vs B','補充說明（想強調的差異、案名）','例：同一間 5 坪主臥，比較更衣間和浴室的動線','例：30 秒（A、B 各約 12 秒）']};
function setType(t){type=t;document.querySelectorAll('#types button').forEach(b=>b.setAttribute('aria-pressed',b.dataset.t===t));
document.querySelectorAll('[data-for]').forEach(d=>d.hidden=!d.dataset.for.split(' ').includes(t));
$('title').placeholder=ph[t][0];$('topicL').textContent=ph[t][1];$('topic').placeholder=ph[t][2];$('length').placeholder=ph[t][3];$('hint').textContent=hints[t];
if(t==='唱跳影片'&&!$('series').value)$('series').value='小玥小則';if((t==='平面圖變實景'||t==='格局對比')&&!$('series').value)$('series').value='日常所';
if(t==='平面圖變實景'||t==='格局對比'){if(!ratioSet)sel.ratio=t==='格局對比'?'9:16 直式':'16:9 橫式';loadOpts().then(()=>{markSel('ratio');preview();});}}
document.querySelectorAll('#types button').forEach(b=>b.addEventListener('click',()=>setType(b.dataset.t)));
let bgm='';const bgmHints={'要製作新的':'工作室會寫好音樂提示詞＋估價送到 App 給你確認，同意才製作；音樂先做好，影片再依音樂長度剪。','用資產庫現有的':'工作室從資產庫挑 2～3 首給你選，不花錢。','不需要':'這支影片不放背景音樂。'};
document.querySelectorAll('#bgms button').forEach(b=>b.addEventListener('click',()=>{bgm=b.dataset.b;document.querySelectorAll('#bgms button').forEach(x=>x.setAttribute('aria-pressed',x===b));$('bgmHint').textContent=bgmHints[bgm];$('out').textContent='';}));
// ---- 平面圖變實景：選項、上傳、細節調整 ----
let O=null;const sel={time:'中午',kelvin:'3000K 暖白',camera:'適中',opening:'平面圖長出牆面家具',ratio:'16:9 橫式',transition:'VS 碎片轉場'};let ratioSet=false;
function markSel(k){const g=$(k);if(g)g.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x.dataset.v===sel[k]));}const spaces=new Set();
// 色溫 K → RGB（近似），給預覽用
function k2rgb(k){const t=k/100;let r,g,b;if(t<=66){r=255;g=99.47*Math.log(t)-161.12;b=t<=19?0:138.52*Math.log(t-10)-305.04;}else{r=329.7*Math.pow(t-60,-0.1332);g=288.12*Math.pow(t-60,-0.0755);b=255;}const c=v=>Math.round(Math.max(0,Math.min(255,v)));return[c(r),c(g),c(b)];}
const TIMEFX={'清晨':{f:'brightness(.95) saturate(.9)',c:'rgb(150,175,230)',o:.18,lamp:.25},'中午':{f:'brightness(1.06) contrast(1.03)',c:'rgb(255,255,250)',o:0,lamp:.15},'午後':{f:'brightness(1.02)',c:'rgb(255,225,180)',o:.12,lamp:.2},'黃昏':{f:'brightness(.88) saturate(1.1)',c:'rgb(255,150,70)',o:.28,lamp:.35},'晚上':{f:'brightness(.55) saturate(.9)',c:'rgb(20,30,70)',o:.35,lamp:.6}};
function preview(){if(!$('pv'))return;const pool=items.filter(i=>(GRP[type]||[]).includes(i.grp));const src=(pool.find(i=>i.role==='風格參考')||pool.find(i=>i.grp==='mat'||i.grp==='cref')||pool[0]||{}).url;$('pv').hidden=!src;if(!src)return;$('pvImg').src=src;
const t=TIMEFX[sel.time]||TIMEFX['中午'];$('pvImg').style.filter=t.f;$('pvT').style.background=t.c;$('pvT').style.opacity=t.o;
const k=parseInt(sel.kelvin,10);if(k){const[r,g,b]=k2rgb(k);$('pvK').style.background='rgb('+r+','+g+','+b+')';$('pvK').style.opacity=t.lamp;}else $('pvK').style.opacity=0;
$('pvTxt').textContent=sel.time+'・'+sel.kelvin;}
async function loadOpts(){if(O)return;try{O=await api('/api/options');}catch(e){$('out').className='out err';$('out').textContent='❌ 選項讀取失敗：'+e.message;return;}
$('style').innerHTML=O.styles.map(s=>'<option>'+esc(s)+'</option>').join('');$('cmpSpace').innerHTML=O.cmpSpaces.map(s=>'<option>'+esc(s)+'</option>').join('');
['time','kelvin','camera','opening','ratio','transition'].forEach(k=>{const g=$(k);g.innerHTML=O[k+'s'].map(v=>{const n=parseInt(v,10);const dot=k==='kelvin'&&n?'<i class="kd" style="background:rgb('+k2rgb(n).join(',')+')"></i>':'';return '<button type="button" data-v="'+esc(v)+'" aria-pressed="'+(v===sel[k])+'">'+dot+esc(v)+'</button>';}).join('');
g.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{sel[k]=b.dataset.v;if(k==='ratio')ratioSet=true;g.querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed',x===b));if(k==='kelvin')$('kelvinIn').value='';preview();}));});
$('kelvinIn').oninput=()=>{const n=parseInt($('kelvinIn').value,10);if(n>=1800&&n<=10000){sel.kelvin=n+'K（自訂）';$('kelvin').querySelectorAll('button').forEach(x=>x.setAttribute('aria-pressed','false'));preview();}};
const sp=$('spaces');sp.innerHTML=O.spaces.map(v=>'<button type="button" data-v="'+esc(v)+'">'+esc(v)+'</button>').join('');
sp.querySelectorAll('button').forEach(b=>b.addEventListener('click',()=>{const v=b.dataset.v;if(spaces.has(v))spaces.delete(v);else spaces.add(v);b.setAttribute('aria-pressed',spaces.has(v));}));
$('followRef').onchange=()=>{$('styleBox').hidden=$('followRef').checked;};}
const items=[];let seq=0;
async function shrink(file,max){try{const bm=await createImageBitmap(file);const s=Math.min(1,max/Math.max(bm.width,bm.height));const c=document.createElement('canvas');c.width=Math.round(bm.width*s);c.height=Math.round(bm.height*s);const x=c.getContext('2d');x.fillStyle='#fff';x.fillRect(0,0,c.width,c.height);x.drawImage(bm,0,0,c.width,c.height);const b=await new Promise(r=>c.toBlob(r,'image/jpeg',.9));return b||file;}catch{return file;}}
const GRP={'平面圖變實景':['plan','mat'],'格局對比':['A','B','cref']};
const BOX={plan:'planList',mat:'matList',A:'layAList',B:'layBList',cref:'cmpRefList'};
function renderUps(){for(const grp in BOX){const box=BOX[grp];const list=items.filter(i=>i.grp===grp);const lay=grp==='A'||grp==='B';
$(box).innerHTML=list.map((i,n)=>'<div class="up" data-i="'+i.id+'"><img src="'+i.url+'" alt=""><div class="upf">'+(grp==='plan'?'<div class="mute">平面圖</div>':lay?'<div class="mute">'+(n?'參考照片 '+n:'格局 '+grp+' 平面圖')+'</div>':'<select data-role>'+(grp==='mat'?((O&&O.roles)||[]).filter(r=>r!=='平面圖'):((O&&O.cmpRefRoles)||[])).map(r=>'<option'+(r===i.role?' selected':'')+'>'+esc(r)+'</option>').join('')+'</select>')+
(lay?'':'<input data-note maxlength="60" placeholder="'+(grp==='plan'?'註明（例：1F、2F）':grp==='cref'?'說明（例：男主角穿著）':'用在哪裡（例：客廳主牆）')+'" value="'+esc(i.note)+'">')+'<span class="ups-st '+(i.state==='err'?'err':i.state==='ok'?'ok':'')+'">'+(i.state==='ok'?'✅ 已上傳':i.state==='err'?'❌ '+esc(i.err):'⏳ 上傳中…')+'</span></div><button type="button" class="del" aria-label="刪除">✕</button></div>').join('');
$(box).querySelectorAll('.up').forEach(el=>{const it=items.find(i=>i.id==el.dataset.i);const r=el.querySelector('[data-role]');if(r)r.onchange=()=>{it.role=r.value;renderUps();};const nt=el.querySelector('[data-note]');if(nt)nt.oninput=e=>{it.note=e.target.value;};el.querySelector('.del').onclick=()=>{items.splice(items.indexOf(it),1);renderUps();};});}
const hasRef=items.some(i=>i.grp==='mat'&&i.role==='風格參考');$('refBox').hidden=!hasRef;if(!hasRef&&$('followRef').checked){$('followRef').checked=false;$('styleBox').hidden=false;}preview();}
const LIMIT={plan:[3,'平面圖最多 3 張'],A:[3,'格局 A 最多 3 張'],B:[3,'格局 B 最多 3 張'],cref:[6,'參考圖最多 6 張'],mat:[20,'圖片最多 20 張']};
const ROLE0={plan:'平面圖',mat:'牆面',A:'格局A',B:'格局B',cref:'人物參考'};
async function addFiles(files,grp){await loadOpts();for(const f of files){if(items.filter(i=>i.grp===grp).length>=LIMIT[grp][0]){$('out').className='out err';$('out').textContent=LIMIT[grp][1];break;}if(items.length>=20){$('out').className='out err';$('out').textContent='圖片最多 20 張';break;}
const big=grp==='plan'||grp==='A'||grp==='B';const it={id:++seq,grp,role:ROLE0[grp],note:'',state:'up',url:URL.createObjectURL(f)};items.push(it);renderUps();
(async()=>{try{const blob=await shrink(f,big?3000:2048);const r=await fetch('/api/uploads',{method:'POST',headers:{'content-type':blob.type||'image/jpeg'},body:blob});const d=await r.json().catch(()=>({error:'讀取失敗'}));if(!r.ok)throw new Error(d.error||'上傳失敗');it.key=d.key;it.state='ok';}catch(e){it.state='err';it.err=e.message;}renderUps();})();}}
[['planFile','plan'],['matFile','mat'],['layAFile','A'],['layBFile','B'],['cmpRefFile','cref']].forEach(([id,grp])=>$(id).addEventListener('change',e=>{addFiles([...e.target.files],grp);e.target.value='';}));
setType('影片');
$('send').addEventListener('click',async()=>{const out=$('out');const b={type,bgm:type!=='唱跳影片'?bgm:undefined};['series','title','topic','length','must','avoid','budget','deadline','vocal'].forEach(k=>{const el=$(k);if(!el.closest('[hidden]'))b[k]=el.value;});
if(GRP[type]){const mine=items.filter(i=>GRP[type].includes(i.grp));if(mine.some(i=>i.state==='up')){out.className='out err';out.textContent='⏳ 圖片還在上傳，請稍等';return;}if(mine.some(i=>i.state==='err')){out.className='out err';out.textContent='有圖片上傳失敗，請按 ✕ 刪掉再重傳';return;}
if(type==='平面圖變實景')Object.assign(b,sel,{style:$('style').value,followRef:$('followRef').checked,spaces:O?O.spaces.filter(s=>spaces.has(s)):[],assets:mine.map(i=>({key:i.key,role:i.role,note:i.note}))});
else{const lay=(g,n,a)=>({name:$(n).value,action:$(a).value,images:mine.filter(i=>i.grp===g).map(i=>i.key)});
Object.assign(b,{style:$('style').value,time:sel.time,kelvin:sel.kelvin,ratio:sel.ratio,transition:sel.transition,space:$('cmpSpace').value,people:$('people').value,ending:$('ending').value,
layouts:[lay('A','layAName','layAAct'),lay('B','layBName','layBAct')],refs:mine.filter(i=>i.grp==='cref').map(i=>({key:i.key,role:i.role,note:i.note}))});}}
$('send').disabled=true;out.className='out';out.textContent='送出中…';try{const d=await post('/api/requests',b);out.className='out ok';out.textContent='✅ 已送出';setTimeout(()=>location.hash='#/p/'+encodeURIComponent(d.id),800);}
catch(e){out.className='out err';out.textContent='❌ '+e.message;$('send').disabled=false;}});}

function route(){if(!$('err').hidden)return;endPick();const h=location.hash||'#/';const m=/^#\\/p\\/(.+)$/.exec(h);
if(m)project(decodeURIComponent(m[1]));else if(h==='#/new')newJob();else home();window.scrollTo(0,0);}
window.addEventListener('hashchange',route);route();
// 往下拉重新整理（手機 App 模式沒有瀏覽器的下拉更新，自己做）；填表單頁不啟用，避免打的字不見
(function(){const ind=document.createElement('div');ind.id='ptr';ind.textContent='⬇️ 往下拉更新';document.body.appendChild(ind);
let y0=null,dy=0,busy=false;const TH=70;
function show(d,t){ind.style.transform='translateY('+Math.min(d,TH+20)+'px)';ind.style.opacity=d>10?'1':'0';ind.textContent=t;}
window.addEventListener('touchstart',e=>{if(busy||window.scrollY>0||location.hash==='#/new'||e.touches.length!==1){y0=null;return;}y0=e.touches[0].clientY;dy=0;},{passive:true});
window.addEventListener('touchmove',e=>{if(y0===null)return;dy=e.touches[0].clientY-y0;if(dy<=0){show(0,'');return;}show(dy/2,dy/2>TH?'⟳ 放開更新':'⬇️ 往下拉更新');},{passive:true});
window.addEventListener('touchend',async()=>{if(y0===null)return;const go=dy/2>TH;y0=null;if(!go){show(0,'');return;}
busy=true;show(TH,'⟳ 更新中…');try{route();await new Promise(r=>setTimeout(r,600));}finally{busy=false;show(0,'');}});})();
}
</script></body></html>`;
