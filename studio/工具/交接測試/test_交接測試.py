"""交接測試版的驗收測試（只用假資料，不呼叫任何生成服務、不碰正式 App／n8n）。

執行：python -X utf8 test_交接測試.py -v
"""
from __future__ import annotations

import json
import multiprocessing as mp
import shutil
import struct
import sys
import tempfile
import threading
import unittest
import wave
import zlib
from pathlib import Path

這裡 = Path(__file__).resolve().parent
sys.path.insert(0, str(這裡))
import 審核包  # noqa: E402
import 送件閘門 as 閘  # noqa: E402


def 假圖(p: Path, 色=(200, 120, 80)):
    raw = b"".join(b"\x00" + bytes(色) * 4 for _ in range(4))
    def 塊(t, d):
        return struct.pack(">I", len(d)) + t + d + struct.pack(">I", zlib.crc32(t + d) & 0xFFFFFFFF)
    p.write_bytes(b"\x89PNG\r\n\x1a\n" + 塊(b"IHDR", struct.pack(">IIBBBBB", 4, 4, 8, 2, 0, 0, 0))
                  + 塊(b"IDAT", zlib.compress(raw)) + 塊(b"IEND", b""))


def 假聲音(p: Path, 秒: float):
    with wave.open(str(p), "w") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(8000)
        w.writeframes(b"\x00\x00" * int(8000 * 秒))


def 建交接資料夾(根: Path, 鏡數=3, 版本="v1") -> Path:
    根.mkdir(parents=True, exist_ok=True)
    (根 / "01_企劃書.md").write_text(f"版本：{版本}\n# 企劃\n小玥小則 dry run 測試企劃\n", encoding="utf-8")
    (根 / "02_分鏡.md").write_text(f"版本：{版本}\n# 分鏡\n", encoding="utf-8")
    假圖(根 / "角色_小玥.png", (250, 200, 200))
    鏡頭 = []
    for i in range(1, 鏡數 + 1):
        s = f"S{i:02d}"
        (根 / f"{s}_提示詞.txt").write_text(f"版本：{版本}\n2D watercolor, shot {s}, Xiaoyue waves.\n", encoding="utf-8")
        假圖(根 / f"{s}_首幀.png", (80 + i * 30, 120, 160))
        假聲音(根 / f"{s}_台詞.wav", 4.0)
        鏡頭.append({"鏡號": s, "秒數": 8, "提示詞": f"{s}_提示詞.txt",
                     "參考素材": [f"{s}_首幀.png", "角色_小玥.png"], "聲音": [f"{s}_台詞.wav"]})
    (根 / "送件清單.json").write_text(json.dumps({
        "專案": "dryrun-001", "版本": 版本, "系列": "小玥小則", "比例": "9:16", "模型": 審核包.模型,
        "企劃": "01_企劃書.md", "分鏡": "02_分鏡.md", "鏡頭": 鏡頭}, ensure_ascii=False, indent=2), encoding="utf-8")
    return 根


def 改清單(根: Path, f):
    p = 根 / "送件清單.json"
    d = json.loads(p.read_text(encoding="utf-8"))
    f(d)
    p.write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")


def 寫事件(檔: Path, 事件: dict):
    檔.write_text(json.dumps(事件, ensure_ascii=False), encoding="utf-8")


def _子程序放行(args):
    事件檔, 資料夾, 帳本 = args
    try:
        閘.檢查並放行(閘.MockEventSource(事件檔), "E1", 資料夾, "S01", 帳本, 閘.假送件("成功"))
        return 1
    except 閘.拒絕:
        return 0


