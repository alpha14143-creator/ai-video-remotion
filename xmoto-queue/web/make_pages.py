"""產生 about.html（關於我們）和 guide.html（洗車教學文章）。
改內容就改這個檔，再執行：python web/make_pages.py"""
import json
from pathlib import Path
here = Path(__file__).resolve().parent
MAP = "https://maps.app.goo.gl/Ca9HYDL9frR83vJr5"
LINE = "https://lin.ee/APSNC55"
FB = "https://www.facebook.com/profile.php?id=61579044714066"
IG = "https://www.instagram.com/xmoto77/"
TH = "https://www.threads.com/@xmoto77"
STORE = {"@id": "https://xmotofy.com/#store"}
UPDATED = "2026-12-21"

CSS = """
:root{--bg:#15191b;--panel:#1d2326;--panel2:#111517;--line:#2c3438;--ink:#e8eeea;--mute:#93a69d;--green:#175e4c;--amber:#f2c230;--mono:ui-monospace,"SF Mono",Menlo,Consolas,"Roboto Mono",monospace}
*{box-sizing:border-box}
body{margin:0;color:var(--ink);font-family:system-ui,-apple-system,"Noto Sans TC","PingFang TC","Microsoft JhengHei",sans-serif;line-height:1.8;
  background:linear-gradient(#ffffff07 1px,transparent 1px) 0 0/28px 28px,linear-gradient(90deg,#ffffff07 1px,transparent 1px) 0 0/28px 28px,var(--bg);border-left:6px solid var(--green)}
body::after{content:"";display:block;height:22px;background:repeating-linear-gradient(-45deg,var(--amber) 0 18px,var(--bg) 18px 36px)}
.wrap{width:min(100% - 36px,760px);margin:0 auto;padding:22px 0 40px}
nav.top{display:flex;gap:16px;flex-wrap:wrap;font-size:15px;margin-bottom:18px}
nav.top a{color:var(--amber);text-decoration:none}
h1{font-size:26px;line-height:1.4;margin:0 0 6px}
.meta{color:var(--mute);font-size:14px;margin:0 0 18px}
section{background:var(--panel);border:1px solid var(--line);border-radius:14px;padding:20px 24px;margin:0 0 14px}
h2{color:var(--amber);font-size:18px;margin:0 0 8px}
p{margin:0 0 10px}
.tldr{background:#2a2410;border-color:#5a4a14}
.tldr h2{color:var(--amber)}
ul,ol{margin:4px 0 6px;padding-left:1.4em}
li::marker{color:var(--amber);font-family:var(--mono)}
table{width:100%;border-collapse:collapse;font-size:15px}
th,td{border-bottom:1px dashed var(--line);padding:9px 6px;text-align:left;vertical-align:top}
th{color:var(--mute);font-weight:600}
td.p{font-family:var(--mono);font-weight:700;white-space:nowrap}
a{color:var(--amber)}
.btn{display:inline-block;margin:6px 10px 0 0;padding:10px 16px;border-radius:10px;background:var(--amber);color:#15191b;font-weight:700;text-decoration:none}
.btn.line{background:#06c755;color:#fff}
figure{margin:12px 0 4px}
figure img{width:100%;height:auto;display:block;border-radius:10px;border:1px solid var(--line)}
figcaption{color:var(--mute);font-size:14px;margin-top:6px}
.gallery{display:grid;grid-template-columns:repeat(auto-fit,minmax(200px,1fr));gap:12px}
.gallery figure{margin:0}
.related a{display:block;margin:4px 0}
.sitefoot{text-align:center;color:var(--mute);font-size:14px;margin-top:22px}
.sitefoot p{margin:0}
@media(max-width:600px){body{border-left-width:4px}section{padding:18px}h1{font-size:23px}}
"""

