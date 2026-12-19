"""正式接線的測試：App 用工作室App.py 的本機測試模式（STUDIO_APP_TEST），n8n 用假的通知函式模擬，不花錢、不連網。

執行：python -X utf8 test_正式接線.py -v
"""
from __future__ import annotations

import json
import os
import re
import shutil
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path

這裡 = Path(__file__).resolve().parent
sys.path.insert(0, str(這裡))
import 交接流程 as 流  # noqa: E402
import 正式接線 as 正  # noqa: E402
from test_交接流程 import 建v2案, 改版  # noqa: E402


class 假n8n:
    """模擬 studioVideoV1：收到通知就把 status 改成 submitted；完成() 時放一支假影片。"""

    def __init__(self, 送件根: Path, 逾時=False):
        self.根, self.逾時, self.收到 = 送件根, 逾時, []

    def __call__(self, job: str):
        self.收到.append(job)
        p = self.根 / job / "status.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d["status"] = "submitted"
        p.write_text(json.dumps(d), encoding="utf-8")
        if self.逾時:
            raise OSError("n8n 沒回覆")
        return {"ok": True}

    def 完成(self):
        for job in self.收到:
            v = self.根 / job / "video.mp4"
            m = json.loads((self.根 / job / "manifest.json").read_text(encoding="utf-8"))
            流.做假影片(v, m["duration"], m["segment_id"])
            (self.根 / job / "status.json").write_text(json.dumps({"status": "succeeded", "video_path": str(v)}), encoding="utf-8")


class 基礎(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="正式接線_"))
        os.environ["STUDIO_APP_TEST"] = str(self.tmp / "app")
        self.根 = self.tmp / "正式"
        self.送件根 = self.tmp / "jobs"
        self.案 = 建v2案(self.根 / "收件匣" / "公園揮手", 專案="live-test-001")
        p = self.案 / "送件清單.json"
        d = json.loads(p.read_text(encoding="utf-8"))
        d.update(標題="公園揮手測試", 送件人="boss@example.com", 比例="16:9")
        p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        self.n8n = 假n8n(self.送件根)
        self.服務 = 正.FUN服務(self.根, 通知=self.n8n, 送件資料夾=self.送件根)
        self.服務.送件間隔 = 0  # 測試不等

    def tearDown(self):
        os.environ.pop("STUDIO_APP_TEST", None)
        shutil.rmtree(self.tmp, ignore_errors=True)

    def db(self):
        return sqlite3.connect(self.tmp / "app" / "app.db")

    def 狀態(self):
        return json.loads((self.根 / "狀態" / "live-test-001.json").read_text(encoding="utf-8"))

    def 跑(self, 步=("組包", "送件", "查任務", "確認", "剪輯")):
        app, 來源 = 正.App(), 正.App事件來源()
        for s in 步:
            {"組包": lambda: 流.組包(self.根, None, app), "送件": lambda: 流.送件(self.根, self.服務, 來源, app),
             "查任務": lambda: 流.查任務(self.根, self.服務, app), "確認": lambda: 流.確認(self.根, 來源, app),
             "剪輯": lambda: 流.剪輯(self.根, app)}[s]()

    def 老闆確認(self, 鏡號, 決定="沒問題", 意見=None, 誰="boss@example.com"):
        eid = next(x for x in self.狀態()["鏡頭"] if x["鏡號"] == 鏡號)["確認事件"]
        with self.db() as c:
            c.execute("UPDATE events SET decision=?,decision_note=?,decided_by=?,decided_at='2026-12-18T00:00:00Z' "
                      "WHERE id=? AND decision IS NULL", (決定, 意見, 誰, int(eid)))
        return eid

    def 全部確認(self):
        for x in self.狀態()["鏡頭"]:
            if x["狀態"] == "待確認":
                self.老闆確認(x["鏡號"])

    def 老闆在App按(self, 決定="同意送FUN", 誰="boss@example.com"):
        eid = self.狀態()["App待送FUN事件"]
        with self.db() as c:  # 和 Worker 的 /api/events/<id>/decision 一樣的寫法
            c.execute("UPDATE events SET decision=?,decided_by=?,decided_at='2026-12-18T00:00:00Z' WHERE id=? AND decision IS NULL",
                      (決定, 誰, int(eid)))
            c.execute("UPDATE projects SET status='等總監處理' WHERE id=?", (self.狀態()["App專案"],))
        return eid

    def manifests(self):
        return [json.loads(p.read_text(encoding="utf-8")) for p in self.送件根.glob("*/manifest.json")]