class 基礎(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="交接測試_"))
        self.夾 = 建交接資料夾(self.tmp / "交接")
        self.帳本 = self.tmp / "帳本"
        self.事件檔 = self.tmp / "假事件.json"
        包 = 審核包.build(self.夾, 寫檔=False)
        self.雜湊 = 包["審核版本雜湊"]
        寫事件(self.事件檔, {
            "E1": {"類型": "待送FUN", "決定": "同意送FUN", "專案": "dryrun-001", "審核版本雜湊": self.雜湊, "鏡號清單": ["S01", "S02", "S03"]},
            "E2": {"類型": "待送FUN", "決定": "同意送FUN", "專案": "dryrun-001", "審核版本雜湊": self.雜湊, "鏡號清單": ["S01", "S02", "S03"]},
            "E_未決定": {"類型": "待送FUN", "決定": None, "專案": "dryrun-001", "審核版本雜湊": self.雜湊, "鏡號清單": ["S01"]},
            "E_不同意": {"類型": "待送FUN", "決定": "要修改", "專案": "dryrun-001", "審核版本雜湊": self.雜湊, "鏡號清單": ["S01"]},
            "E_錯專案": {"類型": "待送FUN", "決定": "同意送FUN", "專案": "other-999", "審核版本雜湊": self.雜湊, "鏡號清單": ["S01"]},
            "E_錯版本": {"類型": "待送FUN", "決定": "同意送FUN", "專案": "dryrun-001", "審核版本雜湊": "0" * 64, "鏡號清單": ["S01"]},
            "E_只同意S01": {"類型": "待送FUN", "決定": "同意送FUN", "專案": "dryrun-001", "審核版本雜湊": self.雜湊, "鏡號清單": ["S01"]},
            "E_估價類型": {"類型": "估價", "決定": "同意送FUN", "專案": "dryrun-001", "審核版本雜湊": self.雜湊, "鏡號清單": ["S01"]},
        })
        self.來源 = 閘.MockEventSource(self.事件檔)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def 放行(self, 事件="E1", 鏡="S01", 送=None):
        return 閘.檢查並放行(self.來源, 事件, self.夾, 鏡, self.帳本, 送 or 閘.假送件("成功"))


class T1_資料完整可組包(基礎):
    def test_完整資料可送(self):
        包 = 審核包.build(self.夾)
        self.assertEqual(包["狀態"], "可送", 包["異常清單"])
        self.assertEqual(len(包["鏡頭"]), 3)
        self.assertEqual(包["費用"]["人民幣"], 6.24)  # 24 秒 × ¥0.26
        self.assertTrue((self.夾 / "審核包.json").is_file() and (self.夾 / "審核包.md").is_file())


class T2_缺圖混版本超規格會擋(基礎):
    def 擋(self, 關鍵字):
        包 = 審核包.build(self.夾, 寫檔=False)
        self.assertEqual(包["狀態"], "不可送")
        self.assertTrue(any(關鍵字 in a["說明"] for a in 包["異常清單"]), 包["異常清單"])

    def test_缺圖(self):
        (self.夾 / "S02_首幀.png").unlink(); self.擋("缺檔")

    def test_混版本_提示詞(self):
        (self.夾 / "S03_提示詞.txt").write_text("版本：v0\nold prompt\n", encoding="utf-8"); self.擋("版本不一致")

    def test_混版本_分鏡(self):
        (self.夾 / "02_分鏡.md").write_text("版本：v2\n", encoding="utf-8"); self.擋("版本不一致")

    def test_秒數超過15(self):
        改清單(self.夾, lambda d: d["鏡頭"][0].update(秒數=16)); self.擋("4～15 秒")

    def test_秒數少於4(self):
        改清單(self.夾, lambda d: d["鏡頭"][0].update(秒數=3)); self.擋("4～15 秒")

    def test_參考素材超過9(self):
        改清單(self.夾, lambda d: d["鏡頭"][0].update(參考素材=["S01_首幀.png"] + ["角色_小玥.png"] * 9)); self.擋("1～9 個")

    def test_第一位不是圖(self):
        改清單(self.夾, lambda d: d["鏡頭"][0].update(參考素材=["S01_台詞.wav", "角色_小玥.png"])); self.擋("第一位")

    def test_聲音超過2個(self):
        改清單(self.夾, lambda d: d["鏡頭"][0].update(聲音=["S01_台詞.wav"] * 3)); self.擋("最多 2 個")

    def test_聲音超過15秒(self):
        假聲音(self.夾 / "長.wav", 12)
        改清單(self.夾, lambda d: d["鏡頭"][0].update(聲音=["S01_台詞.wav", "長.wav"])); self.擋("超過 15 秒")

    def test_外部路徑(self):
        改清單(self.夾, lambda d: d["鏡頭"][0].update(參考素材=["../外面.png"])); self.擋("不在交接資料夾")

    def test_空提示詞(self):
        (self.夾 / "S01_提示詞.txt").write_text("版本：v1\n\n", encoding="utf-8"); self.擋("空的")


