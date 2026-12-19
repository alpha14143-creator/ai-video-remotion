"""正式接線：交接流程的「App 事件來源」「App 回報」「經 n8n 送 FUN」三個正式版元件，加上 Dot 轉述同意。

只有 `交接流程.py --正式` 會載入這個檔（n8n 正式手動流程使用）。dry run 不會載入。

- App（studio.xmotofy.com）：借用 studio\\工具\\工作室App.py 的存取層（電腦上已登入的 wrangler），不改 Worker。
  * 「待送FUN」＝App 的「估價」事件，選項「同意送FUN／要修改」，訊息最後幾行寫交接專案、審核版本雜湊、鏡號。
    建立時就標成 handled=1：老闆按了也不會叫醒 Claude 總監，由 n8n 接手。
  * 同意有兩條路：老闆在 App 按（決定人是老闆登入 Email），或老闆跟 Dot 說、Dot 執行「轉述同意」
    （決定人記成「Dot轉述」，原話寫進備註）。兩種都在 App 看得到。
- 送 FUN：照腳本素材工作台的送件單格式寫 manifest（帶 approval_event），再用工作台的 video_bridge.notify()
  通知本機 n8n「腳本素材工作台｜確認後送出FUN」流程。通知用的憑證由那支程式自己讀，這裡不讀任何金鑰。
  送件單建好、通知前就先記下冪等鍵→送件單編號，通知逾時也能查回原任務，絕不重送。

用法（Dot 轉述同意）：
python -X utf8 正式接線.py 轉述同意 --根 C:\\xmoto-queue\\交接\\正式 --專案 <專案> --原話 "老闆說：同意送出"
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import time
import uuid
from argparse import Namespace
from pathlib import Path

這裡 = Path(__file__).resolve().parent
sys.path.insert(0, str(這裡))
import 審核包  # noqa: E402
import 送件閘門 as 閘  # noqa: E402

for _p in (這裡.parent, Path(r"C:\xmoto-queue\studio-repo\studio\工具")):
    if (_p / "工作室App.py").is_file():
        sys.path.insert(0, str(_p))
        break
import 工作室App as 工作室  # noqa: E402

工作台 = Path(os.environ.get("STUDIO_WORKBENCH", r"C:\Users\User\Desktop\自動化製作影片\工具\腳本素材工作台"))
工作台資料 = Path(os.environ.get("LOCALAPPDATA", str(Path.home()))) / "ScriptMaterialStudio"
送件根 = Path(os.environ.get("STUDIO_JOBS_ROOT", str(Path.home() / ".n8n-files" / "ScriptMaterialStudioJobs")))
標記 = "【待送FUN】"
選項 = ["同意送FUN", "要修改"]
確認標記 = "【分鏡確認】"
確認選項 = ["沒問題", "要修改"]
轉述人 = "Dot轉述"
進行中 = {"prepared", "validated", "uploading", "submission_started", "submitted", "generating", "downloading"}


def 現在() -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S")


def sha(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def 寫json(p: Path, d: dict):
    暫 = p.with_suffix(p.suffix + f".{os.getpid()}.tmp")
    暫.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    os.replace(暫, p)


# ───────────── App 事件來源（給送件閘門用） ─────────────
def 解析(message: str) -> dict:
    d = {}
    for 行 in (message or "").splitlines():
        m = re.match(r"^(交接專案|審核版本雜湊|鏡號清單|鏡號|任務)：(.+)$", 行.strip())
        if m:
            d[m.group(1)] = m.group(2).strip()
    return d


欄位 = "id,project_id,kind,message,decision,decision_note,decided_by,decided_at"


class App事件來源:
    """可信事件來源：直接讀 App 的 D1。訊息是 n8n 建的，老闆只能按選項；決定人必須是老闆登入帳號或「Dot轉述」。"""

    def __init__(self, b=None):
        self.b = b or 工作室.backend()

    def _轉(self, e: dict) -> dict:
        d = 解析(e.get("message"))
        誰 = e.get("decided_by") or ""
        合格 = "@" in 誰 or 誰 == 轉述人
        訊息 = e.get("message") or ""
        if e.get("kind") == "估價" and 訊息.startswith(標記):
            類型 = "待送FUN"
        elif e.get("kind") == "分鏡確認" and 訊息.startswith(確認標記):
            類型 = "分鏡確認"
        else:
            類型 = e.get("kind")
        return {"事件": str(e["id"]), "App專案": e.get("project_id"), "類型": 類型,
                "決定": e.get("decision") if 合格 else None, "決定人": 誰, "決定時間": e.get("decided_at"),
                "備註": e.get("decision_note") or "",
                "專案": d.get("交接專案"), "審核版本雜湊": d.get("審核版本雜湊"),
                "鏡號清單": [x for x in (d.get("鏡號清單") or "").split(",") if x],
                "鏡號": d.get("鏡號"), "任務": d.get("任務")}

    def get(self, 事件編號) -> dict | None:
        if not str(事件編號).isdigit():
            return None
        r = self.b.query(f"SELECT {欄位} FROM events WHERE id={int(事件編號)}")
        return self._轉(r[0]) if r else None

    def 找(self, 專案: str) -> list[dict]:
        if not re.fullmatch(r"[A-Za-z0-9_\-]+", 專案):
            return []
        r = self.b.query(f"SELECT {欄位} FROM events "
                         f"WHERE kind IN ({工作室.qa('估價')},{工作室.qa('分鏡確認')}) "
                         f"AND message LIKE '%' || {工作室.qa('交接專案：' + 專案)} || '%' ORDER BY id")
        return [x for x in (self._轉(e) for e in r) if x["專案"] == 專案]


# ───────────── App 回報 ─────────────
def _上傳(b, pid: str, 檔們: list[str], 前綴: str) -> list[str]:
    """跟 工作室App.upload 一樣，但檔名加上鏡號，同一秒傳好幾鏡也不會互相蓋掉。"""
    keys = []
    stamp = time.strftime("%Y%m%d%H%M%S")
    for i, f in enumerate(檔們, 1):
        ext = Path(f).suffix.lower()
        ct = {".mp4": "video/mp4", ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
              ".webp": "image/webp"}.get(ext)
        if not ct or not Path(f).is_file() or Path(f).stat().st_size > 工作室.MAX_FILE:
            continue
        key = f"projects/{pid}/{stamp}_{re.sub(r'[^A-Za-z0-9]', '', 前綴)}_{i:02d}{ext}"
        b.put(key, f, ct)
        keys.append(key)
    return keys


class App:
    def __init__(self, b=None):
        self.b = b or 工作室.backend()

    def _報(self, st: dict, 訊息: str, 階段: str, 類型="進度", 檔案=None, 狀態=None):
        工作室.cmd_report(self.b, Namespace(專案ID=st["App專案"], 部門="n8n", 訊息=訊息, 類型=類型, 階段=階段,
                                          檔案=檔案 or [], 選項=None, 花費=None, 狀態=狀態))

    def 準備審核(self, 庫, st: dict, 包: dict):
        if not st.get("App專案"):
            送件人 = (包.get("送件人") or "").strip().lower() or None
            r = 工作室.cmd_new(self.b, Namespace(系列=包.get("系列") or "小玥小則", 標題=f"{包.get('標題')}（Dot＋n8n）",
                                               需求=f"Dot 交接專案 {st['專案']}", 送件人=送件人))
            st["App專案"] = r["專案"]
            庫.寫(st)
        if st["階段"] == "不可送":
            if st.get("App已回報不可送") != st["審核版本雜湊"]:
                self._報(st, "審核包不可送，等 Dot 補件：" + "；".join(f"{a['鏡號']} {a['說明']}" for a in st["錯誤"])[:900],
                        "分鏡", 類型="問題", 狀態="等待中")
                st["App已回報不可送"] = st["審核版本雜湊"]
                庫.寫(st)
            return
        if st["階段"] != "待送FUN" or st.get("App待送FUN雜湊") == st["審核版本雜湊"]:
            return
        # 新版本：把舊版還沒決定的待送FUN 作廢，避免老闆按到舊版
        if st.get("App待送FUN事件"):
            工作室.cmd_void(self.b, Namespace(事件ID=[st["App待送FUN事件"]], 理由="交接資料改版，請看新的待送FUN"))
        要送 = st.get("要送鏡號") or [s["鏡號"] for s in 包["鏡頭"]]
        鏡們 = [s for s in 包["鏡頭"] if s["鏡號"] in 要送]
        沿用 = [s["鏡號"] for s in st["鏡頭"] if s["鏡號"] not in 要送]
        行 = [f"{標記}{包.get('標題')}｜{包['版本']}",
              f"片長 {包['片長秒數']:g} 秒｜比例 {包['比例']}｜這次送 {len(鏡們)} 鏡｜模型 {包['模型']}",
              f"費用：{st.get('費用說明') or 包['費用']['說明']}（匯率 {包['費用']['匯率']}，{包['費用']['匯率狀態']}）"]
        if 沿用:
            行.append("已確認、沿用不重送：" + "、".join(沿用))
        for s in 鏡們:
            提示 = 審核包.內文(Path(包["交接資料夾"]) / s["提示詞檔"])
            詞 = "；".join(f"{t['說話人']}：{t['內容']}" for t in s.get("台詞", [])) or "無台詞"
            行.append(f"{s['鏡號']}（{s['秒數']} 秒）：{提示[:300]}｜{詞}")
        提醒 = [a for a in 包["異常清單"] if a["結果"] != "擋"]
        if 提醒:
            行.append("提醒：" + "；".join(f"{a['鏡號']} {a['說明']}" for a in 提醒))
        行 += ["同意後 n8n 每鏡送一次、不自動重試；也可以直接跟 Dot 說「同意」。", "---",
               f"交接專案：{st['專案']}", f"審核版本雜湊：{st['審核版本雜湊']}",
               f"鏡號清單：{','.join(s['鏡號'] for s in 鏡們)}"]
        圖 = []
        for s in 鏡們:
            for x in s["圖片"][:1]:
                圖.append(str(Path(包["交接資料夾"]) / x["檔"]))
        media = 工作室.upload(self.b, st["App專案"], 圖)
        t = 工作室.now_iso()
        pid = st["App專案"]
        self.b.sql(
            "INSERT INTO events(project_id,at,actor,stage,kind,message,media_json,options_json,needs_decision,handled) VALUES("
            f"{工作室.q(pid)},{工作室.q(t)},'n8n',3,'估價',{工作室.q(chr(10).join(行))},"
            f"{工作室.q(json.dumps(media, ensure_ascii=False)) if media else 'NULL'},"
            f"{工作室.q(json.dumps(選項, ensure_ascii=False))},1,1);\n"
            f"UPDATE projects SET stage=3,status='等你決定',updated_at={工作室.q(t)} WHERE id={工作室.q(pid)};\n")
        r = self.b.query(f"SELECT max(id) AS id FROM events WHERE project_id={工作室.qa(pid)} AND kind={工作室.qa('估價')}")
        st["App待送FUN事件"], st["App待送FUN雜湊"] = str(r[0]["id"]), st["審核版本雜湊"]
        庫.寫(st)

    def 送分鏡確認(self, 庫, st: dict, s: dict, 包: dict) -> str:
        """某一鏡生成完：把影片、完整提示詞、用到的圖放到 App 給老闆確認（沒問題／要修改＋意見）。"""
        p = next(x for x in 包["鏡頭"] if x["鏡號"] == s["鏡號"])
        夾 = Path(包["交接資料夾"])
        提示 = 審核包.內文(夾 / p["提示詞檔"])
        詞 = "；".join(f"{t['說話人']}：{t['內容']}" for t in p.get("台詞", [])) or "無台詞"
        次 = s.get("修改次數", 0)
        行 = [f"{確認標記}{包.get('標題')}｜{s['鏡號']}（{p['秒數']} 秒）｜{包['版本']}" + (f"｜第 {次} 次修改後" if 次 else ""),
              "請看影片，對照下面的提示詞：沒問題按「沒問題」；要修改選「要修改」，在備註寫要改哪裡（可直接寫新提示詞）。",
              "全部分鏡都沒問題才會剪成片。也可以直接跟 Dot 說。"]
        if 次 and s.get("修改意見"):
            行.append(f"上次的修改意見：{s['修改意見']}")
        行 += ["", "【提示詞】", 提示, "",
               "【圖片】" + "、".join(f"{x['檔']}（{x['用途']}）" for x in p["圖片"]), f"【台詞】{詞}", "---",
               f"交接專案：{st['專案']}", f"審核版本雜湊：{st['審核版本雜湊']}", f"鏡號：{s['鏡號']}", f"任務：{s.get('任務')}"]
        media = _上傳(self.b, st["App專案"], [s["影片"]] + [str(夾 / x["檔"]) for x in p["圖片"]], s["鏡號"])
        t = 工作室.now_iso()
        pid = st["App專案"]
        self.b.sql(
            "INSERT INTO events(project_id,at,actor,stage,kind,message,media_json,options_json,needs_decision,handled) VALUES("
            f"{工作室.q(pid)},{工作室.q(t)},'n8n',3,'分鏡確認',{工作室.q(chr(10).join(行))},"
            f"{工作室.q(json.dumps(media, ensure_ascii=False)) if media else 'NULL'},"
            f"{工作室.q(json.dumps(確認選項, ensure_ascii=False))},1,1);\n"
            f"UPDATE projects SET stage=3,status='等你決定',updated_at={工作室.q(t)} WHERE id={工作室.q(pid)};\n")
        r = self.b.query(f"SELECT max(id) AS id FROM events WHERE project_id={工作室.qa(pid)} AND kind={工作室.qa('分鏡確認')}")
        return str(r[0]["id"])

    def 回報(self, 庫, st: dict, 舊階段):
        if not st.get("App專案") or st.get("階段") == 舊階段 or st.get("App已回報階段") == [st["階段"], st["審核版本雜湊"]]:
            return
        逐鏡 = "、".join(f"{s['鏡號']} {s['狀態']}" for s in st["鏡頭"])
        階 = st["階段"]
        if 階 == "生成中":
            self._報(st, f"已收到同意（事件 {st.get('同意事件')}），n8n 已送 FUN，每鏡一次：{逐鏡}", "美術")
        elif 階 == "需處理":
            self._報(st, "需要處理（不會自動重送）：" + st["下一步"][:900], "美術", 類型="問題", 狀態="等待中")
        elif 階 == "待確認分鏡":
            return  # 每鏡的「分鏡確認」事件本身就是通知
        elif 階 == "待修改":
            self._報(st, "分鏡要修改，等 Dot 改提示詞後再送「待送FUN」：" + st["下一步"][:900], "美術", 類型="問題", 狀態="等待中")
        elif 階 == "待剪輯":
            self._報(st, f"分鏡全部確認沒問題：{逐鏡}，接著剪輯", "剪輯")
        elif 階 == "成片完成":
            self._報(st, "成片完成（n8n 自動剪輯），請看影片。對外發布要另外同意。", "剪輯",
                    檔案=[st["成片路徑"]], 狀態="等待中")
        else:
            return
        st["App已回報階段"] = [階, st["審核版本雜湊"]]
        庫.寫(st)


def 轉述同意(根: Path, 專案: str, 原話: str, b=None) -> dict:
    """老闆在對話中跟 Dot 說同意 → Dot 執行這裡，把同意寫進 App 的「待送FUN」事件（App 上看得到是 Dot 轉述）。"""
    if not 原話.strip():
        raise SystemExit("要附上老闆的原話")
    b = b or 工作室.backend()
    st = json.loads((Path(根) / "狀態" / f"{專案}.json").read_text(encoding="utf-8"))
    eid = st.get("App待送FUN事件")
    if not eid or st.get("App待送FUN雜湊") != st.get("審核版本雜湊") or st.get("階段") != "待送FUN":
        raise SystemExit(f"{專案} 目前沒有可同意的待送FUN（階段：{st.get('階段')}）")
    e = App事件來源(b).get(eid)
    if not e or e["審核版本雜湊"] != st["審核版本雜湊"] or e["決定人"]:
        raise SystemExit("App 上的待送FUN 和目前版本不符，或已經決定過了")
    t = 工作室.now_iso()
    b.sql(f"UPDATE events SET decision={工作室.q(選項[0])},decision_note={工作室.q('老闆跟 Dot 說：' + 原話.strip()[:300])},"
          f"decided_by={工作室.q(轉述人)},decided_at={工作室.q(t)} WHERE id={int(eid)} AND decision IS NULL;\n"
          "INSERT INTO events(project_id,at,actor,stage,kind,message) VALUES("
          f"{工作室.q(st['App專案'])},{工作室.q(t)},{工作室.q('Dot（轉述老闆）')},3,'決定',"
          f"{工作室.q('估價：同意送FUN（老闆跟 Dot 說：' + 原話.strip()[:300] + '）')});\n"
          f"UPDATE projects SET status='進行中',updated_at={工作室.q(t)} WHERE id={工作室.q(st['App專案'])};\n")
    e = App事件來源(b).get(eid)
    if e["決定"] != 選項[0]:
        raise SystemExit("寫入同意失敗（可能已被別人決定）")
    return {"ok": True, "事件": eid, "決定": e["決定"], "決定人": e["決定人"]}


def 轉述確認(根: Path, 專案: str, 鏡號: str, 決定: str, 原話: str, b=None) -> dict:
    """老闆跟 Dot 說某一鏡沒問題／要修改 → Dot 執行這裡，寫進 App 的「分鏡確認」事件（記成 Dot 轉述）。
    要修改時，原話就是修改意見，會寫進學習紀錄。"""
    if 決定 not in 確認選項:
        raise SystemExit(f"決定要是：{'／'.join(確認選項)}")
    if not 原話.strip():
        raise SystemExit("要附上老闆的原話")
    b = b or 工作室.backend()
    st = json.loads((Path(根) / "狀態" / f"{專案}.json").read_text(encoding="utf-8"))
    s = next((x for x in st["鏡頭"] if x["鏡號"] == 鏡號), None)
    if not s or s["狀態"] != "待確認" or not str(s.get("確認事件") or "").isdigit():
        raise SystemExit(f"{專案} {鏡號} 目前沒有待確認的分鏡（狀態：{s and s['狀態']}）")
    eid = s["確認事件"]
    e = App事件來源(b).get(eid)
    if not e or e["類型"] != "分鏡確認" or e["鏡號"] != 鏡號 or e["任務"] != s.get("任務") or e["決定人"]:
        raise SystemExit("App 上的分鏡確認和目前這一鏡不符，或已經決定過了")
    t = 工作室.now_iso()
    話 = 原話.strip()[:500]
    b.sql(f"UPDATE events SET decision={工作室.q(決定)},decision_note={工作室.q(話)},"
          f"decided_by={工作室.q(轉述人)},decided_at={工作室.q(t)} WHERE id={int(eid)} AND decision IS NULL;\n"
          "INSERT INTO events(project_id,at,actor,stage,kind,message) VALUES("
          f"{工作室.q(st['App專案'])},{工作室.q(t)},{工作室.q('Dot（轉述老闆）')},3,'決定',"
          f"{工作室.q(f'分鏡確認 {鏡號}：{決定}（老闆跟 Dot 說：{話}）')});\n")
    e = App事件來源(b).get(eid)
    if e["決定"] != 決定:
        raise SystemExit("寫入失敗（可能已被別人決定）")
    return {"ok": True, "事件": eid, "鏡號": 鏡號, "決定": e["決定"], "決定人": e["決定人"]}


# ───────────── 經 n8n 送 FUN ─────────────
def _通知n8n(job_id: str):
    sys.path.insert(0, str(工作台))
    import video_bridge  # 工作台的程式自己讀 n8n 連線設定與憑證
    return video_bridge.notify(工作台資料, job_id)


class FUN服務:
    送件間隔 = 30  # 秒：同一次送件的多鏡之間錯開（俊錡 2026-12-18 同意）

    def __init__(self, 根: Path, 通知=None, 送件資料夾: Path | None = None):
        self.索引 = Path(根) / "正式送件索引"
        self.索引.mkdir(parents=True, exist_ok=True)
        self.送件根 = Path(送件資料夾 or 送件根)
        self.通知 = 通知 or _通知n8n

    @staticmethod
    def 鍵(專案: str, 雜湊: str, 鏡號: str) -> str:
        return hashlib.sha256(f"{專案}|{雜湊}|{鏡號}".encode()).hexdigest()[:24]

    def 送件(self, 包: dict, 鏡號: str, 事件=None) -> dict:
        if 事件 is None:
            raise ValueError("正式送件一定要帶同意事件")
        鍵 = self.鍵(包["專案"], 包["審核版本雜湊"], 鏡號)
        if (self.索引 / f"{鍵}.json").exists():
            raise ValueError("這一版這一鏡已經建過送件單，不重送")
        s = next(x for x in 包["鏡頭"] if x["鏡號"] == 鏡號)
        夾 = Path(包["交接資料夾"])
        job = uuid.uuid4().hex
        jd = self.送件根 / job
        (jd / "assets").mkdir(parents=True)
        素材 = [(x["檔"], "first_frame" if i == 0 else "reference_image", x["用途"], "圖片") for i, x in enumerate(s["圖片"])]
        素材 += [(x["檔"], "reference_audio", x["用途"], "聲音") for x in s["聲音"] if x.get("送生成", True)]
        staged = []
        for i, (rel, role, 用途, kind) in enumerate(素材):
            src = 夾 / rel
            d = sha(src)
            dst = jd / "assets" / f"{i:02d}_{d[:16]}{src.suffix.lower()}"
            shutil.copyfile(src, dst)
            if sha(dst) != d:
                raise ValueError("素材在複製途中變動，未送出")
            staged.append({"path": str(dst.resolve()), "sha256": d, "role": role, "label": 用途, "name": src.name,
                           "kind": kind, "source": "local", "key": f"studio/shared/{d}{src.suffix.lower()}"})
        m = {"schema": 1, "job_id": job, "project_id": hashlib.sha256(包["專案"].encode()).hexdigest()[:12],
             "segment_id": f"{包['專案']}_{鏡號}", "mode": "production", "approval_event": int(事件),
             "approval_source": "App 待送FUN", "handover_project": 包["專案"], "review_hash": 包["審核版本雜湊"],
             "handover_key": 鍵, "duration": int(s["秒數"]), "ratio": 包["比例"], "aspect_ratio": 包["比例"],
             "model": 包["模型"], "prompt": 審核包.內文(夾 / s["提示詞檔"]), "approved": True,
             "created_at": 現在(), "assets": staged}
        寫json(jd / "manifest.json", m)
        寫json(jd / "status.json", {"job_id": job, "status": "prepared", "mode": "production"})
        # 先記索引再通知：通知逾時也查得回這張送件單
        fd = os.open(self.索引 / f"{鍵}.json", os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump({"任務": job, "時間": 現在(), "事件": str(事件)}, f, ensure_ascii=False)
        try:
            self.通知(job)
        except Exception as ex:  # 不知道 n8n 收到沒有 → 送件不明，只查原送件單
            raise TimeoutError(f"通知 n8n 沒有回覆：{type(ex).__name__}") from None
        return {"任務": job}

    def 查原任務(self, 專案: str, 雜湊: str, 鏡號: str) -> str | None:
        p = self.索引 / f"{self.鍵(專案, 雜湊, 鏡號)}.json"
        return json.loads(p.read_text(encoding="utf-8"))["任務"] if p.is_file() else None

    def 查(self, 任務: str) -> dict:
        if not re.fullmatch(r"[a-f0-9]{32}", 任務 or ""):
            return {"狀態": "查無任務"}
        p = self.送件根 / 任務 / "status.json"
        if not p.is_file():
            return {"狀態": "查無任務"}
        s = json.loads(p.read_text(encoding="utf-8"))
        st = s.get("status")
        if st == "succeeded" and Path(s.get("video_path", "")).is_file():
            return {"狀態": "完成", "影片": s["video_path"]}
        if st in 進行中:
            if st == "prepared" and time.time() - p.stat().st_mtime > 600:
                return {"狀態": "失敗", "說明": "n8n 超過 10 分鐘沒有接手（prepared），請人工確認，勿重送"}
            return {"狀態": "生成中", "說明": st}
        if st == "download_failed":
            return {"狀態": "下載失敗", "說明": "影片已生成，下載中斷"}
        return {"狀態": "失敗", "說明": f"{st}：{s.get('message') or ''}"}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="正式接線（Dot 轉述老闆的決定）")
    ap.add_argument("動作", choices=["轉述同意", "轉述確認"])
    ap.add_argument("--根", required=True)
    ap.add_argument("--專案", required=True)
    ap.add_argument("--原話", required=True)
    ap.add_argument("--鏡號", help="轉述確認用")
    ap.add_argument("--決定", help="轉述確認用：沒問題／要修改")
    a = ap.parse_args()
    if a.動作 == "轉述同意":
        r = 轉述同意(Path(a.根), a.專案, a.原話)
    else:
        r = 轉述確認(Path(a.根), a.專案, a.鏡號 or "", a.決定 or "", a.原話)
    print(json.dumps(r, ensure_ascii=False))
