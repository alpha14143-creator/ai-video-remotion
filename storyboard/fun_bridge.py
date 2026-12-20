r"""分鏡工具 → FUN 收件匣轉送程式。

把「節點式影片製作」網頁排入的送件（fun_cases 的一筆），轉成現有交接流程收得下的收件匣案件：
  收件匣\<送件名稱>\ 01_企劃書.md、02_分鏡.md、Sxx_提示詞.txt、Sxx_首幀.png、角色／場景／道具參考圖、Sxx 聲音檔、送件清單.json

只下載圖片、複製聲音檔、寫檔；不呼叫 FUN、不執行 n8n、不花錢。送 FUN 仍走原本的「待送FUN → 俊錡同意」。

用法：
  python -X utf8 fun_bridge.py <送件.json> --根 C:\\xmoto-queue\\交接\\正式 --送件人 <App 登入帳號>
  [--審核包 C:\\xmoto-queue\\交接測試\\審核包.py]   轉好後用現有審核程式檢查（不寫檔）
送件.json 是網頁 fun_cases 文件的內容，另加 "id" 欄位。
聲音：鏡頭的 sounds 會優先從電腦「資產庫」複製原檔（pc 欄位），找不到才用網址下載。
"""
from __future__ import annotations

import argparse
import datetime as dt
import importlib.util
import json
import re
import shutil
import sys
import urllib.request
from pathlib import Path

模型 = "doubao-seedance-2-0-mini-260615"
允許比例 = {"16:9", "9:16", "1:1", "4:3", "3:4"}
版本 = "v1"
資產庫 = Path(r"C:\Users\User\Desktop\自動化製作影片\資產庫")
聲音用途 = {"對白", "音效", "配樂"}


def 安全名(s: str, 長: int = 40) -> str:
    s = re.sub(r'[\\/:*?"<>|\r\n\t]', "", str(s or "")).strip().strip(".")
    return s[:長] or "未命名"


