#!/usr/bin/env python3
"""從 emu_counter.log 推算每天洗車次數（洗車機「使用中」的次數）。

規則（2026-12-06 與實際交易 15 筆比對後校正）：
- 洗車機區域畫面變化 >= 0.15 視為使用中；中間只要有一輪變化 < 0.15（門打開換車）就算兩次
- 連續使用中不到 3 輪（約 1 分半）的不算（路過、短暫遮擋）
- 不到 3 分鐘、且 1.5 分鐘內又開始的，視為同一次（停機自助洗刷中途開門入內）

- 自動洗車方案約 3～5 分鐘，加上進出約 3～8 分鐘；9～20 分鐘的「長時間使用」可能是連洗 2 次、
  也可能是停機自助洗刷，畫面無法區分，所以另外列出，次數以「範圍」表示
- 超過 20 分鐘多半是洗完門一直關著被誤判（尚未拍門關著的空機照片），不列入

用法：python wash_stats.py [紀錄檔路徑] [天數，預設 8]
這是依畫面推算的估計值，實際交易數請以洗車機後台為準。
"""
import collections
import datetime as dt
import re
import sys

TH = 0.15
log_path = sys.argv[1] if len(sys.argv) > 1 else "emu_counter.log"
days_back = int(sys.argv[2]) if len(sys.argv) > 2 else 8

rows = collections.defaultdict(list)
for line in open(log_path, encoding="utf-8", errors="ignore"):
    m = re.match(r"(\S+) (\S+),\d+ INFO 等候.*?變化 \[([\d.]+)\]", line)
    if m:
        rows[m.group(1)].append((dt.datetime.strptime(m.group(1) + " " + m.group(2), "%Y-%m-%d %H:%M:%S"),
                                 float(m.group(3))))


def washes(rs):
    sess, cur = [], None
    for t, s in rs:
        if s >= TH:
            cur = [t, t, 1] if cur is None else [cur[0], t, cur[2] + 1]
        elif cur:
            sess.append(cur)
            cur = None
    if cur:
        sess.append(cur)
    merged = []
    for x in (x for x in sess if x[2] >= 3):
        if merged and (merged[-1][1] - merged[-1][0]).total_seconds() < 180 \
                and (x[0] - merged[-1][1]).total_seconds() <= 90:
            merged[-1][1] = x[1]
        else:
            merged.append(list(x))
    return merged


for day in sorted(rows)[-days_back:]:
    w_all = washes(rows[day])
    mins = lambda x: (x[1] - x[0]).total_seconds() / 60 + 0.5
    w = [x for x in w_all if mins(x) <= 20]
    long_ = [x for x in w if mins(x) >= 9]
    odd = [x for x in w_all if mins(x) > 20]
    cover = min(100, len(rows[day]) * 30 / 864)
    hours = collections.Counter(x[0].hour for x in w)
    busiest = max(hours, key=hours.get) if hours else None
    rng = f"{len(w)}～{len(w) + len(long_)}" if long_ else f"{len(w)}"
    print(f"{day}  洗車約 {rng:>5} 次  資料完整度 {cover:.0f}%"
          + (f"  長時間使用 {len(long_)} 次（{' '.join(x[0].strftime('%H:%M') for x in long_)}，可能洗 2 次或自助洗刷）" if long_ else "")
          + (f"  異常 {len(odd)} 段（門關著誤判）" if odd else "")
          + (f"  最忙 {busiest}:00（{hours[busiest]} 次）" if busiest is not None else ""))
