"""總監用：把進度、估價、圖片影片寫進手機 App（studio.xmotofy.com），並讀取老闆的決定。

在老闆電腦上執行（剪輯區 venv 的 python 即可），透過已登入的 wrangler 存取 Cloudflare D1／R2：

  python 工作室App.py 待辦
      → 列出「老闆新交付的工作（待接單）」和「老闆按了但總監還沒處理的決定」（JSON）

  python 工作室App.py 接單 <專案ID> [--訊息 "總監已接單，交給企劃部"]
  python 工作室App.py 開專案 --系列 XMOTO --標題 "天冷也要洗車" [--需求 "..."]
  python 工作室App.py 回報 <專案ID> --部門 美術部 --階段 美術 --類型 進度 --訊息 "分鏡圖完成"
        [--檔案 a.png b.mp4] [--選項 同意 不同意] [--花費 "FUN 120 點"] [--狀態 完成]
      → 有 --選項 就會變成「等你決定」，App 會在 5 分鐘內寄 Email 給老闆
  python 工作室App.py 已處理 <事件ID> [<事件ID> ...]
      → 總監照老闆的決定做完後標記，下次「待辦」就不會再列出
  python 工作室App.py 作廢 <事件ID> [...] [--理由 "內容有誤，已重送更正版"]
      → 撤回還沒被老闆決定的「等你決定」（例如內容寫錯），App 會顯示已作廢
  python 工作室App.py 專案 <專案ID>
      → 查看專案與最近的紀錄
  python 工作室App.py 下載素材 <專案ID> --到 <專案資料夾>\00_老闆素材
      → 把老闆在 App 上傳的平面圖、材質圖下載到電腦，並寫一份「素材清單.md」（用途、註明）

注意：訊息裡不要放金鑰、密碼。檔案會上傳到 R2，老闆在 App 裡看得到。
測試用：設環境變數 STUDIO_APP_TEST=<資料夾>，改用本機 SQLite 與資料夾，不連 Cloudflare。
"""
from __future__ import annotations

import argparse
import json
import mimetypes
import os
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
from datetime import datetime, timezone

APP_DIR = r"C:\xmoto-queue\studio-repo\studio\app"  # 有 wrangler.toml 的資料夾
DB_NAME = "xmoto-studio"
BUCKET = "xmoto-studio-media"
STAGES = ["需求", "企劃", "分鏡", "美術", "配音", "剪輯", "品管", "驗收", "完成"]
SERIES = {"小玥小則": "xyxz", "XMOTO": "xmoto", "日常所": "nan"}
KINDS = ["進度", "估價", "問題", "驗收", "決定", "需求"]
STATUSES = ["待接單", "進行中", "等總監處理", "等待中", "等你決定", "暫停", "完成", "取消"]
MAX_FILE = 95 * 1024 * 1024  # wrangler r2 object put 單檔上限約 100MB


def now_iso() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def q(v) -> str:
    """SQL 字串常值（單引號加倍）；None → NULL。"""
    if v is None:
        return "NULL"
    if isinstance(v, (int, float)):
        return str(int(v))
    return "'" + str(v).replace("\x00", "").replace("'", "''") + "'"


def qa(v: str) -> str:
    """查詢用（走命令列參數）：非英文字改成 SQLite char(...)，避免 Windows 命令列中文編碼問題。"""
    v = str(v)
    if v.isascii():
        return q(v)
    return "char(" + ",".join(str(ord(c)) for c in v) + ")"


