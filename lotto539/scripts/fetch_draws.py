#!/usr/bin/env python3
"""從樂透雲（lotto-8.com）抓今彩539歷史開獎號碼，存成 data/draws.json。
用法：python3 fetch_draws.py          只補最新幾頁（日常更新）
      python3 fetch_draws.py --all    全部重抓
"""
import json, re, sys, time, urllib.request, pathlib

OUT = pathlib.Path(__file__).resolve().parent.parent / "data" / "draws.json"
URL = "https://www.lotto-8.com/listlto539.asp?indexpage={}&orderby=new"
PAT = re.compile(r'(\d{4}/\d{2}/\d{2})[^0-9]{0,20}((?:\d{2}[ ,，]+){4}\d{2})')

def fetch(n):
    for i in range(5):
        try:
            req = urllib.request.Request(URL.format(n), headers={"User-Agent": "Mozilla/5.0"})
            return urllib.request.urlopen(req, timeout=30).read().decode("utf-8", "ignore")
        except Exception as e:
            print(f"第 {n} 頁失敗（{e}），{3*(i+1)} 秒後重試", flush=True)
            time.sleep(3 * (i + 1))
    return None

def page(n):
    h = fetch(n)
    if h is None:
        return {}, n + 1  # 跳過這頁，之後再補
    t = re.sub(r"<[^>]+>", " ", h).replace("&nbsp;", " ")
    t = re.sub(r"\s+", " ", t)
    res = {}
    for d, nums in PAT.findall(t):
        ns = sorted(int(x) for x in re.findall(r"\d{2}", nums))
        if len(set(ns)) == 5 and all(1 <= x <= 39 for x in ns):
            res[d.replace("/", "-")] = ns
    last = max((int(x) for x in re.findall(r"indexpage=(\d+)", h)), default=n)
    return res, last

def main():
    full = "--all" in sys.argv
    old = {}
    if OUT.exists() and not full:
        old = {d["date"]: d["n"] for d in json.loads(OUT.read_text())["draws"]}
    draws = dict(old)
    n, last = 1, 1
    while True:
        got, last = page(n)
        new = [d for d in got if d not in draws]
        draws.update(got)
        print(f"第 {n}/{last} 頁：{len(got)} 期，新增 {len(new)}", flush=True)
        if n >= last and got or (not full and old and not new):
            break
        n += 1
        time.sleep(0.6)
    rows = [{"date": d, "n": draws[d]} for d in sorted(draws)]
    OUT.write_text(json.dumps({"source": "lotto-8.com", "updated": time.strftime("%Y-%m-%d"),
                               "draws": rows}, ensure_ascii=False, separators=(",", ":")))
    print(f"共 {len(rows)} 期，{rows[0]['date']} ～ {rows[-1]['date']}")

if __name__ == "__main__":
    main()
