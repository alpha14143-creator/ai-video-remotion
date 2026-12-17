"""把 n8n_交接測試流程_DRYRUN.json 匯入本機 n8n，維持停用（2026-12-18 俊錡同意）。

- 先用 sqlite 備份 API 備份 n8n 資料庫（.n8n\\database_before_handover_dryrun_<時間>.sqlite）。
- 只執行 n8n CLI 的 import:workflow，不執行 publish／activate，流程保持 active=false。
- 匯入後用唯讀方式確認：流程停用、節點只有手動觸發／執行指令／判斷／不做事，其他流程的啟用狀態沒變。
不讀、不碰任何認證。
用法：python -X utf8 安裝n8n測試流程.py
"""
import json
import sqlite3
import subprocess
import sys
import time
import uuid
from pathlib import Path

這裡 = Path(__file__).resolve().parent
WF = "studioHandoverDryRunV1"
允許節點 = {"n8n-nodes-base.manualTrigger", "n8n-nodes-base.executeCommand", "n8n-nodes-base.if", "n8n-nodes-base.noOp"}
home = Path.home()
db = home / ".n8n" / "database.sqlite"


def 唯讀():
    return sqlite3.connect(db.as_uri() + "?mode=ro", uri=True)


c = 唯讀()
if c.execute("SELECT count(*) FROM workflow_entity WHERE id=?", (WF,)).fetchone()[0]:
    raise SystemExit("已經匯入過 " + WF + "，不重複匯入")
之前 = dict(c.execute("SELECT id, active FROM workflow_entity").fetchall())
c.close()

備份 = home / ".n8n" / f"database_before_handover_dryrun_{time.strftime('%Y%m%d_%H%M%S')}.sqlite"
src = 唯讀()
dst = sqlite3.connect(str(備份))
src.backup(dst)
dst.close(); src.close()

wf = json.loads((這裡 / "n8n_交接測試流程_DRYRUN.json").read_text(encoding="utf-8"))
assert wf["active"] is False and {n["type"] for n in wf["nodes"]} <= 允許節點
wf.update(id=WF, versionId=str(uuid.uuid4()), active=False)
暫 = 這裡 / "_匯入用.json"
暫.write_text(json.dumps(wf, ensure_ascii=False, indent=2), encoding="utf-8")
cli = home / "AppData" / "Roaming" / "npm" / "n8n.cmd"
r = subprocess.run(["cmd.exe", "/d", "/c", str(cli), "import:workflow", "--input=" + str(暫)],
                   capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=300)
暫.unlink(missing_ok=True)
if r.returncode:
    raise SystemExit("n8n CLI 匯入失敗：\n" + (r.stdout + r.stderr)[-800:])

c = 唯讀()
列 = c.execute("SELECT name, active, nodes FROM workflow_entity WHERE id=?", (WF,)).fetchone()
之後 = dict(c.execute("SELECT id, active FROM workflow_entity").fetchall())
c.close()
if not 列:
    raise SystemExit("匯入後在資料庫找不到 " + WF)
節點 = {n["type"] for n in json.loads(列[2])}
變動 = {k: (之前.get(k), v) for k, v in 之後.items() if k != WF and 之前.get(k) != v}
print(json.dumps({"匯入": True, "id": WF, "名稱": 列[0], "啟用": bool(列[1]), "節點種類": sorted(節點),
                  "只有允許的節點": 節點 <= 允許節點, "其他流程啟用狀態變動": 變動, "備份": str(備份)},
                 ensure_ascii=False, indent=2))
sys.exit(0 if (not 列[1] and 節點 <= 允許節點 and not 變動) else 1)
