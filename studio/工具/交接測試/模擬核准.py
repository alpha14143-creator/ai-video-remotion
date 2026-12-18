"""模擬俊錡在 App 按決定（只寫 dry run 的 假事件.json，不碰正式 App）。

n8n 測試流程裡沒有這一步：核准一定是流程外的人（測試時由 Dot 或 Claude 手動執行）。
- 待送FUN：事件內容取自狀態檔的「審核版本雜湊」和這次要送的鏡號，等於老闆同意的是那一版審核包。
- 分鏡確認：某一鏡生成完、老闆看過影片和提示詞後的決定（沒問題／要修改＋意見）。

用法：
python -X utf8 模擬核准.py --根 <dryrun 資料夾> --專案 <專案> [--決定 同意送FUN|要修改] [--鏡號 S01,S02]
python -X utf8 模擬核准.py --根 <dryrun 資料夾> --專案 <專案> --類型 分鏡確認 --鏡號 S01 --決定 沒問題|要修改 [--意見 "..."]
"""
import argparse
import json
import sys
from pathlib import Path

ap = argparse.ArgumentParser()
ap.add_argument("--根", required=True)
ap.add_argument("--專案", required=True)
ap.add_argument("--類型", default="待送FUN", choices=["待送FUN", "分鏡確認"])
ap.add_argument("--決定")
ap.add_argument("--鏡號", help="待送FUN：只同意部分鏡號（逗號分隔），不填就是這次要送的全部；分鏡確認：必填一個鏡號")
ap.add_argument("--意見", default="", help="分鏡確認選「要修改」時寫要改哪裡")
a = ap.parse_args()

根 = Path(a.根)
st_檔 = 根 / "狀態" / f"{a.專案}.json"
if not st_檔.is_file():
    sys.exit(f"找不到 {a.專案} 的狀態檔，請先跑組包")
st = json.loads(st_檔.read_text(encoding="utf-8"))
事件檔 = 根 / "假事件.json"
事件 = json.loads(事件檔.read_text(encoding="utf-8")) if 事件檔.is_file() else {}
編號 = f"SIM-{len(事件) + 1:03d}"
if a.類型 == "待送FUN":
    if st.get("階段") == "不可送":
        sys.exit(f"{a.專案} 目前不可送，不能核准")
    要送 = st.get("要送鏡號") or [s["鏡號"] for s in st["鏡頭"]]
    事件[編號] = {"類型": "待送FUN", "決定": a.決定 or "同意送FUN", "專案": a.專案, "審核版本雜湊": st["審核版本雜湊"],
                 "鏡號清單": a.鏡號.split(",") if a.鏡號 else 要送, "來源": "模擬核准（dry run）"}
else:
    鏡 = next((s for s in st["鏡頭"] if s["鏡號"] == a.鏡號), None)
    if not 鏡 or 鏡["狀態"] != "待確認":
        sys.exit(f"{a.鏡號} 目前不是待確認（{鏡 and 鏡['狀態']}）")
    if a.決定 not in ("沒問題", "要修改"):
        sys.exit("分鏡確認的決定要是「沒問題」或「要修改」")
    事件[編號] = {"類型": "分鏡確認", "決定": a.決定, "備註": a.意見, "專案": a.專案, "鏡號": a.鏡號,
                 "任務": 鏡.get("任務"), "決定人": "模擬老闆", "來源": "模擬核准（dry run）"}
事件檔.write_text(json.dumps(事件, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"事件": 編號, **事件[編號]}, ensure_ascii=False))