class A_App審核點(基礎):
    def test_建專案與待送FUN_不叫醒總監(self):
        self.跑(("組包",))
        st = self.狀態()
        with self.db() as c:
            p = c.execute("SELECT status,created_by,series FROM projects WHERE id=?", (st["App專案"],)).fetchone()
            e = c.execute("SELECT kind,needs_decision,handled,options_json,message,media_json FROM events WHERE id=?",
                          (int(st["App待送FUN事件"]),)).fetchone()
            叫醒 = c.execute("SELECT count(*) FROM events WHERE needs_decision=1 AND decision IS NOT NULL AND handled=0").fetchone()[0]
            待接單 = c.execute("SELECT count(*) FROM projects WHERE status='待接單'").fetchone()[0]
        self.assertEqual(p, ("等你決定", "boss@example.com", "小玥小則"))
        self.assertEqual(e[:3], ("估價", 1, 1))
        self.assertEqual(json.loads(e[3]), ["同意送FUN", "要修改"])
        self.assertIn(st["審核版本雜湊"], e[4]); self.assertIn("約 NT$", e[4]); self.assertIn("跟 Dot 說", e[4])
        self.assertEqual(len(json.loads(e[5])), 3)   # 每鏡首幀圖
        self.assertEqual((叫醒, 待接單), (0, 0))
        self.跑(("組包",)); self.跑(("組包",))
        with self.db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM events WHERE kind='估價'").fetchone()[0], 1)  # 重跑不重複

    def test_沒同意不送_要修改不送(self):
        self.跑(("組包", "送件"))
        self.assertEqual(self.manifests(), [])
        self.老闆在App按("要修改"); self.跑(("送件",))
        self.assertEqual(self.manifests(), [])

    def test_決定人不是老闆不算(self):
        self.跑(("組包",)); self.老闆在App按("同意送FUN", 誰="總監"); self.跑(("送件",))
        self.assertEqual(self.manifests(), [])

    def test_改版後舊的待送FUN作廢_要重新同意(self):
        self.跑(("組包",)); 舊 = self.狀態()["App待送FUN事件"]
        from test_交接測試 import 假圖
        假圖(self.案 / "S01_首幀.png", (9, 9, 9))
        self.跑(("組包",))
        新 = self.狀態()["App待送FUN事件"]
        self.assertNotEqual(舊, 新)
        with self.db() as c:
            self.assertEqual(c.execute("SELECT decision FROM events WHERE id=?", (int(舊),)).fetchone()[0], "已作廢")


