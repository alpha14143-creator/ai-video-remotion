"""在指定資料夾建一份 dry run 用的假交接資料（3 鏡）＋假同意事件，給 n8n 測試流程或手動測試用。

用法：python -X utf8 建假資料.py <dryrun 資料夾>
會建立 <資料夾>\交接\（送件清單、企劃、分鏡、提示詞、假圖、假聲音）和 <資料夾>\假事件.json；帳本會清空。
"""
import json
import shutil
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 審核包  # noqa: E402
from test_交接測試 import 建交接資料夾  # noqa: E402

根 = Path(sys.argv[1])
for 子 in ("交接", "帳本"):
    shutil.rmtree(根 / 子, ignore_errors=True)
夾 = 建交接資料夾(根 / "交接")
包 = 審核包.build(夾, 寫檔=False)
(根 / "假事件.json").write_text(json.dumps({
    "E1": {"類型": "待送FUN", "決定": "同意送FUN", "專案": 包["專案"], "審核版本雜湊": 包["審核版本雜湊"],
           "鏡號清單": [s["鏡號"] for s in 包["鏡頭"]], "來源": "假事件（dry run）"}}, ensure_ascii=False, indent=2), encoding="utf-8")
print(json.dumps({"交接資料夾": str(夾), "審核版本雜湊": 包["審核版本雜湊"], "狀態": 包["狀態"]}, ensure_ascii=False))