class T3_未同意錯專案錯版本會擋(基礎):
    def 拒(self, 事件, 鏡="S01", 關鍵字=""):
        with self.assertRaises(閘.拒絕) as c:
            self.放行(事件, 鏡)
        self.assertIn(關鍵字, str(c.exception))

    def test_找不到事件(self): self.拒("E_不存在", 關鍵字="查不到")
    def test_未決定(self): self.拒("E_未決定", 關鍵字="沒有同意")
    def test_不同意(self): self.拒("E_不同意", 關鍵字="沒有同意")
    def test_錯專案(self): self.拒("E_錯專案", 關鍵字="專案不符")
    def test_錯版本(self): self.拒("E_錯版本", 關鍵字="重新審核")
    def test_不是待送FUN事件(self): self.拒("E_估價類型", 關鍵字="不是「待送FUN」")
    def test_沒同意這一鏡(self): self.拒("E_只同意S01", "S02", "沒有同意 S02")

    def test_同意後素材被換掉要重審(self):
        假圖(self.夾 / "S01_首幀.png", (1, 2, 3))
        self.拒("E1", 關鍵字="重新審核")

    def test_同意後費用變了要重審(self):
        改清單(self.夾, lambda d: d["鏡頭"][0].update(秒數=10))
        self.拒("E1", 關鍵字="重新審核")

    def test_不信manifest的approved旗標(self):
        改清單(self.夾, lambda d: d.update(approved=True))  # 自己寫 approved 也沒用，雜湊變了
        self.拒("E1", 關鍵字="重新審核")


class T4_防重複(基礎):
    def test_同一鏡多執行緒競爭只放行一次(self):
        成功 = []
        def 跑():
            try:
                self.放行("E1", "S01"); 成功.append(1)
            except 閘.拒絕:
                pass
        ts = [threading.Thread(target=跑) for _ in range(16)]
        [t.start() for t in ts]; [t.join() for t in ts]
        self.assertEqual(len(成功), 1)

    def test_同一鏡多程序競爭只放行一次(self):
        with mp.get_context("spawn").Pool(6) as p:
            r = p.map(_子程序放行, [(str(self.事件檔), str(self.夾), str(self.帳本))] * 12)
        self.assertEqual(sum(r), 1)

    def test_不同鏡各自通過(self):
        for s in ("S01", "S02", "S03"):
            self.assertEqual(self.放行("E1", s)["送件狀態"], "已送出")

    def test_同一事件同一鏡重複送(self):
        self.放行("E1", "S01")
        with self.assertRaises(閘.拒絕):
            self.放行("E1", "S01")

    def test_另一個同意事件也不能重送同一版同一鏡(self):
        self.放行("E1", "S01")
        with self.assertRaises(閘.拒絕) as c:
            self.放行("E2", "S01")
        self.assertIn("已經放行過", str(c.exception))


class T5_送件不明禁止重送(基礎):
    def test_逾時後不重送只查原任務(self):
        r = self.放行("E1", "S01", 閘.假送件("逾時"))
        self.assertEqual(r["送件狀態"], "送件不明")
        with self.assertRaises(閘.拒絕) as c:
            self.放行("E1", "S01")
        self.assertIn("禁止重送", str(c.exception))
        with self.assertRaises(閘.拒絕):
            self.放行("E2", "S01")

    def test_逾時不影響其他鏡(self):
        self.放行("E1", "S01", 閘.假送件("逾時"))
        self.assertEqual(self.放行("E1", "S02")["送件狀態"], "已送出")


class T6_測試流程沒有付費路徑(unittest.TestCase):
    def test_n8n測試流程(self):
        wf = json.loads((這裡 / "n8n_交接測試流程_DRYRUN.json").read_text(encoding="utf-8"))
        self.assertFalse(wf["active"])
        文字 = json.dumps(wf, ensure_ascii=False).lower()
        for 禁 in ("httprequest", "webhook", "5678", "fun", "toapis", "production", "video_bridge", "n8n_job", "music_job", "工作室app"):
            self.assertNotIn(禁, 文字, f"測試流程不能出現 {禁}")
        for n in wf["nodes"]:
            self.assertIn(n["type"], {"n8n-nodes-base.manualTrigger", "n8n-nodes-base.executeCommand",
                                      "n8n-nodes-base.if", "n8n-nodes-base.noOp"})

    def test_閘門程式沒有真送件路徑(self):
        for 檔 in ("送件閘門.py", "審核包.py"):
            碼 = (這裡 / 檔).read_text(encoding="utf-8")
            for 禁 in ("import video_bridge", "import n8n_job", "urllib", "requests", "http://", "https://", "prepare_job("):
                self.assertNotIn(禁, 碼, f"{檔} 不能出現 {禁}")


if __name__ == "__main__":
    unittest.main()