class B_同意後送件到成片(基礎):
    def test_App同意_每鏡一次_送件單格式_到成片(self):
        self.跑(("組包",)); eid = self.老闆在App按()
        self.跑(("送件", "查任務"))
        ms = self.manifests()
        self.assertEqual(sorted(m["segment_id"] for m in ms), ["live-test-001_S01", "live-test-001_S02", "live-test-001_S03"])
        for m in ms:  # n8n_job.validate 會檢查的欄位
            self.assertTrue(re.fullmatch("[a-f0-9]{12}", m["project_id"]))
            self.assertTrue(re.fullmatch("[a-f0-9]{32}", m["job_id"]))
            self.assertIs(m["approved"], True); self.assertEqual(m["mode"], "production")
            self.assertEqual(m["approval_event"], int(eid)); self.assertEqual(m["ratio"], "16:9")
            self.assertEqual(m["assets"][0]["role"], "first_frame")
            self.assertTrue(1 <= len(m["assets"]) <= 9)
            self.assertNotIn("配樂", [a["label"] for a in m["assets"]])   # 只剪輯的配樂不送
            for a in m["assets"]:
                self.assertTrue(Path(a["path"]).is_file())
                self.assertEqual(a["key"], f"studio/shared/{a['sha256']}{Path(a['path']).suffix}")
            self.assertNotIn("版本：", m["prompt"])
        self.assertEqual(self.狀態()["階段"], "生成中")
        self.n8n.完成()
        self.跑(("查任務", "確認", "剪輯")); self.跑()
        self.assertEqual(self.狀態()["階段"], "待確認分鏡")
        self.全部確認(); self.跑()
        st = self.狀態()
        self.assertEqual(st["階段"], "成片完成")
        self.assertEqual(len(self.n8n.收到), 3)   # 重跑也只通知 3 次
        with self.db() as c:
            msgs = [r[0] for r in c.execute("SELECT message FROM events WHERE project_id=? AND actor='n8n' ORDER BY id", (st["App專案"],))]
            最後 = c.execute("SELECT media_json FROM events WHERE project_id=? ORDER BY id DESC LIMIT 1", (st["App專案"],)).fetchone()[0]
        self.assertTrue(any("已送 FUN" in m for m in msgs)); self.assertTrue(any("成片完成" in m for m in msgs))
        self.assertTrue(json.loads(最後)[0].endswith(".mp4"))

    def test_Dot轉述同意(self):
        self.跑(("組包",))
        r = 正.轉述同意(self.根, "live-test-001", "老闆說：好，送出去")
        self.assertEqual(r["決定人"], "Dot轉述")
        with self.assertRaises(SystemExit):   # 不能同意兩次
            正.轉述同意(self.根, "live-test-001", "再一次")
        self.跑(("送件",))
        self.assertEqual(len(self.manifests()), 3)
        with self.db() as c:
            self.assertIn("老闆跟 Dot 說", c.execute("SELECT decision_note FROM events WHERE id=?", (int(r["事件"]),)).fetchone()[0])

    def test_通知逾時_只查原送件單(self):
        self.n8n.逾時 = True
        self.跑(("組包",)); self.老闆在App按(); self.跑(("送件",))
        self.assertEqual({s["狀態"] for s in self.狀態()["鏡頭"]}, {"送件不明"})
        self.n8n.逾時 = False
        self.跑(("送件", "查任務"))
        self.assertEqual(len(self.manifests()), 3)
        self.assertEqual({s["狀態"] for s in self.狀態()["鏡頭"]}, {"生成中"})
        self.n8n.完成(); self.跑(); self.全部確認(); self.跑()
        self.assertEqual(self.狀態()["階段"], "成片完成")

    def test_FUN異常不重送_回報App(self):
        self.跑(("組包",)); self.老闆在App按(); self.跑(("送件",))
        job = self.n8n.收到[0]
        (self.送件根 / job / "status.json").write_text(json.dumps({"status": "submission_unknown", "message": "未取得任務編號"}), encoding="utf-8")
        self.跑()
        st = self.狀態()
        self.assertEqual(st["階段"], "需處理"); self.assertEqual(len(self.manifests()), 3)
        with self.db() as c:
            self.assertTrue(c.execute("SELECT count(*) FROM events WHERE kind='問題' AND message LIKE '%submission_unknown%'").fetchone()[0])


    def test_下載中斷_重抓後接回_不重新生成(self):
        self.跑(("組包",)); self.老闆在App按()
        self.跑(("送件", "查任務"))
        self.n8n.完成()
        job = self.n8n.收到[0]
        p = self.送件根 / job / "status.json"
        好 = p.read_text(encoding="utf-8")
        p.write_text(json.dumps({"status": "download_failed", "message": "下載中斷"}), encoding="utf-8")
        self.跑(("查任務",))
        s = next(x for x in self.狀態()["鏡頭"] if x["任務"] == job)
        self.assertEqual(s["狀態"], "生成失敗"); self.assertIn("download_failed", s["錯誤"]); self.assertIn("重試失敗下載", s["錯誤"])
        p.write_text(好, encoding="utf-8")       # 工作台「重試失敗下載」重抓成功
        self.跑(("查任務",))
        s = next(x for x in self.狀態()["鏡頭"] if x["任務"] == job)
        self.assertEqual(s["狀態"], "待確認"); self.assertIsNone(s["錯誤"])
        self.assertEqual(len(self.n8n.收到), 3)   # 沒有重新送件

    def test_真的生成失敗_不會被當成下載中斷接回(self):
        self.跑(("組包",)); self.老闆在App按()
        self.跑(("送件", "查任務"))
        job = self.n8n.收到[0]
        (self.送件根 / job / "status.json").write_text(json.dumps({"status": "generation_failed"}), encoding="utf-8")
        self.跑(("查任務",)); self.跑(("查任務",))
        s = next(x for x in self.狀態()["鏡頭"] if x["任務"] == job)
        self.assertEqual(s["狀態"], "生成失敗"); self.assertNotIn("download_failed", s["錯誤"])
        self.assertEqual(len(self.n8n.收到), 3)