def 下載(url: str, 到: Path) -> Path:
    if not str(url).startswith("https://"):
        raise ValueError(f"只收 https 圖片網址：{url}")
    req = urllib.request.Request(url, headers={"User-Agent": "storyboard-bridge/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        ext = ".png"
    elif data[:3] == b"\xff\xd8\xff":
        ext = ".jpg"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ext = ".webp"
    else:
        raise ValueError(f"下載到的不是圖片（可能網址過期或沒有權限）：{url}")
    p = 到.with_suffix(ext)
    p.write_bytes(data)
    return p


def 取聲音(x: dict, 到: Path) -> Path:
    """先從資產庫複製原檔；沒有才下載網址（網址上的 wav 也叫 .mp3，所以看檔頭決定副檔名）。"""
    rel = str(x.get("pc") or "")
    if rel:
        src = (資產庫 / rel).resolve()
        if 資產庫.resolve() in src.parents and src.is_file():
            p = 到.with_suffix(src.suffix.lower())
            shutil.copyfile(src, p)
            return p
    url = str(x.get("url") or "")
    if not url.startswith("https://"):
        raise ValueError(f"聲音「{x.get('label')}」找不到原檔也沒有網址")
    req = urllib.request.Request(url, headers={"User-Agent": "storyboard-bridge/1.0"})
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        ext = ".wav"
    elif data[:3] == b"ID3" or data[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2"):
        ext = ".mp3"
    else:
        raise ValueError(f"下載到的不是聲音檔：{x.get('label')}")
    p = 到.with_suffix(ext)
    p.write_bytes(data)
    return p


def 轉換(送件: dict, 根: Path, 送件人: str) -> dict:
    標題 = 安全名(送件.get("title"))
    比例 = 送件.get("ratio")
    if 比例 not in 允許比例:
        raise ValueError(f"比例不支援：{比例}")
    鏡頭們 = 送件.get("shots") or []
    if not 鏡頭們:
        raise ValueError("送件沒有鏡頭")
    收件匣 = 根 / "收件匣"
    目標 = 收件匣 / 標題
    if 目標.exists():
        raise FileExistsError(f"收件匣已經有同名案件，不覆蓋：{目標}")
    暫存 = 收件匣 / f".{標題}.轉送中"
    if 暫存.exists():
        shutil.rmtree(暫存)
    暫存.mkdir(parents=True)
    try:
        案號 = "sb-" + dt.date.today().strftime("%Y%m%d") + "-" + re.sub(r"[^0-9A-Za-z]", "", str(送件.get("id") or ""))[:6].lower()
        參考檔: dict[str, str] = {}   # 參考圖網址 → 檔名（多鏡共用同一張只下載一次）
        清單鏡頭, 分鏡列 = [], []
        for s in 鏡頭們:
            鏡 = str(s["no"])
            if not re.fullmatch(r"S\d{2}", 鏡):
                raise ValueError(f"鏡號格式不對：{鏡}")
            秒 = int(s.get("seconds") or 0)
            if not 4 <= 秒 <= 15:
                raise ValueError(f"{鏡} 秒數要 4～15 秒，現在是 {秒}")
            首用 = "細節" if (s["frame"].get("use") == "細節") else "首幀"
            首幀 = 下載(s["frame"]["url"], 暫存 / f"{鏡}_{首用}")
            圖片 = [{"檔": 首幀.name, "用途": 首用}]
            for r in (s.get("refs") or [])[:8]:
                u = r.get("url")
                if not u:
                    continue
                用途 = {"scene": "場景", "prop": "參考"}.get(r.get("role"), "角色")  # 道具圖交給審核包時算「參考」
                if u not in 參考檔:
                    參考檔[u] = 下載(u, 暫存 / f"{用途}_{安全名(r.get('label'), 20)}_{len(參考檔) + 1}").name
                圖片.append({"檔": 參考檔[u], "用途": 用途})
            聲音 = []
            for n, x in enumerate((s.get("sounds") or [])[:6], 1):
                用 = x.get("use") if x.get("use") in 聲音用途 else "配樂"
                f = 取聲音(x, 暫存 / f"{鏡}_{用}{n}_{安全名(x.get('label'), 20)}")
                聲音.append({"檔": f.name, "用途": 用, "送生成": bool(x.get("gen"))})
            提示詞檔 = f"{鏡}_提示詞.txt"
            (暫存 / 提示詞檔).write_text(f"版本：{版本}\n{s['prompt'].strip()}\n", encoding="utf-8")
            台詞 = [{"說話人": d.get("說話人") or "未指定", "內容": d.get("內容") or ""} for d in (s.get("dialog") or []) if d.get("內容")]
            清單鏡頭.append({"鏡號": 鏡, "秒數": 秒, "提示詞": 提示詞檔, "圖片": 圖片, "台詞": 台詞, "聲音": 聲音})
            畫面 = re.sub(r"\s+", " ", s.get("motion") or "").replace("|", "／")
            分鏡列.append(f"| {鏡} | {秒} | {畫面} | {首幀.name} | {'、'.join(x['檔'] for x in 圖片[1:]) or '無'} | {'；'.join(d['說話人'] + '：' + d['內容'] for d in 台詞) or '無'} | {'、'.join(x['檔'] + '（' + x['用途'] + '／' + ('送生成' if x['送生成'] else '只剪輯') + '）' for x in 聲音) or '無'} |")
        總秒 = sum(x["秒數"] for x in 清單鏡頭)
        (暫存 / "01_企劃書.md").write_text(
            f"版本：{版本}\n# 企劃：{標題}\n"
            f"- 來源：節點式影片製作網頁（送件 {送件.get('id', '')}），定版分鏡圖當首幀。\n"
            f"- 長度：{len(清單鏡頭)} 鏡共 {總秒} 秒，{比例}。\n"
            f"- 鏡頭：{'、'.join(str(s.get('no')) + ' ' + str(s.get('name')) for s in 鏡頭們)}\n"
            f"- 聲音：{'有附聲音檔（見分鏡表；送生成的會一起送 FUN，只剪輯的留給剪輯）' if any(x['聲音'] for x in 清單鏡頭) else '不送聲音檔'}；字幕在剪輯加入。\n", encoding="utf-8")
        (暫存 / "02_分鏡.md").write_text(
            f"版本：{版本}\n# 分鏡\n| 鏡號 | 秒數 | 畫面 | 首幀／細節圖 | 角色／場景／道具參考 | 台詞 | 聲音 |\n|---|---|---|---|---|---|---|\n" + "\n".join(分鏡列) + "\n",
            encoding="utf-8")
        清單 = {"專案": 案號, "標題": 標題, "送件人": 送件人, "版本": 版本, "系列": "小玥小則", "比例": 比例, "模型": 模型,
              "企劃": "01_企劃書.md", "分鏡": "02_分鏡.md", "鏡頭": 清單鏡頭,
              "來源": {"網頁送件": 送件.get("id"), "轉送時間": dt.datetime.now().isoformat(timespec="seconds")}}
        (暫存 / "送件清單.json").write_text(json.dumps(清單, ensure_ascii=False, indent=2), encoding="utf-8")
        暫存.rename(目標)
    except BaseException:
        shutil.rmtree(暫存, ignore_errors=True)
        raise
    return {"結果": "已入收件匣", "資料夾": str(目標), "專案": 案號, "鏡數": len(清單鏡頭), "總秒數": 總秒}


def 檢查(審核包路徑: str, 資料夾: str) -> dict:
    spec = importlib.util.spec_from_file_location("審核包", 審核包路徑)
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    r = m.build(資料夾, 寫檔=False)
    return {"狀態": r.get("狀態"), "費用": (r.get("費用") or {}).get("說明"), "異常": r.get("異常清單")}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("送件")
    ap.add_argument("--根", required=True)
    ap.add_argument("--送件人", required=True)
    ap.add_argument("--審核包")
    a = ap.parse_args()
    送件 = json.loads(Path(a.送件).read_text(encoding="utf-8"))
    try:
        結果 = 轉換(送件, Path(a.根), a.送件人)
    except Exception as e:  # 失敗就回報，不留半套資料夾
        print(json.dumps({"結果": "失敗", "原因": str(e)}, ensure_ascii=False))
        return 2
    if a.審核包:
        結果["審核"] = 檢查(a.審核包, 結果["資料夾"])
    print(json.dumps(結果, ensure_ascii=False, indent=2))
    return 0 if 結果.get("審核", {}).get("狀態", "可送") != "不可送" else 3


if __name__ == "__main__":
    sys.exit(main())
