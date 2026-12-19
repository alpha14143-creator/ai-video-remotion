"""交接流程（隔離測試版）：Dot 放進「收件匣」的案子，由 n8n 依序跑「組包 → 送件 → 查任務 → 剪輯」，
每一步都寫進「狀態」資料夾給 Dot 讀，重跑可以接續、不會重複建案或重複送件。

資料夾（都在 --根 底下）：
  收件匣\\<任一資料夾>\\送件清單.json   Dot 放案子的地方（每個子資料夾一案，專案編號寫在清單裡）
  狀態\\<專案>.json、狀態\\總覽.json     Dot 讀這裡：階段、更新時間、逐鏡狀態、錯誤、下一步、成片路徑
  狀態\\<專案>\\成品\\、成片\\            下載的每鏡影片、剪好的成片
  帳本\\                               送件閘門的放行紀錄（防重）
  假事件.json                          模擬的 App 同意事件（只有 模擬核准.py 會寫）
  模擬服務\\                           模擬的影片生成服務（假任務、假影片）

這一版只有模擬服務和模擬事件，程式裡沒有任何通往 FUN／ToAPIs／App／n8n webhook 的路徑，也不讀任何金鑰。

用法：python -X utf8 交接流程.py <組包|送件|查任務|剪輯|總覽> --根 <dryrun 資料夾> [--匯率 4.5]
"""
from __future__ import annotations

import argparse
import glob
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 審核包  # noqa: E402
import 送件閘門 as 閘  # noqa: E402

編號格式 = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_\-]{0,63}$")
送出後 = {"已送出", "生成中"}
要處理 = {"送件不明", "失敗", "生成失敗", "未放行"}
沒問題, 要修改 = "沒問題", "要修改"            # 分鏡確認的兩個選項
改版沿用 = {"已確認", "待確認", "要修改", "已下載", "已送出", "生成中", "送件不明"}  # 改版時鏡雜湊沒變就沿用


def 現在() -> str:
    return time.strftime("%Y-%m-%d %H:%M:%S")


def 找ffmpeg(名="ffmpeg") -> str | None:
    p = shutil.which(名)
    if p:
        return p
    本機 = os.environ.get("LOCALAPPDATA")
    if 本機:
        for c in glob.glob(os.path.join(本機, "Microsoft", "WinGet", "Packages", "*FFmpeg*", "**", "bin", 名 + ".exe"),
                           recursive=True):
            return c
    return None


