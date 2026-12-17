"""送件閘門（隔離測試版）：只有「可信的 App 事件」同意了「這一版審核包」，才放行某一鏡送件。

放行條件（全部要符合）：
1. 事件從可信的事件來源查得到（不信使用者填的內容、也不信 manifest 的 approved: true）。
2. 事件類型是「待送FUN」、決定是「同意送FUN」。
3. 事件的專案＝審核包的專案；事件的審核版本雜湊＝「現在重新計算」的審核包雜湊
   （素材、規格、費用任何一項改過，雜湊就不同，要重新審核）。
4. 審核包狀態是「可送」，鏡號在審核包裡、也在事件同意的鏡號清單裡。
5. 防重：先原子鎖「專案＋版本雜湊＋鏡號」，再原子鎖「同意事件＋鏡號」（os.O_EXCL）。
   同一鏡不管同時來幾次只放行一次；不同鏡各自放行。
6. 已有紀錄（含「送件不明」）一律不重送，只能用原任務編號查詢。

這一版只有假事件來源（MockEventSource）和假送件（假送件函式），
程式裡沒有任何通往 FUN／ToAPIs／n8n webhook 的路徑。正式接線要另外經俊錡同意。

用法（dry run）：
python 送件閘門.py --事件檔 假事件.json --事件 E1 --資料夾 <交接資料夾> --鏡號 S01 --帳本 <帳本資料夾> [--假送件 成功|逾時]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import 審核包  # noqa: E402

同意 = "同意送FUN"
不明狀態 = {"送件不明", "submission_unknown", "polling_stopped", "needs_attention"}


class 拒絕(Exception):
    pass


class MockEventSource:
    """假的 App 事件來源：讀 JSON 檔 {事件編號: {...}}。正式版改成從 App／D1 讀，介面一樣用 get()。"""

    def __init__(self, 檔: str | Path):
        self.檔 = Path(檔)

    def get(self, 事件編號: str) -> dict | None:
        資料 = json.loads(self.檔.read_text(encoding="utf-8"))
        e = 資料.get(str(事件編號))
        return dict(e, 事件=str(事件編號)) if e else None

    def 找(self, 專案: str) -> list[dict]:
        """列出某專案的所有事件（交接流程用來找「同意送FUN」事件；放行前仍會用 get() 重新核對）。"""
        if not self.檔.is_file():
            return []
        資料 = json.loads(self.檔.read_text(encoding="utf-8"))
        return [dict(e, 事件=k) for k, e in 資料.items() if e.get("專案") == 專案]


class 帳本:
    def __init__(self, 資料夾: str | Path):
        self.根 = Path(資料夾)
        self.根.mkdir(parents=True, exist_ok=True)

    @staticmethod
    def _名(*部分: str) -> str:
        return hashlib.sha256("|".join(部分).encode("utf-8")).hexdigest()[:32] + ".json"

    def _鎖(self, 名: str, 內容: dict) -> bool:
        try:
            fd = os.open(self.根 / 名, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            return False
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(內容, f, ensure_ascii=False)
        return True

    # Windows 上別的程序正在讀檔時，取代檔案會被拒（WinError 5），所以讀寫都稍等重試。
    def 讀(self, 名: str) -> dict:
        for _ in range(100):
            try:
                return json.loads((self.根 / 名).read_text(encoding="utf-8"))
            except (FileNotFoundError, json.JSONDecodeError):
                return {}
            except PermissionError:
                time.sleep(0.02)
        return {}

    def 寫(self, 名: str, 內容: dict):
        暫 = self.根 / (名 + f".{os.getpid()}.{threading.get_ident()}.tmp")
        暫.write_text(json.dumps(內容, ensure_ascii=False), encoding="utf-8")
        for i in range(250):
            try:
                os.replace(暫, self.根 / 名)
                return
            except PermissionError:
                if i == 249:
                    raise
                time.sleep(0.02)

    def 查(self, 專案: str, 版本雜湊: str, 鏡號: str) -> dict:
        """查某版某鏡有沒有放行／送件紀錄（給交接流程接續用，不會放行）。"""
        return self.讀(self._名("鏡", 專案, 版本雜湊, 鏡號))

    def 佔用(self, 專案: str, 版本雜湊: str, 事件: str, 鏡號: str) -> str:
        鏡鍵 = self._名("鏡", 專案, 版本雜湊, 鏡號)
        紀錄 = {"專案": 專案, "審核版本雜湊": 版本雜湊, "事件": 事件, "鏡號": 鏡號,
                "狀態": "已放行", "時間": time.strftime("%Y-%m-%d %H:%M:%S")}
        if not self._鎖(鏡鍵, 紀錄):
            舊 = self.讀(鏡鍵)
            if 舊.get("狀態") in 不明狀態:
                raise 拒絕(f"{鏡號} 送件狀態不明，禁止重送；只能查原任務 {舊.get('任務') or '（無編號）'}")
            raise 拒絕(f"{鏡號} 這一版已經放行過（事件 {舊.get('事件')}，狀態 {舊.get('狀態')}），不再送")
        if not self._鎖(self._名("事件", 事件, 鏡號), 紀錄):
            raise 拒絕(f"同意事件 {事件} 的 {鏡號} 已經用過")
        return 鏡鍵


def 檢查並放行(事件來源, 事件編號: str, 資料夾: str | Path, 鏡號: str, 帳本資料夾: str | Path, 送件=None) -> dict:
    e = 事件來源.get(事件編號)
    if not e:
        raise 拒絕(f"可信來源查不到事件 {事件編號}")
    if e.get("類型") != "待送FUN":
        raise 拒絕(f"事件 {事件編號} 不是「待送FUN」審核事件")
    if e.get("決定") != 同意:
        raise 拒絕(f"事件 {事件編號} 沒有同意送 FUN（目前：{e.get('決定') or '未決定'}）")
    包 = 審核包.build(資料夾, 寫檔=False)
    if 包.get("狀態") != "可送":
        raise 拒絕("審核包目前不可送：" + "；".join(a["說明"] for a in 包.get("異常清單", [])))
    if e.get("專案") != 包.get("專案"):
        raise 拒絕(f"專案不符：事件是 {e.get('專案')}，審核包是 {包.get('專案')}")
    if e.get("審核版本雜湊") != 包["審核版本雜湊"]:
        raise 拒絕("審核包內容和老闆同意的版本不同（素材、規格或費用有變），要重新審核")
    if 鏡號 not in {s["鏡號"] for s in 包["鏡頭"]}:
        raise 拒絕(f"審核包裡沒有 {鏡號}")
    if 鏡號 not in (e.get("鏡號清單") or []):
        raise 拒絕(f"事件 {事件編號} 沒有同意 {鏡號}")

    本 = 帳本(帳本資料夾)
    鏡鍵 = 本.佔用(包["專案"], 包["審核版本雜湊"], str(事件編號), 鏡號)
    結果 = {"放行": True, "事件": str(事件編號), "鏡號": 鏡號, "專案": 包["專案"], "審核版本雜湊": 包["審核版本雜湊"]}
    if 送件 is None:
        return 結果
    紀錄 = 本.讀(鏡鍵)
    紀錄["狀態"] = "送出中"
    本.寫(鏡鍵, 紀錄)
    try:
        r = 送件(包, 鏡號)
        紀錄.update(狀態="已送出", 任務=r.get("任務"))
    except TimeoutError:
        紀錄.update(狀態="送件不明", 任務=None)
    except Exception as ex:  # 送出失敗也不自動重送，交給 Dot／俊錡判斷
        紀錄.update(狀態="失敗", 錯誤=str(ex))
    本.寫(鏡鍵, 紀錄)
    結果["送件狀態"] = 紀錄["狀態"]
    結果["任務"] = 紀錄.get("任務")
    return 結果


def 假送件(模式: str = "成功"):
    def f(包: dict, 鏡號: str) -> dict:
        if 模式 == "逾時":
            raise TimeoutError("假送件逾時")
        return {"任務": "mock-" + hashlib.sha256((包["審核版本雜湊"] + 鏡號).encode()).hexdigest()[:12]}
    return f


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="送件閘門 dry run（只有假事件、假送件）")
    ap.add_argument("--事件檔", required=True)
    ap.add_argument("--事件", required=True)
    ap.add_argument("--資料夾", required=True)
    ap.add_argument("--鏡號", required=True)
    ap.add_argument("--帳本", required=True)
    ap.add_argument("--假送件", choices=["成功", "逾時"])
    a = ap.parse_args()
    try:
        r = 檢查並放行(MockEventSource(a.事件檔), a.事件, a.資料夾, a.鏡號, a.帳本,
                     假送件(a.假送件) if a.假送件 else None)
        print(json.dumps(r, ensure_ascii=False))
    except 拒絕 as ex:
        print(json.dumps({"放行": False, "原因": str(ex)}, ensure_ascii=False))
        sys.exit(3)