def page(name, title, desc, ld, body, image="https://xmotofy.com/og-image.jpg"):
    crumb = {"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
        {"@type": "ListItem", "position": 1, "name": "Xmoto 豐原-中正店", "item": "https://xmotofy.com/"},
        {"@type": "ListItem", "position": 2, "name": title.split("｜")[0], "item": f"https://xmotofy.com/{name}"}]}
    html = f"""<!doctype html>
<html lang="zh-Hant">
<head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="theme-color" content="#15191b">
<title>{title}</title>
<meta name="description" content="{desc}">
<link rel="canonical" href="https://xmotofy.com/{name}">
<meta property="og:type" content="article"><meta property="og:site_name" content="Xmoto 豐原-中正店">
<meta property="og:title" content="{title}"><meta property="og:description" content="{desc}">
<meta property="og:url" content="https://xmotofy.com/{name}"><meta property="og:image" content="{image}">
<meta property="og:locale" content="zh_TW">
<link rel="icon" type="image/png" sizes="32x32" href="favicon-32.png"><link rel="apple-touch-icon" href="apple-touch-icon.png">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=1)}
</script>
<script type="application/ld+json">
{json.dumps(crumb, ensure_ascii=False)}
</script>
<style>{CSS}</style></head>
<body><div class="wrap">
<nav class="top" aria-label="網站導覽"><a href="./">← 洗車機即時狀態</a><a href="guide.html">洗車教學</a><a href="wash-frequency.html">多久洗一次</a><a href="after-rain.html">雨後洗車</a><a href="about.html">關於我們</a></nav>
{body}
<footer class="sitefoot"><p>本網站由 <a href="about.html">Xmoto 豐原-中正店</a> 店長維護・更新於 {UPDATED}</p>
<p>臺中市豐原區中正路 524 之 1 號・<a href="tel:+886980181151">0980-181-151</a>・<a href="privacy.html">隱私權說明</a></p></footer>
</div></body></html>
"""
    (here / name).write_text(html, encoding="utf-8")

IMG = "https://xmotofy.com/img/"
def fig(f, alt, cap, w, h, lazy=True):
    return (f'<figure><img src="img/{f}" alt="{alt}" width="{w}" height="{h}"' + (' loading="lazy"' if lazy else '') +
            f' decoding="async"><figcaption>{cap}</figcaption></figure>')

author = {"@type": "Person", "name": "店長", "jobTitle": "店長", "worksFor": STORE}