# ---------- 存取層：正式用 wrangler，測試用本機 SQLite ----------
class Wrangler:
    def _run(self, args: list[str]) -> subprocess.CompletedProcess:
        return subprocess.run(["cmd", "/c", "npx.cmd", "wrangler", *args], cwd=APP_DIR,
                              capture_output=True, text=True, encoding="utf-8", errors="replace")

    def sql(self, statements: str) -> list[dict]:
        with tempfile.NamedTemporaryFile("w", suffix=".sql", delete=False, encoding="utf-8") as f:
            f.write(statements)
            path = f.name
        try:
            r = self._run(["d1", "execute", DB_NAME, "--remote", "--file", path, "--json", "-y"])
        finally:
            os.unlink(path)
        if r.returncode != 0:
            raise SystemExit(f"資料庫指令失敗：\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
        out = r.stdout
        data = json.loads(out[out.find("["):])
        rows: list[dict] = []
        for block in data:
            rows.extend(block.get("results") or [])
        return rows

    def query(self, sql: str) -> list[dict]:
        # --file 模式只回傳統計，查詢改用 --command（內容是 ASCII 為主的 SELECT）
        r = self._run(["d1", "execute", DB_NAME, "--remote", "--command", sql, "--json"])
        if r.returncode != 0:
            raise SystemExit(f"資料庫查詢失敗：\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
        data = json.loads(r.stdout[r.stdout.find("["):])
        return data[0].get("results") or []

    def put(self, key: str, src: str, content_type: str) -> None:
        # 路徑可能含中文：先複製到純英文暫存路徑再上傳
        tmp = os.path.join(tempfile.gettempdir(), "studio_upload_" + secrets.token_hex(4) + os.path.splitext(src)[1])
        shutil.copyfile(src, tmp)
        try:
            r = self._run(["r2", "object", "put", f"{BUCKET}/{key}", "--file", tmp, "--content-type", content_type, "--remote"])
        finally:
            os.unlink(tmp)
        if r.returncode != 0:
            raise SystemExit(f"上傳失敗（{os.path.basename(src)}）：\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")


    def get(self, key: str, dst: str) -> None:
        tmp = os.path.join(tempfile.gettempdir(), "studio_get_" + secrets.token_hex(4) + os.path.splitext(key)[1])
        r = self._run(["r2", "object", "get", f"{BUCKET}/{key}", "--file", tmp, "--remote"])
        if r.returncode != 0 or not os.path.isfile(tmp):
            raise SystemExit(f"下載失敗（{key}）：\n{r.stdout[-1500:]}\n{r.stderr[-1500:]}")
        shutil.move(tmp, dst)


class Local:
    def __init__(self, folder: str):
        self.folder = folder
        os.makedirs(os.path.join(folder, "media"), exist_ok=True)
        self.db = sqlite3.connect(os.path.join(folder, "app.db"))
        self.db.row_factory = sqlite3.Row
        schema = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "app", "schema.sql")
        self.db.executescript(open(schema, encoding="utf-8").read())

    def sql(self, statements: str) -> list[dict]:
        self.db.executescript(statements)
        self.db.commit()
        return []

    def query(self, sql: str) -> list[dict]:
        return [dict(r) for r in self.db.execute(sql).fetchall()]

    def put(self, key: str, src: str, content_type: str) -> None:
        dst = os.path.join(self.folder, "media", key.replace("/", "__"))
        shutil.copyfile(src, dst)

    def get(self, key: str, dst: str) -> None:
        shutil.copyfile(os.path.join(self.folder, "media", key.replace("/", "__")), dst)


def backend():
    test = os.environ.get("STUDIO_APP_TEST")
    return Local(test) if test else Wrangler()


# ---------- 指令 ----------
def get_project(b, pid: str) -> dict:
    rows = b.query(f"SELECT * FROM projects WHERE id={qa(pid)}")
    if not rows:
        raise SystemExit(f"找不到專案：{pid}")
    return rows[0]


def stage_index(name: str | None) -> int | None:
    if name is None:
        return None
    if name.isdigit() and 0 <= int(name) < len(STAGES):
        return int(name)
    if name in STAGES:
        return STAGES.index(name)
    raise SystemExit(f"階段要是：{'、'.join(STAGES)}")


def upload(b, pid: str, files: list[str]) -> list[str]:
    keys = []
    stamp = datetime.now().strftime("%Y%m%d%H%M%S")
    for i, f in enumerate(files, 1):
        if not os.path.isfile(f):
            raise SystemExit(f"找不到檔案：{f}")
        if os.path.getsize(f) > MAX_FILE:
            raise SystemExit(f"檔案太大（超過 95MB），請先壓縮：{f}")
        ext = os.path.splitext(f)[1].lower()
        if ext not in (".jpg", ".jpeg", ".png", ".webp", ".gif", ".mp4", ".mov", ".webm", ".mp3", ".wav", ".m4a"):
            raise SystemExit(f"App 只能顯示圖片、影片、聲音：{f}")
        ct = mimetypes.guess_type("x" + ext)[0] or "application/octet-stream"
        if ext == ".mov":
            ct = "video/quicktime"
        key = f"projects/{pid}/{stamp}_{i:02d}{ext}"  # 純英文數字，避免中文路徑問題
        b.put(key, f, ct)
        keys.append(key)
    return keys


def cmd_report(b, a) -> dict:
    p = get_project(b, a.專案ID)
    if p.get("status") == "已刪除":
        raise SystemExit("老闆已把這個專案移到回收桶，不能再回報。這次沒有送出，請停止這個專案的工作。")
    if a.類型 not in KINDS:
        raise SystemExit(f"類型要是：{'、'.join(KINDS)}")
    st = stage_index(a.階段)
    stage = p["stage"] if st is None else st
    if a.類型 == "驗收" and not any(str(f).lower().endswith((".mp4", ".mov", ".webm")) for f in (a.檔案 or [])):
        raise SystemExit("驗收一定要附成品影片（--檔案 成品.mp4 …），老闆才能在 App 看片確認。這次沒有送出。")
    media = upload(b, p["id"], a.檔案 or [])
    opts = a.選項 or []
    need = 1 if opts else 0
    status = a.狀態 or ("等你決定" if need else ("完成" if stage == 8 else "進行中"))
    if p.get("status") == "完成" and not need and status in ("等待中", "進行中"):
        status, stage = "完成", 8  # 老闆已驗收通過，結案後的回報不要把狀態改回等待中
    if p.get("status") == "暫停" and not a.狀態:
        if need:
            raise SystemExit("老闆已停止這個專案，不能送新的決定。等老闆在 App 按「繼續」再送。")
        status = "暫停"  # 停止後才回來的進度只留紀錄，不把專案改回進行中
    if status not in STATUSES:
        raise SystemExit(f"狀態要是：{'、'.join(STATUSES)}")
    t = now_iso()
    sets = [f"stage={stage}", f"status={q(status)}", f"updated_at={q(t)}"]
    if a.花費:
        sets.append(f"credits={q(a.花費)}")
    b.sql(
        "INSERT INTO events(project_id,at,actor,stage,kind,message,media_json,options_json,needs_decision) VALUES("
        f"{q(p['id'])},{q(t)},{q(a.部門)},{stage},{q(a.類型)},{q(a.訊息)},"
        f"{q(json.dumps(media, ensure_ascii=False)) if media else 'NULL'},"
        f"{q(json.dumps(opts, ensure_ascii=False)) if opts else 'NULL'},{need});\n"
        f"UPDATE projects SET {','.join(sets)} WHERE id={q(p['id'])};\n"
    )
    return {"ok": True, "專案": p["id"], "階段": STAGES[stage], "狀態": status, "上傳": media,
            "提醒": "已設為等你決定，App 會在 5 分鐘內寄 Email 給老闆" if need else ""}


def cmd_pending(b, a) -> dict:
    new = b.query(f"SELECT id,series,title,request_json,created_by,created_at FROM projects WHERE status={qa('待接單')} ORDER BY created_at")
    for r in new:
        try:
            r["request"] = json.loads(r.pop("request_json") or "{}")
        except ValueError:
            r["request"] = {}
    decided = b.query(
        "SELECT e.id AS event_id,e.project_id,p.title,e.kind,e.message,e.decision,e.decision_note,e.decided_by,e.decided_at "
        "FROM events e JOIN projects p ON p.id=e.project_id "
        "WHERE e.needs_decision=1 AND e.decision IS NOT NULL AND e.handled=0 ORDER BY e.id"
    )
    waiting = b.query(
        "SELECT e.id AS event_id,e.project_id,p.title,e.kind,e.at FROM events e JOIN projects p ON p.id=e.project_id "
        "WHERE e.needs_decision=1 AND e.decision IS NULL ORDER BY e.id"
    )
    return {"新交付的工作": new, "老闆已決定_待處理": decided, "還在等老闆決定": waiting,
            "摘要": f"新工作 {len(new)} 件、待處理決定 {len(decided)} 件、等老闆 {len(waiting)} 件"}


def cmd_accept(b, a) -> dict:
    p = get_project(b, a.專案ID)
    if p["status"] != "待接單":
        raise SystemExit(f"這個專案不是「待接單」（目前：{p['status']}）")
    t = now_iso()
    b.sql(
        "INSERT INTO events(project_id,at,actor,stage,kind,message) VALUES("
        f"{q(p['id'])},{q(t)},'總監',1,'進度',{q(a.訊息)});\n"
        f"UPDATE projects SET status='進行中',stage=1,updated_at={q(t)} WHERE id={q(p['id'])};\n"
    )
    return {"ok": True, "專案": p["id"], "狀態": "進行中", "階段": "企劃"}


def cmd_new(b, a) -> dict:
    if a.系列 not in SERIES:
        raise SystemExit(f"系列要是：{'、'.join(SERIES)}")
    title = a.標題.strip()[:60]
    if not title:
        raise SystemExit("標題不能空白")
    pid = f"{datetime.now().strftime('%Y%m%d')}-{SERIES[a.系列]}-{secrets.token_hex(3)}"
    t = now_iso()
    req = {"series": a.系列, "title": title, "topic": a.需求 or ""}
    b.sql(
        "INSERT INTO projects(id,series,title,stage,status,request_json,created_by,created_at,updated_at) VALUES("
        f"{q(pid)},{q(a.系列)},{q(title)},1,'進行中',{q(json.dumps(req, ensure_ascii=False))},{q((a.送件人 or '總監').strip().lower())},{q(t)},{q(t)});\n"
        "INSERT INTO events(project_id,at,actor,stage,kind,message) VALUES("
        f"{q(pid)},{q(t)},'總監',0,'需求',{q('總監開立新專案：' + title)});\n"
    )
    return {"ok": True, "專案": pid}


def cmd_handled(b, a) -> dict:
    ids = [int(x) for x in a.事件ID]
    idl = ','.join(map(str, ids))
    # 總監接手老闆的決定 → 專案從「等總監處理」變成「進行中」（真的有人在做）
    b.sql(f"UPDATE events SET handled=1 WHERE id IN ({idl}) AND decision IS NOT NULL;\n"
          f"UPDATE projects SET status='進行中',updated_at={q(now_iso())} WHERE status IN ('等總監處理','等待中') "
          f"AND id IN (SELECT project_id FROM events WHERE id IN ({idl}));\n")
    return {"ok": True, "已處理": ids}


def cmd_void(b, a) -> dict:
    ids = [int(x) for x in a.事件ID]
    t = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    b.sql(f"UPDATE events SET decision={q('已作廢')},decision_note={q(a.理由 or '總監撤回')},decided_by={q('總監')},decided_at={q(t)},handled=1 "
          f"WHERE id IN ({','.join(map(str, ids))}) AND decision IS NULL;\n")
    return {"ok": True, "已作廢": ids}


def cmd_show(b, a) -> dict:
    p = get_project(b, a.專案ID)
    ev = b.query(f"SELECT id,at,actor,kind,message,decision,decision_note,handled FROM events WHERE project_id={qa(p['id'])} ORDER BY id DESC LIMIT 20")
    p["階段名稱"] = STAGES[p["stage"]]
    return {"專案": p, "最近紀錄": ev}


def cmd_fetch_assets(b, a) -> dict:
    """平面圖變實景、格局對比：把老闆上傳的圖下載到專案資料夾，檔名用「序號_用途_註明」方便各部門辨認。"""
    p = get_project(b, a.專案ID)
    try:
        req = json.loads(p.get("request_json") or "{}")
    except ValueError:
        req = {}
    assets = req.get("assets") or []
    if not assets:
        raise SystemExit("這個專案沒有老闆上傳的素材")
    os.makedirs(a.到, exist_ok=True)
    bad = '\\/:*?"<>|'
    rows, files = [], []
    for i, it in enumerate(assets, 1):
        key = it["key"]
        if not key.startswith("uploads/") or ".." in key:
            raise SystemExit(f"素材路徑不正確：{key}")
        note = "".join("_" if c in bad else c for c in (it.get("note") or ""))[:30].strip()
        name = f"{i:02d}_{it['role']}" + (f"_{note}" if note else "") + os.path.splitext(key)[1]
        dst = os.path.join(a.到, name)
        b.get(key, dst)
        files.append(dst)
        rows.append(f"| {i:02d} | {it['role']} | {it.get('note') or ''} | {name} |")
    grade = req.get("grade") or {}
    gname = {"warmth": "色溫（冷−／暖＋）", "brightness": "亮度", "saturation": "飽和度", "contrast": "對比"}
    md = "\n".join([
        f"# 老闆素材清單：{p['title']}", "",
        f"專案：{p['id']}　系列：{p['series']}　類型：{req.get('type', '')}", "",
        "| # | 用途 | 註明 | 檔名 |", "|---|---|---|---|", *rows, "",
        "## 老闆選的設定", "",
        *([
            f"- 空間：{req.get('space', '')}",
            f"- 人物設定：{req.get('people', '')}",
            *[f"- 格局 {l.get('label')}{('｜' + l['name']) if l.get('name') else ''}：人物動作：{l.get('action', '')}" for l in req["layouts"]],
            f"- A、B 中間的轉場：{req.get('transition', '')}　片尾提問：{req.get('ending', '')}",
        ] if req.get("layouts") else [
            f"- 要拍的空間（依序）：{'、'.join(req.get('spaces') or [])}",
            f"- 運鏡：{req.get('camera', '')}　開場：{req.get('opening', '')}",
        ]),
        f"- 風格：{req.get('style', '')}　時段：{req.get('time', '')}　室內燈光色溫：{req.get('kelvin', '')}　比例：{req.get('ratio', '')}",
        *(["- 細節調整（-5～+5，0 是不調）：" + "、".join(f"{gname[k]} {grade.get(k, 0):+d}" for k in gname)] if grade else []),
        f"- 背景音樂：{req.get('bgm', '')}　長度：{req.get('length', '')}",
        f"- 補充說明：{req.get('topic', '')}",
        f"- 一定要有：{req.get('must', '')}　不要出現：{req.get('avoid', '')}", "",
    ])
    with open(os.path.join(a.到, "素材清單.md"), "w", encoding="utf-8") as f:
        f.write(md)
    return {"ok": True, "下載": len(files), "資料夾": a.到, "清單": os.path.join(a.到, "素材清單.md")}


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="總監用：寫入／讀取手機 App")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("待辦")
    s = sub.add_parser("接單"); s.add_argument("專案ID"); s.add_argument("--訊息", default="總監已接單，交給企劃部開始企劃")
    s = sub.add_parser("開專案"); s.add_argument("--系列", required=True); s.add_argument("--標題", required=True); s.add_argument("--需求"); s.add_argument("--送件人", help="老闆的登入 Email：通知信只寄給他")
    s = sub.add_parser("回報")
    s.add_argument("專案ID"); s.add_argument("--部門", required=True); s.add_argument("--訊息", required=True)
    s.add_argument("--類型", default="進度"); s.add_argument("--階段"); s.add_argument("--檔案", nargs="*")
    s.add_argument("--選項", nargs="*"); s.add_argument("--花費"); s.add_argument("--狀態")
    s = sub.add_parser("已處理"); s.add_argument("事件ID", nargs="+")
    s = sub.add_parser("作廢"); s.add_argument("事件ID", nargs="+"); s.add_argument("--理由")
    s = sub.add_parser("專案"); s.add_argument("專案ID")
    s = sub.add_parser("下載素材"); s.add_argument("專案ID"); s.add_argument("--到", required=True)
    a = ap.parse_args()
    b = backend()
    fn = {"待辦": cmd_pending, "接單": cmd_accept, "開專案": cmd_new, "回報": cmd_report, "已處理": cmd_handled, "作廢": cmd_void, "專案": cmd_show, "下載素材": cmd_fetch_assets}[a.cmd]
    print(json.dumps(fn(b, a), ensure_ascii=False, indent=1))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