class C_分鏡確認(基礎):
    def 到待確認(self):
        self.跑(("組包",)); self.老闆在App按(); self.跑(("送件",)); self.n8n.完成(); self.跑()
        st = self.狀態()
        self.assertEqual(st["階段"], "待確認分鏡")
        return st

    def test_每鏡送分鏡確認_附影片和完整提示詞(self):
        st = self.到待確認()
        with self.db() as c:
            rows = c.execute("SELECT id,kind,needs_decision,handled,options_json,message,media_json FROM events "
                             "WHERE kind='分鏡確認' ORDER BY id").fetchall()
            叫醒 = c.execute("SELECT count(*) FROM events WHERE needs_decision=1 AND decision IS NOT NULL AND handled=0").fetchone()[0]
            狀 = c.execute("SELECT status FROM projects WHERE id=?", (st["App專案"],)).fetchone()[0]
        self.assertEqual(len(rows), 3)
        keys = []
        for r, x in zip(rows, st["鏡頭"]):
            self.assertEqual(str(r[0]), x["確認事件"])
            self.assertEqual(r[2:4], (1, 1)); self.assertEqual(json.loads(r[4]), ["沒問題", "要修改"])
            self.assertIn(f"2D watercolor, shot {x['鏡號']}, paper boat.", r[5])   # 完整提示詞
            self.assertIn(f"任務：{x['任務']}", r[5])
            m = json.loads(r[6]); keys += m
            self.assertTrue(m[0].endswith(".mp4")); self.assertEqual(len(m), 4)  # 影片＋3 張圖
        self.assertEqual(len(keys), len(set(keys)))   # 同一秒上傳也不互蓋
        self.assertEqual((叫醒, 狀), (0, "等你決定"))
        self.跑(); self.跑()
        with self.db() as c:
            self.assertEqual(c.execute("SELECT count(*) FROM events WHERE kind='分鏡確認'").fetchone()[0], 3)  # 不重複

    def test_決定人不是老闆不算(self):
        self.到待確認()
        for x in ("S01", "S02", "S03"):
            self.老闆確認(x, 誰="總監")
        self.跑()
        self.assertEqual(self.狀態()["階段"], "待確認分鏡")

    def test_要修改_記學習_改版只重送那一鏡(self):
        self.到待確認()
        self.老闆確認("S01"); self.老闆確認("S03")
        self.老闆確認("S02", "要修改", "紙船要更小")
        self.跑()
        st = self.狀態()
        self.assertEqual(st["階段"], "待修改")
        with self.db() as c:
            self.assertTrue(c.execute("SELECT count(*) FROM events WHERE kind='問題' AND message LIKE '%紙船要更小%'").fetchone()[0])
        學 = json.loads((self.根 / "學習紀錄.json").read_text(encoding="utf-8"))["紀錄"]
        self.assertEqual((學[0]["鏡號"], 學[0]["意見"], 學[0]["決定人"]), ("S02", "紙船要更小", "boss@example.com"))
        改版(self.案, "v2", {"S02": "2D watercolor, shot S02, tiny paper boat."})
        self.跑(("組包",))
        st = self.狀態()
        with self.db() as c:
            msg = c.execute("SELECT message FROM events WHERE id=?", (int(st["App待送FUN事件"]),)).fetchone()[0]
        self.assertIn("鏡號清單：S02", msg); self.assertIn("沿用不重送：S01、S03", msg); self.assertIn("¥2.08", msg)
        正.轉述同意(self.根, "live-test-001", "好")
        self.跑(("送件",)); self.n8n.完成(); self.跑()
        self.assertEqual(len(self.manifests()), 4)            # 只多送 S02 一次
        r = 正.轉述確認(self.根, "live-test-001", "S02", "沒問題", "這次可以")
        self.assertEqual(r["決定人"], "Dot轉述")
        self.跑()
        st = self.狀態()
        self.assertEqual(st["階段"], "成片完成", st)
        學 = json.loads((self.根 / "學習紀錄.json").read_text(encoding="utf-8"))["紀錄"]
        self.assertEqual(學[0]["結果"], "改後通過"); self.assertIn("tiny", 學[0]["修改後提示詞"])

    def test_Dot轉述要修改(self):
        self.到待確認()
        正.轉述確認(self.根, "live-test-001", "S01", "要修改", "小玥的手要舉高一點")
        with self.assertRaises(SystemExit):
            正.轉述確認(self.根, "live-test-001", "S01", "沒問題", "再一次")
        self.跑()
        st = self.狀態()
        self.assertEqual(st["鏡頭"][0]["狀態"], "要修改")
        self.assertEqual(st["鏡頭"][0]["修改意見"], "小玥的手要舉高一點")


if __name__ == "__main__":
    unittest.main()
