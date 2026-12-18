"""審核包：把 Dot 交來的交接資料夾整理成「待送 FUN」審核包，並檢查能不能送。

只讀檔、算雜湊、寫 審核包.json／審核包.md；不呼叫任何生成服務，也不碰 video_bridge／n8n。

交接資料夾裡要有 送件清單.json（路徑都寫相對於資料夾）：
{
  "專案": "dryrun-001", "版本": "v1", "系列": "小玥小則", "比例": "9:16",
  "模型": "doubao-seedance-2-0-mini-260615",
  "企劃": "01_企劃書.md", "分鏡": "02_分鏡.md",
  "鏡頭": [
    {"鏡號": "S01", "秒數": 8, "提示詞": "S01_提示詞.txt",
     "參考素材": ["S01_首幀.png", "角色_小玥.png"], "聲音": ["S01_台詞.wav"]}
  ]
}
第二版可改用「圖片」[{檔, 用途}]、「台詞」[{說話人, 內容}]、「聲音」[{檔, 用途, 送生成}]（見 README.md）。
企劃、分鏡、每鏡提示詞的前 5 行內要有一行「版本：v1」，和清單的版本一致（防混版本）。

用法：python 審核包.py <交接資料夾> [--匯率 4.5] [--不寫檔]
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import wave
from pathlib import Path

模型 = "doubao-seedance-2-0-mini-260615"
每秒人民幣 = 0.26          # FUN 約 ¥0.26／秒（2026-12-14 核對）
預設匯率 = 4.5             # 人民幣→台幣，未提供時標「待確認」
圖片 = {".png", ".jpg", ".jpeg", ".webp"}
聲音 = {".wav", ".mp3", ".m4a"}
比例 = {"16:9", "9:16", "1:1", "4:3", "3:4"}
圖片用途 = {"首幀", "細節", "角色", "場景", "參考"}
聲音用途 = {"對白", "音效", "配樂"}


def 雜湊(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""):
            h.update(b)
    return h.hexdigest()


def 聲音秒數(p: Path) -> float | None:
    if p.suffix.lower() == ".wav":
        try:
            with wave.open(str(p)) as w:
                return w.getnframes() / float(w.getframerate())
        except (wave.Error, EOFError):
            return None
    ff = shutil.which("ffprobe")
    if not ff:
        return None
    r = subprocess.run([ff, "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)],
                       capture_output=True, text=True)
    try:
        return float(r.stdout.strip())
    except ValueError:
        return None


def 讀版本(p: Path) -> str | None:
    for line in p.read_text(encoding="utf-8").splitlines()[:5]:
        s = line.strip().lstrip("#").strip().replace("：", ":")
        if s.startswith("版本:"):
            return s.split(":", 1)[1].strip()
    return None


def 內文(p: Path) -> str:
    行 = [l for l in p.read_text(encoding="utf-8").splitlines()
          if not l.strip().lstrip("#").strip().replace("：", ":").startswith("版本:")]
    return "\n".join(行).strip()


def 算費用(秒: float, 匯率: float | None = None) -> dict:
    率 = 匯率 or 預設匯率
    人民幣 = round(秒 * 每秒人民幣, 2)
    return {"總秒數": 秒, "人民幣": 人民幣, "台幣": round(人民幣 * 率),
            "說明": f"約 NT${round(人民幣 * 率)}（¥{人民幣:.2f}），每鏡送一次、不含重試",
            "匯率": 率, "匯率狀態": "已提供" if 匯率 else "待確認"}


def build(資料夾: str | Path, 匯率: float | None = None, 寫檔: bool = True) -> dict:
    根 = Path(資料夾).resolve()
    異常: list[dict] = []

    def 擋(鏡: str, 項目: str, 說明: str):
        異常.append({"鏡號": 鏡, "項目": 項目, "說明": 說明, "結果": "擋"})

    def 提醒(鏡: str, 項目: str, 說明: str):
        異常.append({"鏡號": 鏡, "項目": 項目, "說明": 說明, "結果": "提醒"})

    def 檔(rel, 鏡: str, 項目: str) -> Path | None:
        if not isinstance(rel, str) or not rel:
            擋(鏡, 項目, "沒有填檔名")
            return None
        p = (根 / rel).resolve()
        if 根 not in p.parents:
            擋(鏡, 項目, f"{rel} 不在交接資料夾裡（不收外部或絕對路徑）")
            return None
        if not p.is_file():
            擋(鏡, 項目, f"缺檔：{rel}")
            return None
        return p

    清單檔 = 根 / "送件清單.json"
    if not 清單檔.is_file():
        return {"狀態": "不可送", "異常清單": [{"鏡號": "-", "項目": "送件清單", "說明": "沒有 送件清單.json", "結果": "擋"}]}
    清單 = json.loads(清單檔.read_text(encoding="utf-8"))
    版本 = str(清單.get("版本") or "")
    if not 版本:
        擋("-", "版本", "送件清單沒有版本")
    if 清單.get("模型") != 模型:
        擋("-", "模型", f"模型必須是 {模型}")
    if 清單.get("比例") not in 比例:
        擋("-", "比例", f"比例不支援：{清單.get('比例')}")
    if not 清單.get("專案"):
        擋("-", "專案", "沒有專案編號")

    用到: dict[str, Path] = {"送件清單.json": 清單檔}
    for 項 in ("企劃", "分鏡"):
        p = 檔(清單.get(項), "-", 項)
        if p:
            用到[p.relative_to(根).as_posix()] = p
            v = 讀版本(p)
            if v != 版本:
                擋("-", 項, f"版本不一致：檔案寫 {v}，清單是 {版本}")

    鏡頭摘要 = []
    總秒 = 0.0
    鏡號們 = set()
    for s in 清單.get("鏡頭") or []:
        鏡 = str(s.get("鏡號") or "?")
        if 鏡 in 鏡號們:
            擋(鏡, "鏡號", "鏡號重複")
        鏡號們.add(鏡)
        秒 = s.get("秒數")
        if not isinstance(秒, (int, float)) or not 4 <= 秒 <= 15:
            擋(鏡, "秒數", f"每鏡要 4～15 秒，目前 {秒}")
        else:
            總秒 += 秒
        p = 檔(s.get("提示詞"), 鏡, "提示詞")
        if p:
            用到[p.relative_to(根).as_posix()] = p
            if 讀版本(p) != 版本:
                擋(鏡, "提示詞", f"版本不一致：檔案寫 {讀版本(p)}，清單是 {版本}")
            if not 內文(p):
                擋(鏡, "提示詞", "提示詞是空的")
        # 圖片：第二版用「圖片」[{檔, 用途}]，第一版用「參考素材」[檔名]（第一張當首幀）
        if "圖片" in s:
            圖們 = [x if isinstance(x, dict) else {"檔": x, "用途": "細節"} for x in (s.get("圖片") or [])]
        else:
            圖們 = [{"檔": rel, "用途": "首幀" if i == 0 else "參考"} for i, rel in enumerate(s.get("參考素材") or [])]
        if not 圖們:
            擋(鏡, "圖片", "至少要 1 張圖（首幀或場景細節圖）")
        if sum(1 for x in 圖們 if x.get("用途") == "首幀") > 1:
            擋(鏡, "圖片", "首幀只能有 1 張")
        for i, x in enumerate(圖們):
            if x.get("用途") not in 圖片用途:
                擋(鏡, "圖片", f"{x.get('檔')} 的用途要是 {'／'.join(sorted(圖片用途))}，目前 {x.get('用途')}")
            if i == 0 and x.get("用途") == "角色":
                擋(鏡, "圖片", "第一張要是首幀或場景／細節圖，不能是角色圖")
            if i > 0 and x.get("用途") == "首幀":
                擋(鏡, "圖片", "首幀要排第一張")
            p = 檔(x.get("檔"), 鏡, "圖片")
            if not p:
                continue
            用到[p.relative_to(根).as_posix()] = p
            if p.suffix.lower() not in 圖片:
                擋(鏡, "圖片", f"{x.get('檔')} 不是圖片" + ("（第一位必須是首幀或場景細節圖）" if i == 0 else ""))
        # 聲音：第一版是檔名清單（一律送生成、當對白）；第二版是 [{檔, 用途, 送生成}]
        聲們 = [x if isinstance(x, dict) else {"檔": x, "用途": "對白", "送生成": True} for x in (s.get("聲音") or [])]
        送聲 = [x for x in 聲們 if x.get("送生成", True)]
        if len(送聲) > 2:
            擋(鏡, "聲音", f"送生成的聲音最多 2 個，目前 {len(送聲)} 個")
        秒合計 = 0.0
        for x in 聲們:
            x.setdefault("送生成", True)
            if x.get("用途") not in 聲音用途:
                擋(鏡, "聲音", f"{x.get('檔')} 的用途要是 {'／'.join(sorted(聲音用途))}，目前 {x.get('用途')}")
            p = 檔(x.get("檔"), 鏡, "聲音")
            if not p:
                continue
            用到[p.relative_to(根).as_posix()] = p
            if p.suffix.lower() not in 聲音:
                擋(鏡, "聲音", f"{x.get('檔')} 不是聲音檔")
                continue
            d = 聲音秒數(p)
            x["秒數"] = None if d is None else round(d, 2)
            if d is None:
                擋(鏡, "聲音", f"量不到 {x.get('檔')} 的長度")
            elif x["送生成"]:
                秒合計 += d
        if 秒合計 > 15:
            擋(鏡, "聲音", f"送生成的聲音總長 {秒合計:.1f} 秒，超過 15 秒")
        送生成 = [x.get("檔") for x in 圖們] + [x.get("檔") for x in 送聲]
        if len(送生成) > 9:
            擋(鏡, "參考素材", f"送生成的素材（圖＋聲音）要 1～9 個，目前 {len(送生成)} 個")
        台詞 = s.get("台詞") or []
        for t in 台詞:
            if not isinstance(t, dict) or not t.get("說話人") or not t.get("內容"):
                擋(鏡, "台詞", "每句台詞要有「說話人」和「內容」")
        if any(x.get("用途") == "對白" for x in 聲們) and not 台詞:
            提醒(鏡, "台詞", "有對白聲音，但清單沒寫台詞文字（字幕要用）")
        鏡頭摘要.append({"鏡號": 鏡, "秒數": 秒, "提示詞檔": s.get("提示詞"), "圖片": 圖們, "台詞": 台詞, "聲音": 聲們,
                         "送生成素材": 送生成, "參考素材": [x.get("檔") for x in 圖們],
                         "聲音秒數": round(秒合計, 2)})
    if not 鏡頭摘要:
        擋("-", "鏡頭", "沒有任何鏡頭")

    檔案雜湊 = {k: 雜湊(v) for k, v in sorted(用到.items())}
    # 每鏡的「內容雜湊」：不含版本號，只看這一鏡真正送去生成的東西。改版時沒動到的鏡，
    # 鏡雜湊不變，已確認的影片可以沿用、不必重送（分鏡確認用）。
    for 鏡, s in zip(鏡頭摘要, 清單.get("鏡頭") or []):
        def h(rel):
            return 檔案雜湊.get(Path(rel).as_posix()) if isinstance(rel, str) else None
        提示 = s.get("提示詞")
        內容 = {"秒數": 鏡["秒數"], "比例": 清單.get("比例"), "模型": 清單.get("模型"),
                "提示詞": 內文(根 / 提示) if isinstance(提示, str) and (根 / 提示).is_file() else None,
                "圖片": [[x.get("用途"), h(x.get("檔"))] for x in 鏡["圖片"]],
                "聲音": [[x.get("用途"), h(x.get("檔"))] for x in 鏡["聲音"] if x.get("送生成", True)]}
        鏡["鏡雜湊"] = hashlib.sha256(json.dumps(內容, ensure_ascii=False, sort_keys=True).encode()).hexdigest()
    審核版本雜湊 = hashlib.sha256(json.dumps({"清單": 清單, "檔案": 檔案雜湊}, ensure_ascii=False,
                                          sort_keys=True).encode("utf-8")).hexdigest()
    包 = {
        "專案": 清單.get("專案"), "版本": 版本, "系列": 清單.get("系列"), "標題": 清單.get("標題") or 清單.get("專案"),
        "送件人": 清單.get("送件人"), "交接資料夾": str(根), "比例": 清單.get("比例"), "模型": 清單.get("模型"),
        "審核版本雜湊": 審核版本雜湊,
        "狀態": "不可送" if any(a["結果"] == "擋" for a in 異常) else "可送",
        "片長秒數": 總秒,
        "缺件": [a for a in 異常 if a["說明"].startswith("缺檔")],
        "鏡頭": 鏡頭摘要,
        "費用": 算費用(總秒, 匯率),
        "異常清單": 異常,
        "檔案雜湊": 檔案雜湊,
    }
    if 寫檔:
        (根 / "審核包.json").write_text(json.dumps(包, ensure_ascii=False, indent=2), encoding="utf-8")
        (根 / "審核包.md").write_text(轉文字(包), encoding="utf-8")
    return 包


def 轉文字(包: dict) -> str:
    L = [f"# 待送 FUN 審核包｜{包['專案']}｜{包['版本']}", "",
         f"- 狀態：**{包['狀態']}**", f"- 審核版本雜湊：`{包['審核版本雜湊']}`",
         f"- 系列：{包['系列']}　比例：{包['比例']}　模型：{包['模型']}",
         f"- 預估費用：{包['費用']['說明']}（匯率 {包['費用']['匯率']}，{包['費用']['匯率狀態']}）", "",
         f"- 片長：{包['片長秒數']} 秒（{len(包['鏡頭'])} 鏡）　缺件：{len(包['缺件'])} 項", "",
         "## 鏡頭", "| 鏡號 | 秒數 | 圖片（用途） | 台詞 | 聲音（用途／送生成或只剪輯） |", "|---|---|---|---|---|"]
    for s in 包["鏡頭"]:
        圖 = "、".join(f"{x.get('檔')}（{x.get('用途')}）" for x in s["圖片"]) or "無"
        詞 = "；".join(f"{t.get('說話人')}：{t.get('內容')}" for t in s["台詞"]) or "無台詞"
        聲 = "、".join(f"{x.get('檔')}（{x.get('用途')}／{'送生成' if x.get('送生成') else '只剪輯'}）" for x in s["聲音"]) or "無"
        L.append(f"| {s['鏡號']} | {s['秒數']} | {圖} | {詞} | {聲} |")
    L += ["", "## 異常清單"]
    L += [f"- [{a['結果']}] {a['鏡號']}｜{a['項目']}：{a['說明']}" for a in 包["異常清單"]] or ["- 無"]
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description="組「待送 FUN」審核包（不呼叫任何生成服務）")
    ap.add_argument("資料夾")
    ap.add_argument("--匯率", type=float)
    ap.add_argument("--不寫檔", action="store_true")
    a = ap.parse_args()
    包 = build(a.資料夾, a.匯率, not a.不寫檔)
    print(json.dumps({k: 包.get(k) for k in ("專案", "版本", "狀態", "審核版本雜湊", "費用", "異常清單")},
                     ensure_ascii=False, indent=2))
    sys.exit(0 if 包.get("狀態") == "可送" else 2)
