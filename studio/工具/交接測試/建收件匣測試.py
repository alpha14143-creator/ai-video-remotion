"""建第二輪 dry run 的收件匣：一案正常（3 鏡 24 秒，v2 送件清單）、一案缺第 2 鏡首幀。
會清空 <根> 底下的 收件匣、狀態、帳本、模擬服務、假事件.json（只清這個 dry run 資料夾）。
Dot 自己的案子可以直接放進 <根>\\收件匣\\<資料夾>\\（第一版、第二版送件清單都收）。

用法：python -X utf8 建收件匣測試.py <dryrun2 資料夾> [--逾時鏡 S02] [--遺失鏡 S03]
"""
import argparse
import json
import shutil
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_交接流程 import 建v2案  # noqa: E402

ap = argparse.ArgumentParser()
ap.add_argument("根")
ap.add_argument("--逾時鏡", default="")
ap.add_argument("--遺失鏡", default="")
a = ap.parse_args()
根 = Path(a.根)
if 根.name != "dryrun2":
    sys.exit("為了安全，只清名稱是 dryrun2 的資料夾")
for 子 in ("收件匣", "狀態", "帳本", "模擬服務"):
    shutil.rmtree(根 / 子, ignore_errors=True)
(根 / "假事件.json").unlink(missing_ok=True)
建v2案(根 / "收件匣" / "等雨的紙船", 專案="dryrun2-paperboat")
建v2案(根 / "收件匣" / "等雨的紙船_缺首幀", 專案="dryrun2-missing", 缺首幀鏡="S02")
(根 / "模擬服務").mkdir(parents=True)
(根 / "模擬服務" / "設定.json").write_text(json.dumps({
    "完成前查詢次數": 1, "逾時鏡": [x for x in a.逾時鏡.split(",") if x],
    "遺失鏡": [x for x in a.遺失鏡.split(",") if x]}, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"收件匣": [p.name for p in (根 / "收件匣").iterdir()]}, ensure_ascii=False))
