"""交接流程（第二輪）的驗收測試：收件匣 → 組包 → 送件 → 查任務 → 剪輯，全部用模擬服務。

執行：python -X utf8 test_交接流程.py -v
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

這裡 = Path(__file__).resolve().parent
sys.path.insert(0, str(這裡))
import 交接流程 as 流  # noqa: E402
import 審核包  # noqa: E402
import 送件閘門 as 閘  # noqa: E402
from test_交接測試 import 假圖, 假聲音  # noqa: E402


def 建v2案(夾: Path, 專案="dryrun-v2", 版本="v1", 缺首幀鏡=None) -> Path:
    """3 鏡、24 秒：S01 有對白（送生成）＋配樂（只剪輯）；S02 有對白＋音效；S03 無台詞無聲音。"""
    夾.mkdir(parents=True, exist_ok=True)
    (夾 / "01_企劃書.md").write_text(f"版本：{版本}\n# 企劃\n等雨的紙船\n", encoding="utf-8")
    (夾 / "02_分鏡.md").write_text(f"版本：{版本}\n# 分鏡\n", encoding="utf-8")
    假圖(夾 / "角色_小玥.png", (250, 200, 200))
    假圖(夾 / "場景_巷口.png", (90, 90, 140))
    假聲音(夾 / "配樂.wav", 20.0)
    鏡頭 = []
    for i in range(1, 4):
        s = f"S{i:02d}"
        (夾 / f"{s}_提示詞.txt").write_text(f"版本：{版本}\n2D watercolor, shot {s}, paper boat.\n", encoding="utf-8")
        if s != 缺首幀鏡:
            假圖(夾 / f"{s}_首幀.png", (60 + i * 40, 120, 160))
        圖 = [{"檔": f"{s}_首幀.png", "用途": "首幀"}, {"檔": "角色_小玥.png", "用途": "角色"},
             {"檔": "場景_巷口.png", "用途": "場景"}]
        台詞, 聲 = [], []
        if i < 3:
            假聲音(夾 / f"{s}_對白.wav", 3.0)
            台詞 = [{"說話人": "小玥", "內容": f"第 {i} 句台詞"}]
            聲 = [{"檔": f"{s}_對白.wav", "用途": "對白", "送生成": True}]
        if i == 1:
            聲.append({"檔": "配樂.wav", "用途": "配樂", "送生成": False})
        if i == 2:
            假聲音(夾 / "S02_雨聲.wav", 2.0)
            聲.append({"檔": "S02_雨聲.wav", "用途": "音效", "送生成": True})
        鏡頭.append({"鏡號": s, "秒數": 8, "提示詞": f"{s}_提示詞.txt", "圖片": 圖, "台詞": 台詞, "聲音": 聲})
    (夾 / "送件清單.json").write_text(json.dumps({
        "專案": 專案, "版本": 版本, "系列": "小玥小則", "比例": "9:16", "模型": 審核包.模型,
        "企劃": "01_企劃書.md", "分鏡": "02_分鏡.md", "鏡頭": 鏡頭}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 夾


def 核准(根: Path, 專案: str, 決定="同意送FUN", *多):
    r = subprocess.run([sys.executable, "-X", "utf8", str(這裡 / "模擬核准.py"), "--根", str(根), "--專案", 專案,
                        "--決定", 決定, *多], capture_output=True, text=True, encoding="utf-8")
    assert r.returncode == 0, r.stdout + r.stderr


def 確認鏡(根: Path, 專案: str, 鏡號: str, 決定="沒問題", 意見=""):
    核准(根, 專案, 決定, "--類型", "分鏡確認", "--鏡號", 鏡號, "--意見", 意見)


def 改版(夾: Path, 新版本: str, 新提示詞: dict | None = None):
    """Dot 改版：所有文件版本 +1，指定的鏡換新提示詞。"""
    舊 = json.loads((夾 / "送件清單.json").read_text(encoding="utf-8"))
    for p in list(夾.glob("*.md")) + list(夾.glob("*_提示詞.txt")):
        if p.name.startswith("審核包"):
            continue
        p.write_text(p.read_text(encoding="utf-8").replace(f"版本：{舊['版本']}", f"版本：{新版本}"), encoding="utf-8")
    for 鏡, 詞 in (新提示詞 or {}).items():
        (夾 / f"{鏡}_提示詞.txt").write_text(f"版本：{新版本}\n{詞}\n", encoding="utf-8")
    舊["版本"] = 新版本
    (夾 / "送件清單.json").write_text(json.dumps(舊, ensure_ascii=False, indent=2), encoding="utf-8")


class 基礎(unittest.TestCase):
    def setUp(self):
        self.根 = Path(tempfile.mkdtemp(prefix="交接流程_"))
        self.案 = 建v2案(self.根 / "收件匣" / "等雨的紙船")

    def tearDown(self):
        shutil.rmtree(self.根, ignore_errors=True)

    def 狀態(self, 專案="dryrun-v2") -> dict:
        return json.loads((self.根 / "狀態" / f"{專案}.json").read_text(encoding="utf-8"))

    def 任務們(self) -> list[dict]:
        return [json.loads(p.read_text(encoding="utf-8")) for p in (self.根 / "模擬服務").glob("sim-*.json")]

    def 設定服務(self, **kw):
        (self.根 / "模擬服務").mkdir(parents=True, exist_ok=True)
        (self.根 / "模擬服務" / "設定.json").write_text(json.dumps(kw, ensure_ascii=False), encoding="utf-8")

    def 跑一輪(self):
        流.組包(self.根); 流.送件(self.根); 流.查任務(self.根); 流.確認(self.根); 流.剪輯(self.根)

    def 全部確認(self, 專案="dryrun-v2"):
        for s in self.狀態(專案)["鏡頭"]:
            if s["狀態"] == "待確認":
                確認鏡(self.根, 專案, s["鏡號"])


class A_送件清單第二版(基礎):
    def test_用途台詞聲音分類(self):
        包 = 審核包.build(self.案, 寫檔=True)
        self.assertEqual(包["狀態"], "可送", 包["異常清單"])
        self.assertEqual(包["片長秒數"], 24)
        s1, s2, s3 = 包["鏡頭"]
        self.assertEqual([x["用途"] for x in s1["圖片"]], ["首幀", "角色", "場景"])
        self.assertEqual(s1["台詞"][0]["說話人"], "小玥")
        self.assertNotIn("配樂.wav", s1["送生成素材"])          # 只剪輯的配樂不送生成
        self.assertLessEqual(s1["聲音秒數"], 15)                   # 20 秒配樂不算進 15 秒上限
        self.assertEqual(s3["聲音"], [])                           # 無台詞無聲音也可以
        md = (self.案 / "審核包.md").read_text(encoding="utf-8")
        for 字 in ("片長：24", "9:16", "¥6.24", "只剪輯", "首幀", "無台詞"):
            self.assertIn(字, md)

    def 擋(self, 改, 關鍵字):
        p = self.案 / "送件清單.json"
        d = json.loads(p.read_text(encoding="utf-8")); 改(d); p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
        包 = 審核包.build(self.案, 寫檔=False)
        self.assertEqual(包["狀態"], "不可送")
        self.assertTrue(any(關鍵字 in a["說明"] for a in 包["異常清單"]), 包["異常清單"])

    def test_首幀不在第一張(self):
        self.擋(lambda d: d["鏡頭"][0]["圖片"].reverse(), "首幀要排第一張")

    def test_第一張是角色圖(self):
        self.擋(lambda d: d["鏡頭"][0].update(圖片=[{"檔": "角色_小玥.png", "用途": "角色"}]), "不能是角色圖")

    def test_用途寫錯(self):
        self.擋(lambda d: d["鏡頭"][1]["聲音"][0].update(用途="旁白"), "用途要是")

    def test_送生成聲音超過2個(self):
        self.擋(lambda d: d["鏡頭"][0]["聲音"][1].update(送生成=True), "送生成的聲音")

    def test_台詞缺說話人(self):
        self.擋(lambda d: d["鏡頭"][0].update(台詞=[{"內容": "嗨"}]), "說話人")


class B_組包與狀態(基礎):
    def test_正常出包並寫狀態給Dot(self):
        流.組包(self.根)
        st = self.狀態()
        self.assertEqual(st["階段"], "待送FUN")
        self.assertEqual([s["狀態"] for s in st["鏡頭"]], ["待核准"] * 3)
        self.assertIn("等俊錡", st["下一步"])
        總 = json.loads((self.根 / "狀態" / "總覽.json").read_text(encoding="utf-8"))
        self.assertEqual(總["專案"]["dryrun-v2"]["階段"], "待送FUN")

    def test_缺件會報錯_不影響別案(self):
        建v2案(self.根 / "收件匣" / "缺首幀案", 專案="dryrun-missing", 缺首幀鏡="S02")
        流.組包(self.根)
        壞 = self.狀態("dryrun-missing")
        self.assertEqual(壞["階段"], "不可送")
        self.assertIn("S02", 壞["下一步"]); self.assertIn("缺檔", 壞["下一步"])
        self.assertEqual(self.狀態()["階段"], "待送FUN")

    def test_同一案重跑不重建(self):
        流.組包(self.根); 建立 = self.狀態()["建立時間"]
        r = 流.組包(self.根)
        self.assertIn("接續", r[0]["結果"])
        self.assertEqual(self.狀態()["建立時間"], 建立)
        self.assertEqual(len([p for p in (self.根 / "狀態").glob("*.json") if p.name != "總覽.json"]), 1)

    def test_同一案重投到另一個資料夾不重建(self):
        流.組包(self.根)
        shutil.copytree(self.案, self.根 / "收件匣" / "等雨的紙船_再投一次")
        r = 流.組包(self.根)
        self.assertTrue(any("重複投件" in x["結果"] for x in r), r)
        self.assertEqual(Path(self.狀態()["交接資料夾"]), self.案.resolve())

    def test_同編號不同內容會警示不覆蓋(self):
        流.組包(self.根)
        建v2案(self.根 / "收件匣" / "別的案子", 版本="v2")
        流.組包(self.根)
        st = self.狀態()
        self.assertEqual(Path(st["交接資料夾"]), self.案.resolve())
        self.assertTrue(st["警示"])

    def test_專案編號不合格(self):
        p = self.案 / "送件清單.json"
        d = json.loads(p.read_text(encoding="utf-8")); d["專案"] = "../壞"; p.write_text(json.dumps(d), encoding="utf-8")
        r = 流.組包(self.根)
        self.assertIn("不合格", r[0]["結果"])
        self.assertFalse(list((self.根 / "狀態").glob("dryrun*.json")))


class C_送件與防重(基礎):
    def test_沒同意不送(self):
        流.組包(self.根); 流.送件(self.根)
        self.assertEqual(self.任務們(), [])
        self.assertEqual(self.狀態()["階段"], "待送FUN")

    def test_要修改不送(self):
        流.組包(self.根); 核准(self.根, "dryrun-v2", "要修改"); 流.送件(self.根)
        self.assertEqual(self.任務們(), [])

    def test_核准後三鏡各送一次_重跑不重送(self):
        流.組包(self.根); 核准(self.根, "dryrun-v2")
        for _ in range(4):
            self.跑一輪()
        任務 = self.任務們()
        self.assertEqual(sorted(t["鏡號"] for t in 任務), ["S01", "S02", "S03"])
        self.assertTrue(all(t["送件次數"] == 1 for t in 任務), 任務)

    def test_多鏡送件會錯開(self):
        import time as 時
        class 記時服務(流.模擬服務):
            送件間隔 = 0.3
            時間 = []
            def 送件(self, 包, 鏡號, 事件=None):
                self.時間.append(時.time())
                return super().送件(包, 鏡號, 事件=事件)
        服務 = 記時服務(self.根)
        流.組包(self.根); 核准(self.根, "dryrun-v2"); 流.送件(self.根, 服務)
        t = 服務.時間
        self.assertEqual(len(t), 3)
        self.assertTrue(all(b - a >= 0.29 for a, b in zip(t, t[1:])), t)

    def test_重複核准也不重送(self):
        流.組包(self.根); 核准(self.根, "dryrun-v2"); 流.送件(self.根)
        核准(self.根, "dryrun-v2"); 流.送件(self.根)
        self.assertTrue(all(t["送件次數"] == 1 for t in self.任務們()))

    def test_核准後改素材要重新同意(self):
        流.組包(self.根); 核准(self.根, "dryrun-v2")
        假圖(self.案 / "S01_首幀.png", (1, 2, 3))      # 同意後換圖
        流.組包(self.根); 流.送件(self.根)
        st = self.狀態()
        self.assertEqual(self.任務們(), [])
        self.assertEqual(st["階段"], "待送FUN")
        self.assertIn("舊版本", st["下一步"])
        self.assertTrue(st["歷史"])

    def test_中斷後接續不重送(self):
        流.組包(self.根); 核准(self.根, "dryrun-v2"); 流.送件(self.根)
        st = self.狀態()
        for s in st["鏡頭"]:          # 模擬：帳本已放行、狀態檔還沒寫回就中斷
            s.update(狀態="待核准", 任務=None)
        st["階段"] = "待送FUN"
        (self.根 / "狀態" / "dryrun-v2.json").write_text(json.dumps(st, ensure_ascii=False), encoding="utf-8")
        流.送件(self.根)
        self.assertTrue(all(t["送件次數"] == 1 for t in self.任務們()))
        self.assertEqual({s["狀態"] for s in self.狀態()["鏡頭"]}, {"已送出"})

    def test_同時兩個流程搶同一案(self):
        流.組包(self.根); 核准(self.根, "dryrun-v2")
        (self.根 / "狀態" / "dryrun-v2.lock").write_text("別的程序", encoding="utf-8")
        r = 流.送件(self.根)
        self.assertIn("正在被另一個流程處理", r[0]["結果"])
        self.assertEqual(self.任務們(), [])


class D_逾時只查原任務(基礎):
    def test_逾時後查回原任務_不重送(self):
        self.設定服務(逾時鏡=["S02"])
        流.組包(self.根); 核准(self.根, "dryrun-v2"); 流.送件(self.根)
        st = self.狀態()
        self.assertEqual(st["鏡頭"][1]["狀態"], "送件不明")
        for _ in range(3):
            self.跑一輪()
        self.assertEqual(self.狀態()["階段"], "待確認分鏡")
        self.全部確認(); self.跑一輪()
        st = self.狀態()
        self.assertEqual(st["階段"], "成片完成", st)
        self.assertTrue(all(t["送件次數"] == 1 for t in self.任務們()))

    def test_服務沒收到_停在需處理_永不重送(self):
        self.設定服務(遺失鏡=["S03"])
        流.組包(self.根); 核准(self.根, "dryrun-v2")
        for _ in range(4):
            self.跑一輪()
        st = self.狀態()
        self.assertEqual(st["階段"], "需處理")
        self.assertEqual(st["鏡頭"][2]["狀態"], "送件不明")
        self.assertIn("禁止重送", st["下一步"])
        self.assertEqual(sorted(t["鏡號"] for t in self.任務們()), ["S01", "S02"])
        self.assertEqual({s["狀態"] for s in st["鏡頭"][:2]}, {"待確認"})   # 其他鏡照常

    def test_生成失敗不自動重送(self):
        self.設定服務(失敗鏡=["S01"])
        流.組包(self.根); 核准(self.根, "dryrun-v2")
        for _ in range(3):
            self.跑一輪()
        st = self.狀態()
        self.assertEqual(st["鏡頭"][0]["狀態"], "生成失敗")
        self.assertEqual(st["階段"], "需處理")
        self.assertTrue(all(t["送件次數"] == 1 for t in self.任務們()))


class E_下載剪輯與交付(基礎):
    def test_完整走到成片_Dot讀得到路徑(self):
        流.組包(self.根); 核准(self.根, "dryrun-v2")
        self.跑一輪()
        self.assertEqual(self.狀態()["階段"], "生成中")   # 第一次查還在生成
        self.跑一輪()
        self.assertEqual(self.狀態()["階段"], "待確認分鏡")      # 生成完先給俊錡確認分鏡，不會直接剪
        self.assertFalse((self.根 / "狀態" / "dryrun-v2" / "成片").exists())
        self.全部確認(); self.跑一輪()
        st = self.狀態()
        self.assertEqual(st["階段"], "成片完成", st)
        成片 = Path(st["成片路徑"])
        self.assertTrue(成片.is_file())
        秒 = float(subprocess.run([流.找ffmpeg("ffprobe"), "-v", "error", "-show_entries", "format=duration",
                                   "-of", "csv=p=0", str(成片)], capture_output=True, text=True).stdout)
        self.assertAlmostEqual(秒, 24, delta=0.5)
        交接 = json.loads(Path(st["剪輯交接"]).read_text(encoding="utf-8"))
        self.assertEqual(交接["鏡頭"][0]["只剪輯的聲音"][0]["檔"], "配樂.wav")
        self.assertEqual(交接["鏡頭"][1]["台詞"][0]["內容"], "第 2 句台詞")
        總 = json.loads((self.根 / "狀態" / "總覽.json").read_text(encoding="utf-8"))
        self.assertEqual(總["專案"]["dryrun-v2"]["成片路徑"], str(成片))
        self.assertIn("對外發布要另外同意", 總["專案"]["dryrun-v2"]["下一步"])


class G_分鏡確認與學習紀錄(基礎):
    def 到待確認(self):
        流.組包(self.根); 核准(self.根, "dryrun-v2")
        self.跑一輪(); self.跑一輪()
        st = self.狀態()
        self.assertEqual(st["階段"], "待確認分鏡")
        self.assertTrue(all(s["確認事件"] for s in st["鏡頭"]))    # 每鏡都送了分鏡確認
        return st

    def test_部分確認不剪(self):
        self.到待確認()
        確認鏡(self.根, "dryrun-v2", "S01"); 確認鏡(self.根, "dryrun-v2", "S02")
        self.跑一輪()
        st = self.狀態()
        self.assertEqual([s["狀態"] for s in st["鏡頭"]], ["已確認", "已確認", "待確認"])
        self.assertEqual(st["階段"], "待確認分鏡"); self.assertIn("S03", st["下一步"])
        self.assertNotIn("成片路徑", st)

    def test_要修改記學習_不剪(self):
        self.到待確認()
        確認鏡(self.根, "dryrun-v2", "S01"); 確認鏡(self.根, "dryrun-v2", "S03")
        確認鏡(self.根, "dryrun-v2", "S02", "要修改", "紙船太大，要像手掌大小")
        self.跑一輪()
        st = self.狀態()
        self.assertEqual(st["階段"], "待修改")
        self.assertIn("紙船太大", st["下一步"]); self.assertIn("學習紀錄", st["下一步"])
        學 = json.loads((self.根 / "學習紀錄.json").read_text(encoding="utf-8"))["紀錄"]
        self.assertEqual(len(學), 1)
        self.assertEqual((學[0]["鏡號"], 學[0]["意見"], 學[0]["結果"]), ("S02", "紙船太大，要像手掌大小", "待改"))
        self.assertIn("shot S02", 學[0]["原提示詞"])
        md = (self.根 / "學習紀錄.md").read_text(encoding="utf-8")
        self.assertIn("紙船太大", md); self.assertIn("shot S02", md)
        self.assertNotIn("成片路徑", st)

    def test_改版只重送要修改的鏡_已確認沿用(self):
        self.到待確認()
        for 鏡 in ("S01", "S03"):
            確認鏡(self.根, "dryrun-v2", 鏡)
        確認鏡(self.根, "dryrun-v2", "S02", "要修改", "紙船太大")
        self.跑一輪()
        改版(self.案, "v2", {"S02": "2D watercolor, shot S02, a palm-sized paper boat."})
        流.組包(self.根)
        st = self.狀態()
        self.assertEqual([s["狀態"] for s in st["鏡頭"]], ["已確認", "待核准", "已確認"])
        self.assertEqual(st["階段"], "待送FUN")
        self.assertEqual(st["要送鏡號"], ["S02"])
        self.assertIn("¥2.08", st["費用說明"])                 # 只算 S02 的 8 秒
        學 = json.loads((self.根 / "學習紀錄.json").read_text(encoding="utf-8"))["紀錄"][0]
        self.assertIn("palm-sized", 學["修改後提示詞"]); self.assertEqual(學["結果"], "已改，待重新確認")
        核准(self.根, "dryrun-v2")
        self.跑一輪(); self.跑一輪()
        任務 = self.任務們()
        self.assertEqual(sorted(t["鏡號"] for t in 任務), ["S01", "S02", "S02", "S03"])   # 只多送一次 S02
        self.assertTrue(all(t["送件次數"] == 1 for t in 任務))
        self.assertEqual(self.狀態()["階段"], "待確認分鏡")
        確認鏡(self.根, "dryrun-v2", "S02"); self.跑一輪()
        st = self.狀態()
        self.assertEqual(st["階段"], "成片完成", st)
        self.assertTrue((self.根 / "狀態" / "dryrun-v2" / "成品" / "S02_改前第1次.mp4").is_file())   # 舊版留著對照
        學 = json.loads((self.根 / "學習紀錄.json").read_text(encoding="utf-8"))["紀錄"][0]
        self.assertEqual(學["結果"], "改後通過")

    def test_要修改但沒改內容_不送(self):
        self.到待確認()
        for 鏡 in ("S01", "S03"):
            確認鏡(self.根, "dryrun-v2", 鏡)
        確認鏡(self.根, "dryrun-v2", "S02", "要修改", "紙船太大")
        self.跑一輪()
        改版(self.案, "v2")                                       # 只改版本號，S02 沒改
        流.組包(self.根)
        st = self.狀態()
        self.assertEqual(st["鏡頭"][1]["狀態"], "要修改")
        self.assertEqual(st["階段"], "待修改"); self.assertIn("內容還沒改", st["下一步"])
        self.assertEqual(st["要送鏡號"], [])

    def test_失敗的鏡改版重送_等確認的鏡沿用(self):
        self.設定服務(失敗鏡=["S02"])
        流.組包(self.根); 核准(self.根, "dryrun-v2")
        self.跑一輪(); self.跑一輪()
        st = self.狀態()
        self.assertEqual([s["狀態"] for s in st["鏡頭"]], ["待確認", "生成失敗", "待確認"])
        self.設定服務()
        改版(self.案, "v2")                                       # 內容不變，只為了重送失敗的 S02
        流.組包(self.根)
        st = self.狀態()
        self.assertEqual([s["狀態"] for s in st["鏡頭"]], ["待確認", "待核准", "待確認"])
        self.assertEqual(st["階段"], "待送FUN"); self.assertEqual(st["要送鏡號"], ["S02"])
        核准(self.根, "dryrun-v2")
        self.跑一輪(); self.跑一輪()
        self.assertEqual(sorted(t["鏡號"] for t in self.任務們()), ["S01", "S02", "S02", "S03"])
        self.assertEqual(self.狀態()["階段"], "待確認分鏡")
        self.全部確認(); self.跑一輪()
        self.assertEqual(self.狀態()["階段"], "成片完成")

    def test_舊任務的確認不算(self):
        self.到待確認()
        事件檔 = self.根 / "假事件.json"
        事 = json.loads(事件檔.read_text(encoding="utf-8"))
        事["X"] = {"類型": "分鏡確認", "決定": "沒問題", "專案": "dryrun-v2", "鏡號": "S01", "任務": "別的任務"}
        事件檔.write_text(json.dumps(事, ensure_ascii=False), encoding="utf-8")
        self.跑一輪()
        self.assertEqual(self.狀態()["鏡頭"][0]["狀態"], "待確認")

    def test_記心得(self):
        self.到待確認()
        確認鏡(self.根, "dryrun-v2", "S02", "要修改", "紙船太大")
        self.跑一輪()
        流.記心得(self.根, "L001", "物件大小要寫具體參照（手掌大小）")
        self.assertIn("手掌大小", (self.根 / "學習紀錄.md").read_text(encoding="utf-8"))


class F_沒有付費路徑(unittest.TestCase):
    def test_流程程式沒有真送件路徑(self):
        for 檔 in ("交接流程.py", "模擬核准.py"):
            碼 = (這裡 / 檔).read_text(encoding="utf-8")
            for 禁 in ("import video_bridge", "import n8n_job", "urllib", "requests", "http://", "https://",
                      "prepare_job(", "工作室App", "wrangler", "金鑰"):
                self.assertNotIn(禁, 碼.replace("不讀任何金鑰", ""), f"{檔} 不能出現 {禁}")

    def test_測試流程不會走正式接線(self):
        文字 = (這裡 / "n8n_交接測試流程_DRYRUN.json").read_text(encoding="utf-8")
        self.assertNotIn("--正式", 文字)
        self.assertNotIn("交接\\\\正式", 文字)

    def test_正式流程停用_只手動_不寫死鏡號_沒有核准步驟(self):
        wf = json.loads((這裡 / "n8n_交接正式流程_手動.json").read_text(encoding="utf-8"))
        self.assertFalse(wf["active"])
        self.assertEqual({n["type"] for n in wf["nodes"]}, {"n8n-nodes-base.manualTrigger", "n8n-nodes-base.executeCommand"})
        文字 = json.dumps(wf, ensure_ascii=False)
        for 禁 in ("S01", "模擬核准", "轉述同意", "webhook", "http"):
            self.assertNotIn(禁, 文字)

    def test_n8n流程不寫死鏡號_也沒有核准步驟(self):
        wf = json.loads((這裡 / "n8n_交接測試流程_DRYRUN.json").read_text(encoding="utf-8"))
        文字 = json.dumps(wf, ensure_ascii=False)
        self.assertNotIn("S01", 文字)
        self.assertNotIn("模擬核准", 文字)
        for 步 in ("組包", "送件", "查任務", "剪輯", "總覽"):
            self.assertIn(f"交接流程.py {步}", 文字)


if __name__ == "__main__":
    unittest.main()