# ---------- 關於我們 ----------
page("about.html", "關於我們｜Xmoto 豐原-中正店（XMOTO 全自動洗機車）",
     "XMOTO 豐原中正店 2025 年 7 月 29 日開幕，是 24 小時無人機車全自動洗車。認識我們的店、服務、營業資訊與聯絡方式。",
     {"@context": "https://schema.org", "@type": "AboutPage", "@id": "https://xmotofy.com/about.html#page",
      "url": "https://xmotofy.com/about.html", "name": "關於我們｜Xmoto 豐原-中正店", "inLanguage": "zh-Hant-TW",
      "dateModified": UPDATED, "about": STORE, "mainEntity": STORE,
      "primaryImageOfPage": IMG + "store-front.jpg", "image": [IMG + "store-front.jpg", IMG + "store-inside.jpg", IMG + "wash-machine.jpg"]},
     f"""<h1>關於我們</h1>
<p class="meta">Xmoto 豐原-中正店（Google 地圖名稱：XMOTO 全自動洗機車 (豐原中正店)）・更新於 {UPDATED}</p>
<section class="tldr"><h2>重點摘要</h2>
<ul>
<li>2025 年 7 月 29 日開幕，位於臺中市豐原區中正路 524 之 1 號</li>
<li>24 小時無人自助，機車全自動洗車，最低 50 元</li>
<li>Google 評論 4.6 顆星</li>
<li>網站即時顯示洗車機使用狀況與等待台數，出發前先看一眼</li>
</ul></section>
<section><h2>店內實景</h2>
<div class="gallery">
{fig("store-front.jpg", "XMOTO 豐原中正店店面外觀，招牌寫著 AI 全自動洗機車設備", "店面就在中正路上，看到 XMOTO 招牌直接騎進來", 750, 1000, lazy=False)}
{fig("store-inside.jpg", "XMOTO 豐原中正店店內，地上黃色標線引導機車騎到洗車機前", "店內順著黃線騎到底就是洗車機", 1000, 750)}
{fig("wash-machine.jpg", "XMOTO 全自動洗機車設備與左側的付款機", "洗車機和付款機（左邊白色那台）", 750, 1000)}
</div></section>
<section><h2>店長的話</h2>
<p>這間店是在 2025 年 7 月 29 日開的。老實說，當初開店的想法很單純，就是想多一份收入。</p>
<p>開了之後才發現，很多騎士其實很需要一個隨時能去、不用等人、不用自己拿水管的地方洗車。所以我們把店顧好：機器保持乾淨好用、有問題 24 小時都找得到人，也做了這個網站，讓你出門前就知道現在要不要排隊。</p>
<p>— 店長</p></section>
<section><h2>我們提供什麼</h2>
<ul>
<li>XMOTO 機車全自動洗車：噴水、泡沫、高壓風刀吹乾，全程不用自己動手</li>
<li>停機自助洗刷：機器停下來後可以自己刷細節</li>
<li>XMOTO 水蠟美容、暖風槍</li>
<li>洗車機即時狀態網頁：<a href="./">xmotofy.com</a></li>
</ul></section>
<section><h2>營業資訊</h2>
<table>
<tr><th>地址</th><td><a href="{MAP}" target="_blank" rel="noopener">臺中市豐原區中正路 524 之 1 號</a></td></tr>
<tr><th>營業時間</th><td>24 小時，全年無休（暖風槍 08:00～22:00）</td></tr>
<tr><th>價格</th><td>50～150 元（<a href="guide.html#plans">看方案比較</a>）</td></tr>
<tr><th>付款</th><td>現金、LINE Pay（暖風槍限硬幣）</td></tr>
<tr><th>開幕</th><td>2025 年 7 月 29 日</td></tr>
</table></section>
<section><h2>聯絡我們</h2>
<p>機器有問題或需要協助，24 小時都可以聯絡。</p>
<a class="btn line" href="{LINE}" target="_blank" rel="noopener">加入 LINE 客服</a><a class="btn" href="tel:+886980181151">0980-181-151</a>
<p style="margin-top:12px">追蹤我們：<a href="{FB}" target="_blank" rel="noopener">Facebook</a>　<a href="{IG}" target="_blank" rel="noopener">Instagram</a>　<a href="{TH}" target="_blank" rel="noopener">Threads</a></p>
<p style="margin-top:12px">覺得好用嗎？歡迎到 <a href="{MAP}" target="_blank" rel="noopener">Google 地圖</a> 留下評論。</p></section>
""", image=IMG + "store-front.jpg")

# ---------- 洗車教學文章 ----------
plans = [("簡單洗", "柔水噴霧＋高壓風刀", "50 元", "只想沖掉灰塵、趕時間"),
         ("極致洗（全程自動）", "強力水刀＋去污泡沫＋高壓風刀", "100 元", "一般髒污、想全自動洗乾淨"),
         ("停機自助洗刷", "雙重水刀＋強力去污＋入內洗刷＋高壓風刀", "100 元", "想自己刷輪框、腳踏板等細節"),
         ("XMOTO 水蠟美容", "強力水刀＋強效去污＋XMOTO 水蠟＋高壓風刀", "150 元", "想要亮面、多一層保護")]
rows = "\n".join(f'<tr><td>{n}</td><td>{d}</td><td class="p">{p}</td><td>{w}</td></tr>' for n, d, p, w in plans)
steps = ["機車停放進洗車艙", "拿出重要物品（車廂盡量淨空，有些車輛車廂會稍微進水）", "確認安全須知",
         "選擇是否出示會員", "選擇洗車方案", "選擇付款方式（現金或 LINE Pay）", "開始洗車，藍燈熄滅才是洗車完畢"]
