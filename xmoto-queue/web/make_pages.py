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
UPDATED = "2026-12-20"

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
@media(max-width:600px){body{border-left-width:4px}section{padding:18px}h1{font-size:23px}}
"""

def page(name, title, desc, ld, body):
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
<meta property="og:url" content="https://xmotofy.com/{name}"><meta property="og:image" content="https://xmotofy.com/og-image.jpg">
<meta property="og:locale" content="zh_TW">
<link rel="icon" type="image/png" sizes="32x32" href="favicon-32.png"><link rel="apple-touch-icon" href="apple-touch-icon.png">
<script type="application/ld+json">
{json.dumps(ld, ensure_ascii=False, indent=1)}
</script>
<style>{CSS}</style></head>
<body><div class="wrap">
<nav class="top" aria-label="網站導覽"><a href="./">← 洗車機即時狀態</a><a href="guide.html">洗車教學</a><a href="about.html">關於我們</a></nav>
{body}
</div></body></html>
"""
    (here / name).write_text(html, encoding="utf-8")

author = {"@type": "Person", "name": "店長", "jobTitle": "店長", "worksFor": STORE}

# ---------- 關於我們 ----------
page("about.html", "關於我們｜Xmoto 豐原-中正店（XMOTO 全自動洗機車）",
     "XMOTO 豐原中正店 2025 年 7 月 29 日開幕，是 24 小時無人機車全自動洗車。認識我們的店、服務、營業資訊與聯絡方式。",
     {"@context": "https://schema.org", "@type": "AboutPage", "@id": "https://xmotofy.com/about.html#page",
      "url": "https://xmotofy.com/about.html", "name": "關於我們｜Xmoto 豐原-中正店", "inLanguage": "zh-Hant-TW",
      "dateModified": UPDATED, "about": STORE, "mainEntity": STORE},
     f"""<h1>關於我們</h1>
<p class="meta">Xmoto 豐原-中正店（Google 地圖名稱：XMOTO 全自動洗機車 (豐原中正店)）・更新於 {UPDATED}</p>
<section class="tldr"><h2>重點摘要</h2>
<ul>
<li>2025 年 7 月 29 日開幕，位於臺中市豐原區中正路 524 之 1 號</li>
<li>24 小時無人自助，機車全自動洗車，最低 50 元</li>
<li>Google 評論 4.6 顆星</li>
<li>網站即時顯示洗車機使用狀況與等待台數，出發前先看一眼</li>
</ul></section>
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
""")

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
      "url": "https://xmotofy.com/guide.html", "image": "https://xmotofy.com/og-image.jpg",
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
<ol>{"".join(f"<li>{x}</li>" for x in steps)}</ol></section>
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
print("about.html, guide.html updated")
