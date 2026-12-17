"""模擬俊錡在 App 按「同意送FUN」（只寫 dry run 的 假事件.json，不碰正式 App）。

n8n 測試流程裡沒有這一步：核准一定是流程外的人（測試時由 Dot 或 Claude 手動執行）。
事件內容取自狀態檔的「審核版本雜湊」和鏡號，等於老闆同意的是那一版審核包。

用法：python -X utf8 模擬核准.py --根 <dryrun 資料夾> --專案 <專案> [--決定 同意送FUN|要修改] [--鏡號 S01,S02]
"""
import argparse
import json
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--根", required=True)
ap.add_argument("--專案", required=True)
ap.add_argument("--決定", default="同意送FUN")
ap.add_argument("--鏡號", help="只同意部分鏡號（逗號分隔）；不填就是全部")
a = ap.parse_args()

根 = Path(a.根)
st_檔 = 根 / "狀態" / f"{a.專案}.json"
if not st_檔.is_file():
    sys.exit(f"找不到 {a.專案} 的狀態檔，請先跑組包")
st = json.loads(st_檔.read_text(encoding="utf-8"))
if st.get("階段") == "不可送":
    sys.exit(f"{a.專案} 目前不可送，不能核准")
事件檔 = 根 / "假事件.json"
事件 = json.loads(事件檔.read_text(encoding="utf-8")) if 事件檔.is_file() else {}
編號 = f"SIM-{len(事件) + 1:03d}"
事件[編號] = {"類型": "待送FUN", "決定": a.決定, "專案": a.專案, "審核版本雜湊": st["審核版本雜湊"],
             "鏡號清單": a.鏡號.split(",") if a.鏡號 else [s["鏡號"] for s in st["鏡頭"]],
             "來源": "模擬核准（dry run）"}
事件檔.write_text(json.dumps(事件, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"事件": 編號, **事件[編號]}, ensure_ascii=False))