page("guide.html", "第一次用機車自動洗車就上手：方案比較、7 個步驟與注意事項｜Xmoto 豐原-中正店",
     "XMOTO 豐原中正店機車自動洗車教學：4 種方案價格比較（50～150 元）、7 個洗車步驟、重機能不能洗、車廂會不會進水等注意事項。",
     {"@context": "https://schema.org", "@type": "Article", "@id": "https://xmotofy.com/guide.html#article",
      "headline": "第一次用機車自動洗車就上手：方案比較、7 個步驟與注意事項", "inLanguage": "zh-Hant-TW",
      "url": "https://xmotofy.com/guide.html", "image": [IMG + "wash-bay.jpg", IMG + "pay-kiosk.jpg"],
      "datePublished": UPDATED, "dateModified": UPDATED, "author": author, "publisher": STORE, "about": STORE},
     f"""<article>
<h1>第一次用機車自動洗車就上手：方案比較、7 個步驟與注意事項</h1>
<p class="meta">作者：Xmoto 豐原-中正店 店長・發布於 {UPDATED}</p>
<section class="tldr"><h2>重點摘要</h2>
<ul>
<li>XMOTO 豐原中正店 24 小時營業，4 種方案 50～150 元，可付現金或 LINE Pay</li>
<li>全自動方案每台約 3～5 分鐘，<strong>藍燈熄滅才是洗完</strong></li>
<li>洗車前先清空車廂，洗車時不要打開擋門</li>
<li>出門前到 <a href="./">xmotofy.com</a> 看洗車機有沒有人在用</li>
</ul></section>
<section id="plans"><h2>4 種方案怎麼選</h2>
<table>
<tr><th>方案</th><th>內容</th><th>價格</th><th>適合</th></tr>
{rows}
</table>
<p style="margin-top:10px">另有暖風槍 10 元／120 秒（限投硬幣，08:00～22:00）。</p></section>
<section><h2>洗車 7 個步驟</h2>
<ol>{"".join(f"<li>{x}</li>" for x in steps)}</ol>
<div class="gallery">
{fig("wash-bay.jpg", "XMOTO 洗車艙內部，左側貼有 7 步驟清洗流程", "洗車艙內部，左邊貼著 7 步驟清洗流程", 750, 1000)}
{fig("pay-kiosk.jpg", "XMOTO 付款機，可選繁體中文或英文，支援現金與 LINE Pay", "付款機：先選語言，再選方案和付款方式", 750, 1000)}
</div></section>
<section><h2>注意事項</h2>
<ul>
<li>啟動機器前，所有人員務必離開洗車艙；洗車過程中請勿進入或停留</li>
<li>洗車時請勿打開擋門；選停機自助洗刷的，等機器停機並提示後再進入刷洗</li>
<li>部分車種車廂可能稍微進水，重要物品先拿出來</li>
<li>重機也可以洗，只要洗車艙門能正常關上；到店前可先參考車身總長約 230 公分以內</li>
<li>洗車艙與周邊地面濕滑，請小心慢行</li>
</ul></section>
<section><h2>還有問題？</h2>
<p>看首頁的<a href="./#faq">常見問題</a>，或 24 小時聯絡我們：</p>
<a class="btn line" href="{LINE}" target="_blank" rel="noopener">LINE 客服</a><a class="btn" href="tel:+886980181151">0980-181-151</a><a class="btn" href="{MAP}" target="_blank" rel="noopener">Google 地圖導航</a></section>
</article>
""")