class 狀態庫:
    def __init__(self, 根: Path):
        self.根 = Path(根) / "狀態"
        self.根.mkdir(parents=True, exist_ok=True)
        self.存 = 閘.帳本(self.根)  # 借用帳本的「Windows 檔案被占用時重試」讀寫

    def 讀(self, 專案: str) -> dict:
        return self.存.讀(專案 + ".json")

    def 寫(self, st: dict):
        st["更新時間"] = 現在()
        self.存.寫(st["專案"] + ".json", st)

    def 全部(self) -> list[dict]:
        return [self.讀(p.stem) for p in sorted(self.根.glob("*.json")) if p.name != "總覽.json"]

    @contextmanager
    def 鎖(self, 專案: str):
        鎖檔 = self.根 / (專案 + ".lock")
        for _ in range(2):
            try:
                fd = os.open(鎖檔, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
                os.write(fd, f"{os.getpid()} {現在()}".encode())
                os.close(fd)
                break
            except FileExistsError:
                if time.time() - 鎖檔.stat().st_mtime > 600:  # 超過 10 分鐘視為上次中斷留下的鎖
                    鎖檔.unlink(missing_ok=True)
                    continue
                raise RuntimeError(f"{專案} 正在被另一個流程處理，這次先跳過")
        else:
            raise RuntimeError(f"{專案} 拿不到處理鎖")
        try:
            yield
        finally:
            鎖檔.unlink(missing_ok=True)

    def 寫總覽(self):
        總 = {}
        for st in self.全部():
            計 = {}
            for s in st.get("鏡頭", []):
                計[s["狀態"]] = 計.get(s["狀態"], 0) + 1
            總[st["專案"]] = {k: st.get(k) for k in ("階段", "更新時間", "下一步", "費用說明", "成片路徑", "交接資料夾")}
            總[st["專案"]]["逐鏡"] = {s["鏡號"]: s["狀態"] for s in st.get("鏡頭", [])}
            總[st["專案"]]["錯誤數"] = len(st.get("錯誤", []))
        self.存.寫("總覽.json", {"更新時間": 現在(), "專案": 總})
        return 總


class 模擬服務:
    """模擬的影片生成服務。用「專案＋版本雜湊＋鏡號」當冪等鍵，送件逾時後可以用它查回原任務。
    設定.json：{"完成前查詢次數": 1, "逾時鏡": [...], "遺失鏡": [...], "失敗鏡": [...]}
      逾時鏡：服務收到了，但回應逾時（之後查得到原任務）
      遺失鏡：逾時且服務沒收到（查不到原任務）"""

    def __init__(self, 根: Path):
        self.根 = Path(根) / "模擬服務"
        (self.根 / "影片").mkdir(parents=True, exist_ok=True)
        self.存 = 閘.帳本(self.根)

    def 設定(self) -> dict:
        d = {"完成前查詢次數": 1, "逾時鏡": [], "遺失鏡": [], "失敗鏡": []}
        d.update(self.存.讀("設定.json"))
        return d

    @staticmethod
    def 鍵(專案: str, 雜湊: str, 鏡號: str) -> str:
        return hashlib.sha256(f"{專案}|{雜湊}|{鏡號}".encode()).hexdigest()[:16]

    def 送件(self, 包: dict, 鏡號: str, 事件=None) -> dict:
        設 = self.設定()
        if 鏡號 in 設["遺失鏡"]:
            raise TimeoutError("模擬：送件逾時，服務沒收到")
        k = self.鍵(包["專案"], 包["審核版本雜湊"], 鏡號)
        任務 = "sim-" + k[:12]
        舊 = self.存.讀(任務 + ".json")
        秒 = next(s["秒數"] for s in 包["鏡頭"] if s["鏡號"] == 鏡號)
        self.存.寫(任務 + ".json", {"任務": 任務, "鍵": k, "鏡號": 鏡號, "秒數": 秒, "查詢次數": 舊.get("查詢次數", 0),
                                  "送件次數": 舊.get("送件次數", 0) + 1, "狀態": "生成中"})
        if 鏡號 in 設["逾時鏡"]:
            raise TimeoutError("模擬：服務收到了，但回應逾時")
        return {"任務": 任務}

    def 查原任務(self, 專案: str, 雜湊: str, 鏡號: str) -> str | None:
        任務 = "sim-" + self.鍵(專案, 雜湊, 鏡號)[:12]
        return 任務 if self.存.讀(任務 + ".json") else None

    def 查(self, 任務: str) -> dict:
        t = self.存.讀(任務 + ".json")
        if not t:
            return {"狀態": "查無任務"}
        t["查詢次數"] = t.get("查詢次數", 0) + 1
        設 = self.設定()
        if t["鏡號"] in 設["失敗鏡"]:
            t["狀態"] = "失敗"
        elif t["查詢次數"] > 設["完成前查詢次數"] and t["狀態"] != "完成":
            影片 = self.根 / "影片" / (任務 + ".mp4")
            做假影片(影片, t["秒數"], t["鏡號"])
            t.update(狀態="完成", 影片=str(影片))
        self.存.寫(任務 + ".json", t)
        return t


def 做假影片(p: Path, 秒: float, 鏡號: str):
    ff = 找ffmpeg()
    if not ff:
        raise RuntimeError("找不到 ffmpeg，做不了假影片")
    色 = "#" + hashlib.md5(鏡號.encode()).hexdigest()[:6]
    subprocess.run([ff, "-y", "-v", "error", "-f", "lavfi", "-i", f"color=c={色}:s=180x320:d={秒}:r=10",
                    "-c:v", "mpeg4", "-q:v", "10", str(p)], check=True)


class 無App:
    """dry run 用：不連 App。正式版（正式接線.App）會在 App 建專案、送「待送FUN」、送每鏡的「分鏡確認」、回報每站進度。"""

    def 準備審核(self, 庫, st: dict, 包: dict):
        pass

    def 送分鏡確認(self, 庫, st: dict, s: dict, 包: dict) -> str:
        return "模擬"

    def 回報(self, 庫, st: dict, 舊階段: str | None):
        pass


# ───────────── 學習紀錄：老闆每次「要修改」都記下來，Dot 寫新提示詞前先讀 ─────────────
class 學習紀錄:
    """根\學習紀錄.json（完整）＋ 學習紀錄.md（給人和 Dot 讀）。
    一筆＝某鏡被要求修改一次：原提示詞、老闆意見 →（Dot 改版後）修改後提示詞 →（再確認後）結果。"""

    def __init__(self, 根: Path):
        self.根 = Path(根)
        self.存 = 閘.帳本(self.根)

    def 全部(self) -> list[dict]:
        return self.存.讀("學習紀錄.json").get("紀錄", [])

    def _寫(self, 紀錄: list[dict]):
        self.存.寫("學習紀錄.json", {"更新時間": 現在(), "紀錄": 紀錄})
        (self.根 / "學習紀錄.md").write_text(self.轉文字(紀錄), encoding="utf-8")

    def 新增(self, **kw) -> str:
        紀錄 = self.全部()
        編號 = f"L{len(紀錄) + 1:03d}"
        紀錄.append({"編號": 編號, "時間": 現在(), "結果": "待改", **kw})
        self._寫(紀錄)
        return 編號

    def 更新(self, 編號: str, **kw):
        紀錄 = self.全部()
        for r in 紀錄:
            if r["編號"] == 編號:
                r.update(kw)
        self._寫(紀錄)

    @staticmethod
    def 轉文字(紀錄: list[dict]) -> str:
        L = ["# 分鏡修改學習紀錄", "",
             "老闆在「分鏡確認」選「要修改」的每一次都記在這裡。**Dot 寫新提示詞前先讀一遍，避免同樣的問題再發生。**",
             "「心得」由 Dot 改完後補上（`交接流程.py 記心得 --編號 Lxxx --心得 \"...\"`）。", ""]
        for r in reversed(紀錄):
            L += [f"## {r['編號']}｜{r.get('專案')} {r.get('鏡號')}（第 {r.get('次數', 1)} 次修改）｜{r.get('結果')}",
                  f"- 時間：{r.get('時間')}　決定人：{r.get('決定人') or '-'}",
                  f"- 老闆意見：{r.get('意見') or '（沒有寫意見，請 Dot 先問清楚）'}",
                  f"- 原提示詞：\n\n```\n{r.get('原提示詞') or ''}\n```"]
            if r.get("修改後提示詞"):
                L.append(f"- 修改後提示詞（{r.get('修改時間')}）：\n\n```\n{r['修改後提示詞']}\n```")
            if r.get("心得"):
                L.append(f"- 心得（下次避免）：{r['心得']}")
            L.append("")
        return "\n".join(L) + "\n"


def 算階段(st: dict) -> tuple[str, str]:
    """每鏡都要老闆「分鏡確認」沒問題，才會進「待剪輯」。"""
    鏡 = st.get("鏡頭", [])
    狀 = [s["狀態"] for s in 鏡]
    if st.get("成片路徑"):
        return "成片完成", "Dot 把成片交給俊錡看；對外發布要另外同意"
    if 狀 and all(x == "已確認" for x in 狀):
        return "待剪輯", "分鏡全部確認沒問題，n8n 下一次執行會剪輯"
    卡 = [s for s in 鏡 if s["狀態"] in 要處理]
    if 卡:
        return "需處理", "Dot 處理：" + "；".join(f"{s['鏡號']} {s['狀態']}：{s.get('錯誤') or ''}" for s in 卡) + \
            "（送件不明只能查原任務，禁止重送）"
    if any(x in 送出後 for x in 狀):
        return "生成中", "n8n 下一次執行會再查任務"
    改 = [s for s in 鏡 if s["狀態"] == "要修改"]
    if 改:
        return "待修改", "Dot 先讀 學習紀錄.md，再依俊錡意見改提示詞（版本+1，放回同一資料夾），n8n 重跑組包後再送同意：" + \
            "；".join(f"{s['鏡號']}「{s.get('修改意見') or '沒寫意見，先問俊錡'}」" + ("（內容還沒改）" if s.get("錯誤") else "")
                     for s in 改)
    if any(x == "待核准" for x in 狀):
        return "待送FUN", f"等俊錡在「待送FUN」同意（{st.get('費用說明')}）"
    if any(x in ("待確認", "已下載") for x in 狀):
        return "待確認分鏡", "等俊錡在 App「分鏡確認」看影片和提示詞：" + "、".join(
            s["鏡號"] for s in 鏡 if s["狀態"] in ("待確認", "已下載")) + "（也可以跟 Dot 說）"
    return "生成中", "n8n 下一次執行會再查任務"


# ───────────── 1. 組包 ─────────────
def 組包(根: Path, 匯率=None, app=None) -> list[dict]:
    庫, 結果, app = 狀態庫(根), [], app or 無App()
    for 夾 in sorted(p for p in (Path(根) / "收件匣").glob("*") if (p / "送件清單.json").is_file()):
        夾 = 夾.resolve()
        try:
            清單 = json.loads((夾 / "送件清單.json").read_text(encoding="utf-8"))
            專案 = str(清單.get("專案") or "")
        except (json.JSONDecodeError, UnicodeDecodeError) as ex:
            結果.append({"資料夾": 夾.name, "結果": f"送件清單讀不到：{ex}"})
            continue
        if not 編號格式.match(專案):
            結果.append({"資料夾": 夾.name, "結果": f"專案編號不合格（只能英數、- 和 _）：{專案!r}"})
            continue
        try:
            with 庫.鎖(專案):
                結果.append(_組一案(庫, 夾, 專案, 匯率, app))
        except RuntimeError as ex:
            結果.append({"專案": 專案, "結果": str(ex)})
    庫.寫總覽()
    return 結果


def _組一案(庫: 狀態庫, 夾: Path, 專案: str, 匯率, app) -> dict:
    st = 庫.讀(專案)
    if st and Path(st["交接資料夾"]) != 夾:
        包 = 審核包.build(夾, 匯率, 寫檔=False)
        if 包["審核版本雜湊"] == st.get("審核版本雜湊"):
            return {"專案": 專案, "結果": f"重複投件：同一案已在 {Path(st['交接資料夾']).name}，沿用原案，不重建"}
        警 = f"{現在()} 另一個資料夾 {夾.name} 用了同一個專案編號但內容不同，已忽略；請 Dot 改編號或撤回"
        if 警 not in st.setdefault("警示", []):
            st["警示"].append(警)
            庫.寫(st)
        return {"專案": 專案, "結果": "編號衝突，已忽略新資料夾"}
    包 = 審核包.build(夾, 匯率, 寫檔=True)
    if st and st.get("審核版本雜湊") == 包["審核版本雜湊"] and st.get("階段") != "不可送":
        app.準備審核(庫, st, 包)  # 上次中斷、App 還沒建好時補做（已建好就不重複）
        return {"專案": 專案, "結果": f"接續：已在「{st['階段']}」，不重建"}
    新 = {"專案": 專案, "交接資料夾": str(夾), "建立時間": (st or {}).get("建立時間") or 現在(),
          "版本": 包["版本"], "審核版本雜湊": 包["審核版本雜湊"], "比例": 包["比例"], "片長秒數": 包["片長秒數"],
          "費用說明": 包["費用"]["說明"], "審核包": str(夾 / "審核包.md"),
          "錯誤": [a for a in 包["異常清單"] if a["結果"] == "擋"],
          "提醒": [a for a in 包["異常清單"] if a["結果"] != "擋"],
          "鏡頭": [{"鏡號": s["鏡號"], "鏡雜湊": s.get("鏡雜湊"), "狀態": "待核准", "任務": None, "錯誤": None,
                    "更新時間": 現在()} for s in 包["鏡頭"]],
          "歷史": (st or {}).get("歷史", []), "警示": (st or {}).get("警示", []),
          **{k: v for k, v in (st or {}).items() if k.startswith("App")}}
    if st and st.get("審核版本雜湊") and st["審核版本雜湊"] != 包["審核版本雜湊"]:
        新["歷史"].append({"時間": 現在(), "說明": "交接資料改版，舊版同意失效、要重新同意",
                           "舊雜湊": st["審核版本雜湊"], "舊逐鏡": {s["鏡號"]: s["狀態"] for s in st.get("鏡頭", [])}})
    if st and 包["狀態"] == "可送":
        _沿用(庫, st, 新, 包)
    要送秒 = sum(p["秒數"] for s, p in zip(新["鏡頭"], 包["鏡頭"]) if s["狀態"] == "待核准")
    新["費用說明"] = 審核包.算費用(要送秒, 匯率)["說明"] + ("" if 要送秒 == 包["片長秒數"] else "（只算這次要送的鏡）")
    新["要送鏡號"] = [s["鏡號"] for s in 新["鏡頭"] if s["狀態"] == "待核准"]
    if 包["狀態"] != "可送":
        新["階段"], 新["下一步"] = "不可送", "Dot 補件或修正後，n8n 重跑組包：" + "；".join(
            f"{a['鏡號']} {a['說明']}" for a in 新["錯誤"])
    else:
        新["階段"], 新["下一步"] = 算階段(新)
    庫.寫(新)
    app.準備審核(庫, 新, 包)
    return {"專案": 專案, "結果": 新["階段"], "審核版本雜湊": 新["審核版本雜湊"][:12]}


def _沿用(庫: 狀態庫, 舊: dict, 新: dict, 包: dict):
    """改版時：鏡雜湊沒變的鏡沿用原本的影片和確認結果（不重送）；被要求修改的鏡，內容有改才重送。"""
    舊鏡 = {s["鏡號"]: s for s in 舊.get("鏡頭", [])}
    學 = 學習紀錄(庫.根.parent)
    for s, p in zip(新["鏡頭"], 包["鏡頭"]):
        o = 舊鏡.get(s["鏡號"])
        if not o:
            continue
        s["修改次數"] = o.get("修改次數", 0)
        for k in ("學習編號", "修改意見"):
            if o.get(k):
                s[k] = o[k]
        if o.get("鏡雜湊") and o["鏡雜湊"] == s["鏡雜湊"] and o["狀態"] in 改版沿用:
            s.update({k: v for k, v in o.items() if k not in ("鏡雜湊",)})
            if o["狀態"] == "要修改":
                s["錯誤"] = "老闆要求修改，但這一鏡的提示詞和素材都沒變"
            continue
        if o["狀態"] == "要修改" and o.get("學習編號"):
            學.更新(o["學習編號"], 修改後提示詞=審核包.內文(Path(包["交接資料夾"]) / p["提示詞檔"]),
                   修改時間=現在(), 新版本=包["版本"], 結果="已改，待重新確認")


# ───────────── 2. 送件（只送俊錡同意的那一版，每鏡一次） ─────────────
def 送件(根: Path, 服務=None, 來源=None, app=None) -> list[dict]:
    庫 = 狀態庫(根)
    服務 = 服務 or 模擬服務(根)
    來源 = 來源 or 閘.MockEventSource(Path(根) / "假事件.json")
    app = app or 無App()
    本 = 閘.帳本(Path(根) / "帳本")
    結果 = []
    for st in 庫.全部():
        if st.get("階段") not in ("待送FUN", "生成中", "需處理"):
            continue
        if not any(s["狀態"] == "待核准" for s in st["鏡頭"]):
            continue
        專案 = st["專案"]
        try:
            with 庫.鎖(專案):
                st = 庫.讀(專案)
                包 = 審核包.build(st["交接資料夾"], 寫檔=False)
                if 包["審核版本雜湊"] != st["審核版本雜湊"]:
                    st["下一步"] = "交接資料在組包後被改過，n8n 會在下次組包重算，舊的同意不能用"
                    庫.寫(st)
                    結果.append({"專案": 專案, "結果": "資料被改過，不送"})
                    continue
                同意們 = [e for e in 來源.找(專案) if e.get("類型") == "待送FUN" and e.get("決定") == 閘.同意]
                對版 = [e for e in 同意們 if e.get("審核版本雜湊") == st["審核版本雜湊"]]
                if not 對版:
                    階段, 下一步 = 算階段(st)
                    if 同意們:
                        下一步 += "（有同意事件，但同意的是舊版本，要重新同意）"
                    if (st.get("階段"), st.get("下一步")) != (階段, 下一步):
                        st["階段"], st["下一步"] = 階段, 下一步
                        庫.寫(st)
                    結果.append({"專案": 專案, "結果": "還沒同意，不送"})
                    continue
                事件 = 對版[-1]["事件"]
                st["同意事件"] = 事件
                舊階段 = st.get("階段")
                已送 = False
                for s in st["鏡頭"]:
                    if s["狀態"] != "待核准":
                        continue
                    舊 = 本.查(專案, st["審核版本雜湊"], s["鏡號"])
                    if 舊:  # 上次放行後中斷：照帳本接續，不再送
                        s.update(狀態="送件不明" if 舊.get("狀態") in ("送出中", "已放行") else 舊["狀態"],
                                 任務=舊.get("任務"), 錯誤="接續：帳本已有紀錄，不重送")
                    else:
                        間隔 = getattr(服務, "送件間隔", 0)
                        if 已送 and 間隔:  # 多鏡一起送時錯開，避免同時檢查網址逾時（2026-12-18 S02 的情況）
                            time.sleep(間隔)
                        已送 = True
                        try:
                            r = 閘.檢查並放行(來源, 事件, st["交接資料夾"], s["鏡號"], 本.根,
                                             送件=lambda 包, 鏡, e=事件: 服務.送件(包, 鏡, 事件=e))
                            s.update(狀態=r["送件狀態"], 任務=r.get("任務"), 送件雜湊=st["審核版本雜湊"], 同意事件=事件,
                                     錯誤="送件逾時，只能查原任務" if r["送件狀態"] == "送件不明" else None)
                        except 閘.拒絕 as ex:
                            s.update(狀態="未放行", 錯誤=str(ex))
                    s["更新時間"] = 現在()
                    st["階段"], st["下一步"] = 算階段(st)
                    庫.寫(st)  # 每鏡寫一次，中斷也能接續
                app.回報(庫, st, 舊階段)
                結果.append({"專案": 專案, "事件": 事件, "逐鏡": {s["鏡號"]: s["狀態"] for s in st["鏡頭"]}})
        except RuntimeError as ex:
            結果.append({"專案": 專案, "結果": str(ex)})
    庫.寫總覽()
    return 結果


# ───────────── 3. 查任務、下載（逾時的只查原任務，絕不重送） ─────────────
def 查任務(根: Path, 服務=None, app=None) -> list[dict]:
    庫, 服務, app = 狀態庫(根), 服務 or 模擬服務(根), app or 無App()
    結果 = []
    for st in 庫.全部():
        if st.get("階段") not in ("生成中", "需處理"):
            continue
        專案 = st["專案"]
        try:
            with 庫.鎖(專案):
                st = 庫.讀(專案)
                舊階段 = st.get("階段")
                for s in st["鏡頭"]:
                    if s["狀態"] == "送件不明":
                        原 = s.get("任務") or 服務.查原任務(專案, s.get("送件雜湊") or st["審核版本雜湊"], s["鏡號"])
                        if not 原:
                            s["錯誤"] = "查不到原任務；禁止重送，請 Dot 人工確認"
                            continue
                        s.update(任務=原, 狀態="已送出", 錯誤="逾時後查回原任務")
                    if s["狀態"] == "生成失敗" and "download_failed" in (s.get("錯誤") or ""):
                        s["狀態"] = "生成中"  # 影片已生成、只是下載中斷：重抓好就接回來，不重新生成
                    if s["狀態"] not in 送出後:
                        continue
                    t = 服務.查(s["任務"])
                    if t["狀態"] == "完成":
                        目的 = 庫.根 / 專案 / "成品" / (s["鏡號"] + ".mp4")
                        目的.parent.mkdir(parents=True, exist_ok=True)
                        if 目的.exists() and s.get("修改次數"):  # 被要求修改的舊版留著對照
                            os.replace(目的, 目的.with_name(f"{s['鏡號']}_改前第{s['修改次數']}次.mp4"))
                        shutil.copyfile(t["影片"], 目的)
                        s.update(狀態="待確認", 影片=str(目的), 確認事件=None, 錯誤=None)
                    elif t["狀態"] == "下載失敗":
                        s.update(狀態="生成失敗", 錯誤=f"任務 {s['任務']}：download_failed：影片已生成，下載中斷；"
                                 "用工作台「重試失敗下載（不重做）」重抓，下一次執行會自動接回（不重新生成）")
                    elif t["狀態"] in ("失敗", "查無任務"):
                        s.update(狀態="生成失敗", 錯誤=f"任務 {s['任務']}：{t.get('說明') or t['狀態']}（不自動重送）")
                    else:
                        s["狀態"] = "生成中"
                    s["更新時間"] = 現在()
                st["階段"], st["下一步"] = 算階段(st)
                庫.寫(st)
                app.回報(庫, st, 舊階段)
                結果.append({"專案": 專案, "階段": st["階段"], "逐鏡": {s["鏡號"]: s["狀態"] for s in st["鏡頭"]}})
        except RuntimeError as ex:
            結果.append({"專案": 專案, "結果": str(ex)})
    庫.寫總覽()
    return 結果


# ───────────── 3b. 分鏡確認（每鏡生成完先給俊錡看影片＋提示詞；全部沒問題才剪輯） ─────────────
def 確認(根: Path, 來源=None, app=None) -> list[dict]:
    庫 = 狀態庫(根)
    來源 = 來源 or 閘.MockEventSource(Path(根) / "假事件.json")
    app = app or 無App()
    學 = 學習紀錄(根)
    結果 = []
    for st in 庫.全部():
        if not any(s["狀態"] in ("待確認", "已下載") for s in st.get("鏡頭", [])) or st.get("成片路徑"):
            continue
        專案 = st["專案"]
        try:
            with 庫.鎖(專案):
                st = 庫.讀(專案)
                舊階段 = st.get("階段")
                包 = json.loads((Path(st["交接資料夾"]) / "審核包.json").read_text(encoding="utf-8"))
                包鏡 = {p["鏡號"]: p for p in 包["鏡頭"]}
                事件們 = [e for e in 來源.找(專案) if e.get("類型") == "分鏡確認"]
                for s in st["鏡頭"]:
                    if s["狀態"] == "已下載":   # 舊版狀態檔：當成待確認
                        s["狀態"] = "待確認"
                    if s["狀態"] != "待確認":
                        continue
                    if not s.get("確認事件"):
                        s["確認事件"] = app.送分鏡確認(庫, st, s, 包)
                        s["更新時間"] = 現在()
                        庫.寫(st)
                    決 = [e for e in 事件們 if e.get("鏡號") == s["鏡號"] and e.get("任務") == s.get("任務")
                         and e.get("決定") in (沒問題, 要修改)]
                    if not 決:
                        continue
                    e = 決[-1]
                    s.update(確認決定=e["決定"], 確認人=e.get("決定人"), 確認時間=e.get("決定時間") or 現在(), 更新時間=現在())
                    if e["決定"] == 沒問題:
                        s["狀態"] = "已確認"
                        if s.get("學習編號"):
                            學.更新(s["學習編號"], 結果="改後通過", 通過時間=現在())
                    else:
                        s["修改次數"] = s.get("修改次數", 0) + 1
                        s.update(狀態=要修改, 修改意見=(e.get("備註") or "").strip())
                        if s.get("學習編號"):
                            學.更新(s["學習編號"], 結果="改後仍要修改")
                        p = 包鏡[s["鏡號"]]
                        s["學習編號"] = 學.新增(
                            專案=專案, 標題=包.get("標題"), 鏡號=s["鏡號"], 次數=s["修改次數"], 版本=包["版本"],
                            原提示詞=審核包.內文(Path(st["交接資料夾"]) / p["提示詞檔"]),
                            圖片=[f"{x['檔']}（{x['用途']}）" for x in p["圖片"]], 影片=s.get("影片"),
                            意見=s["修改意見"], 決定人=e.get("決定人"))
                st["階段"], st["下一步"] = 算階段(st)
                庫.寫(st)
                app.回報(庫, st, 舊階段)
                結果.append({"專案": 專案, "階段": st["階段"], "逐鏡": {s["鏡號"]: s["狀態"] for s in st["鏡頭"]}})
        except RuntimeError as ex:
            結果.append({"專案": 專案, "結果": str(ex)})
    庫.寫總覽()
    return 結果


def 記心得(根: Path, 編號: str, 心得: str) -> dict:
    學 = 學習紀錄(根)
    if not any(r["編號"] == 編號 for r in 學.全部()):
        raise SystemExit(f"沒有 {編號} 這筆學習紀錄")
    學.更新(編號, 心得=心得.strip())
    return {"編號": 編號, "心得": 心得.strip()}


# ───────────── 4. 剪輯交接（這一版用 ffmpeg 直接接起來當模擬剪輯） ─────────────
def 剪輯(根: Path, app=None) -> list[dict]:
    庫, app = 狀態庫(根), app or 無App()
    結果 = []
    for st in 庫.全部():
        if st.get("階段") != "待剪輯":
            continue
        專案 = st["專案"]
        try:
            with 庫.鎖(專案):
                st = 庫.讀(專案)
                包 = json.loads((Path(st["交接資料夾"]) / "審核包.json").read_text(encoding="utf-8"))
                夾 = 庫.根 / 專案
                交接 = {"專案": 專案, "比例": st["比例"], "片長秒數": st["片長秒數"], "鏡頭": []}
                for s, p in zip(st["鏡頭"], 包["鏡頭"]):
                    交接["鏡頭"].append({
                        "鏡號": s["鏡號"], "影片": s["影片"], "秒數": p["秒數"], "台詞": p.get("台詞", []),
                        "只剪輯的聲音": [dict(x, 路徑=str(Path(st["交接資料夾"]) / x["檔"]))
                                        for x in p.get("聲音", []) if not x.get("送生成", True)]})
                (夾 / "剪輯交接.json").write_text(json.dumps(交接, ensure_ascii=False, indent=2), encoding="utf-8")
                清單 = 夾 / "接片清單.txt"
                清單.write_text("".join(f"file '{Path(s['影片']).as_posix()}'\n" for s in st["鏡頭"]), encoding="utf-8")
                成片 = 夾 / "成片" / (f"{專案}_成片_模擬.mp4" if isinstance(app, 無App) else f"{專案}_成片.mp4")
                成片.parent.mkdir(exist_ok=True)
                ff = 找ffmpeg()
                r = subprocess.run([ff or "ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
                                    "-i", str(清單), "-c", "copy", str(成片)], capture_output=True, text=True) if ff else None
                if not r or r.returncode:
                    st["錯誤"].append({"鏡號": "-", "項目": "剪輯", "結果": "擋",
                                       "說明": "模擬剪輯失敗：" + ((r.stderr[-300:] if r else "找不到 ffmpeg"))})
                    st["階段"], st["下一步"] = "需處理", "Dot 確認剪輯錯誤"
                else:
                    st.update(成片路徑=str(成片), 剪輯交接=str(夾 / "剪輯交接.json"))
                    st["階段"], st["下一步"] = 算階段(st)
                庫.寫(st)
                app.回報(庫, st, "待剪輯")
                結果.append({"專案": 專案, "階段": st["階段"], "成片": st.get("成片路徑")})
        except RuntimeError as ex:
            結果.append({"專案": 專案, "結果": str(ex)})
    庫.寫總覽()
    return 結果


def 總覽(根: Path) -> dict:
    return 狀態庫(根).寫總覽()


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="交接流程（隔離測試版，只用模擬服務）")
    ap.add_argument("步驟", choices=["組包", "送件", "查任務", "確認", "剪輯", "總覽", "記心得"])
    ap.add_argument("--根", required=True)
    ap.add_argument("--匯率", type=float)
    ap.add_argument("--編號", help="記心得用：學習紀錄編號，例如 L001")
    ap.add_argument("--心得", help="記心得用：這次學到什麼、下次怎麼避免")
    ap.add_argument("--正式", action="store_true",
                    help="改用正式接線（App 事件＋經 n8n 送 FUN）；只在俊錡同意的正式流程使用")
    a = ap.parse_args()
    根 = Path(a.根)
    服務 = 來源 = app = None
    if a.正式:
        import importlib
        正式 = importlib.import_module("正式接線")
        服務, 來源, app = 正式.FUN服務(根), 正式.App事件來源(), 正式.App()
    r = {"組包": lambda: 組包(根, a.匯率, app), "送件": lambda: 送件(根, 服務, 來源, app),
         # 查任務之後順便處理分鏡確認（n8n 流程不用多一步）
         "查任務": lambda: {"查任務": 查任務(根, 服務, app), "分鏡確認": 確認(根, 來源, app)},
         "確認": lambda: 確認(根, 來源, app), "剪輯": lambda: 剪輯(根, app), "總覽": lambda: 總覽(根),
         "記心得": lambda: 記心得(根, a.編號 or "", a.心得 or "")}[a.步驟]()
    print(json.dumps({"步驟": a.步驟, "結果": r}, ensure_ascii=False, indent=1))