# ---------- 問答文章 ----------
def qa_article(name, title, desc, h1, tldr, body, faqs, image):
    ld = {"@context": "https://schema.org", "@graph": [
        {"@type": "Article", "@id": f"https://xmotofy.com/{name}#article", "headline": h1, "inLanguage": "zh-Hant-TW",
         "url": f"https://xmotofy.com/{name}", "image": IMG + image, "datePublished": UPDATED, "dateModified": UPDATED,
         "author": author, "publisher": STORE, "about": STORE},
        {"@type": "FAQPage", "@id": f"https://xmotofy.com/{name}#faq", "mainEntity": [
            {"@type": "Question", "name": q, "acceptedAnswer": {"@type": "Answer", "text": a}} for q, a in faqs]}]}
    faq_html = "".join(f"<h3>{q}</h3><p>{a}</p>" for q, a in faqs)
    others = [("guide.html", "第一次用機車自動洗車就上手：方案比較與 7 個步驟"),
              ("wash-frequency.html", "機車多久洗一次？依騎車習慣看洗車頻率"),
              ("after-rain.html", "下雨後機車要不要洗？什麼時候洗最划算")]
    rel = "".join(f'<a href="{u}">{t} →</a>' for u, t in others if u != name)
    page(name, title, desc, ld, f"""<article>
<h1>{h1}</h1>
<p class="meta">作者：Xmoto 豐原-中正店 店長・發布於 {UPDATED}</p>
<section class="tldr"><h2>重點摘要</h2><ul>{"".join(f"<li>{x}</li>" for x in tldr)}</ul></section>
{body}
<section><h2>常見問題</h2>{faq_html}</section>
<section><h2>來洗車前</h2>
<p>XMOTO 豐原中正店 24 小時營業，地址臺中市豐原區中正路 524 之 1 號。出門前先到 <a href="./">xmotofy.com</a> 看洗車機有沒有人在用，就不用白跑。</p>
<a class="btn" href="{MAP}" target="_blank" rel="noopener">Google 地圖導航</a><a class="btn line" href="{LINE}" target="_blank" rel="noopener">LINE 客服</a></section>
<section class="related"><h2>延伸閱讀</h2>{rel}</section>
</article>
""", image=IMG + image)

qa_article("wash-frequency.html",
    "機車多久洗一次？依騎車習慣看洗車頻率｜Xmoto 豐原-中正店",
    "機車多久洗一次比較好？每天通勤、常遇到下雨、很少騎的人各有不同建議，還有該選哪種洗車方案。",
    "機車多久洗一次？依騎車習慣看洗車頻率",
    ["每天通勤大約 1～2 週洗一次；常遇雨或騎泥土路，髒了就洗",
     "平常維持用 50 元簡單洗，比較髒再用 100 元以上的方案"],
    f"""<section><h2>依騎車習慣的建議</h2>
<table>
<tr><th>騎車習慣</th><th>建議頻率</th></tr>
<tr><td>每天市區通勤</td><td>大約 1～2 週一次</td></tr>
<tr><td>常騎雨天、工地或泥土路</td><td>髒了就洗，雨後找時間洗一次</td></tr>
<tr><td>假日才騎、停在室內</td><td>大約一個月一次</td></tr>
</table>
<p style="margin-top:10px">最準的方法還是看車：摸起來粗粗的、輪框和腳踏板卡了一層泥沙，就該洗了。拖太久，泥沙卡進縫隙會越來越難清。</p></section>
<section><h2>該選哪種方案</h2>
<ul>
<li><strong>簡單洗 50 元</strong>：常洗、只沾了灰塵</li>
<li><strong>極致洗 100 元</strong>：一陣子沒洗，用泡沫去污</li>
<li><strong>停機自助洗刷 100 元</strong>：輪框、腳踏板想自己再刷</li>
<li><strong>XMOTO 水蠟美容 150 元</strong>：想讓車身亮一點</li>
</ul>
<p>各方案內容看<a href="guide.html#plans">方案比較表</a>。</p>
{fig("wash-machine.jpg", "XMOTO 全自動洗機車設備", "XMOTO 豐原中正店的洗車機", 750, 1000)}</section>
""",
    [("鳥屎、樹液沾到機車要馬上洗嗎？", "建議盡快清掉。放久了比較難清乾淨，也可能在烤漆上留下痕跡。"),
     ("常常洗機車會傷車嗎？", "正常的洗車頻率不用擔心，重點是洗完要把水吹乾；XMOTO 每個方案最後都有高壓風刀吹乾。")],
    "wash-machine.jpg")

qa_article("after-rain.html",
    "下雨後機車要不要洗？什麼時候洗最划算｜Xmoto 豐原-中正店",
    "下雨後機車要不要洗？雨水和路面泥水會留下泥沙和水痕，教你雨後先洗哪裡、雨季連續下雨怎麼辦。",
    "下雨後機車要不要洗？什麼時候洗最划算",
    ["要洗，但等雨停再洗比較划算",
     "輪框、腳踏板、車底最髒，先注意這幾個地方"],
    f"""<section><h2>為什麼雨後要洗</h2>
<p>雨水會帶著空氣裡的灰塵落下來，騎車時路面的泥水也會一直噴到車上，所以一乾就看到水痕和泥沙。泥沙卡在縫隙裡，下次擦車反而容易刮到車殼。</p></section>
<section><h2>先注意這幾個地方</h2>
<ul>
<li><strong>輪框和車底</strong>：泥水噴最多</li>
<li><strong>腳踏板</strong>：鞋子帶上來的泥沙</li>
<li><strong>車殼縫隙</strong>：泥沙最容易卡住</li>
</ul>
<p>想自己刷這些細節，可以選「停機自助洗刷」，機器停下來後再進去刷。</p></section>
<section><h2>雨季連續下雨怎麼辦</h2>
<p>先用 <strong>50 元簡單洗</strong>把泥沙沖掉，天氣好了再完整洗一次。洗完上一層 <strong>XMOTO 水蠟</strong>，下次淋到雨時水比較容易滑落。</p>
{fig("store-inside.jpg", "XMOTO 豐原中正店店內", "店內有屋頂，下雨天也可以騎進來", 1000, 750)}</section>
""",
    [("還在下雨，可以去洗車嗎？", "可以，店內有屋頂、24 小時營業。不過洗完騎出去馬上又會髒，等雨停再洗比較划算。"),
     ("淋雨後車廂進水怎麼辦？", "先把車廂裡的東西拿出來，打開車廂讓它通風晾乾。")],
    "store-inside.jpg")

# ---------- 隱私權說明 ----------
page("privacy.html", "隱私權說明｜Xmoto 豐原-中正店",
     "Xmoto 豐原-中正店網站與門市的隱私權說明：網站不使用追蹤 Cookie、不公開監視器影像，只顯示洗車機使用狀態。",
     {"@context": "https://schema.org", "@type": "WebPage", "@id": "https://xmotofy.com/privacy.html#page",
      "url": "https://xmotofy.com/privacy.html", "name": "隱私權說明｜Xmoto 豐原-中正店", "inLanguage": "zh-Hant-TW",
      "dateModified": UPDATED, "publisher": STORE},
     f"""<h1>隱私權說明</h1>
<p class="meta">Xmoto 豐原-中正店・更新於 {UPDATED}</p>
<section><h2>網站會收集什麼</h2>
<ul>
<li>網站不需要登入，也不會請你填寫任何個人資料</li>
<li>我們使用 Cloudflare Web Analytics 統計瀏覽次數，這個服務不使用 Cookie，也不會辨識個人身分</li>
</ul></section>
<section><h2>洗車機狀態怎麼來的</h2>
<p>店內設有監視器，用於門市安全，以及判斷洗車機是否使用中、現場有幾台在等。網站上只顯示「使用中／空閒」和等待台數，<strong>不會公開任何監視器影像</strong>。</p></section>
<section><h2>聯絡我們時</h2>
<p>你透過 LINE 或電話聯絡我們時提供的資訊，只用來處理你的問題，不會提供給其他人。</p></section>
<section><h2>有問題？</h2>
<p>對隱私有任何疑問，歡迎聯絡店長：</p>
<a class="btn line" href="{LINE}" target="_blank" rel="noopener">LINE 客服</a><a class="btn" href="tel:+886980181151">0980-181-151</a></section>
""")

print("about.html, guide.html, wash-frequency.html, after-rain.html updated")
