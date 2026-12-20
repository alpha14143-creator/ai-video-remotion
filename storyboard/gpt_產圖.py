r"""節點式影片製作 → 用 GPT 訂閱（codex_產圖.py）在電腦上畫分鏡圖。

由 Claude 在老闆電腦上執行，分兩步：
  1. 產圖：python -X utf8 gpt_產圖.py 產圖 <工作.json>
     工作.json = {"資料夾": "C:\\xmoto-queue\\分鏡工具\\GPT產圖\\<批次>",
                  "codex": "C:\\xmoto-queue\\studio-repo\\studio\\工具\\codex_產圖.py",
                  "工作": [{"代號": "v1", "提示詞": "...", "參考圖": [{"url": "https://...", "名稱": "小玥三視圖"}]}]}
     一張一張畫，結果寫在 <資料夾>\結果.json（每張畫完就更新）。
     已經有結果（完成或失敗）的代號不會再畫：失敗不自動重試，要重畫需另外批准。
  2. 上傳：python -X utf8 gpt_產圖.py 上傳 <上傳.json>
     上傳.json = {"上傳": [{"檔": "...png", "url": "<Higgsfield 預簽網址>", "type": "image/png"}]}
     把畫好的圖 PUT 到 Higgsfield（不扣點），結果寫在同資料夾的 上傳結果.json。
不讀、不印任何登入資訊。
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

簽名 = {b"\x89PNG": ".png", b"\xff\xd8\xff": ".jpg", b"RIFF": ".webp"}


def 圖檔類型(b: bytes) -> str | None:
    for k, v in 簽名.items():
        if b.startswith(k):
            return None if v == ".webp" and b[8:12] != b"WEBP" else v
    return None


def 下載(url: str, 存: Path) -> Path:
    if not url.startswith("https://"):
        raise ValueError(f"只收 https 網址：{url[:60]}")
    with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "storyboard-gpt"}), timeout=60) as r:
        b = r.read(30 * 1024 * 1024 + 1)
    if len(b) > 30 * 1024 * 1024:
        raise ValueError("參考圖超過 30 MB")
    副 = 圖檔類型(b)
    if not 副:
        raise ValueError("下載的不是 PNG／JPG／WEBP 圖片")
    p = 存.with_suffix(副)
    p.write_bytes(b)
    return p


def 讀(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}


def 寫(p: Path, d: dict) -> None:
    暫 = p.with_suffix(".tmp")
    暫.write_text(json.dumps(d, ensure_ascii=False, indent=2), encoding="utf-8")
    暫.replace(p)


def 產圖(工作檔: Path) -> int:
    w = json.loads(工作檔.read_text(encoding="utf-8"))
    根 = Path(w["資料夾"]); 根.mkdir(parents=True, exist_ok=True)
    codex = Path(w["codex"])
    if not codex.is_file():
        print("錯誤：找不到 codex_產圖.py：", codex); return 2
    結果檔 = 根 / "結果.json"
    結果 = 讀(結果檔)
    for j in w["工作"]:
        代 = str(j["代號"])
        if 代 in 結果:
            print(f"{代}：已有結果（{結果[代].get('狀態')}），跳過"); continue
        夾 = 根 / 代; 夾.mkdir(exist_ok=True)
        開始 = time.time()
        try:
            refs = [str(下載(r["url"], 夾 / f"參考{i + 1}")) for i, r in enumerate((j.get("參考圖") or [])[:6])]
            (夾 / "提示詞.txt").write_text(j["提示詞"], encoding="utf-8")
            出 = 夾 / "結果.png"
            cmd = [sys.executable, "-X", "utf8", str(codex), "--prompt", str(夾 / "提示詞.txt"), "--out", str(出)]
            for r in refs:
                cmd += ["--ref", r]
            結果[代] = {"狀態": "畫圖中", "開始": int(開始)}; 寫(結果檔, 結果)
            r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=1000)
            if r.returncode != 0 or not 出.exists():
                raise RuntimeError((r.stdout + r.stderr).strip()[-400:] or f"codex_產圖 結束代碼 {r.returncode}")
            副 = 圖檔類型(出.read_bytes()[:16]) or ".png"
            if 副 != ".png":
                出 = 出.rename(出.with_suffix(副))
            結果[代] = {"狀態": "完成", "檔": str(出), "類型": {".png": "image/png", ".jpg": "image/jpeg", ".webp": "image/webp"}[副],
                       "秒": round(time.time() - 開始), "參考圖": len(refs)}
        except Exception as e:  # 不自動重試：記下失敗原因就換下一張
            結果[代] = {"狀態": "失敗", "訊息": str(e)[:400], "秒": round(time.time() - 開始)}
        寫(結果檔, 結果)
        print(f"{代}：{結果[代]['狀態']}（{結果[代].get('秒')} 秒）", flush=True)
    print("全部處理完")
    return 0


def 上傳(上傳檔: Path) -> int:
    u = json.loads(上傳檔.read_text(encoding="utf-8"))
    out = {}
    for x in u["上傳"]:
        p = Path(x["檔"])
        try:
            # 用 curl（Windows 內建 curl.exe）：2026-12-20 實測 Python urllib 在老闆電腦上會被拒（403），curl 正常
            r = subprocess.run(["curl.exe" if sys.platform == "win32" else "curl", "-s", "-o", "NUL" if sys.platform == "win32" else "/dev/null",
                                "-w", "%{http_code}", "-X", "PUT", "-H", f"Content-Type: {x.get('type', 'image/png')}",
                                "-H", "If-None-Match: *", "--data-binary", f"@{p}", x["url"]],
                               capture_output=True, text=True, timeout=300)
            碼 = r.stdout.strip()[-3:]
            out[str(p)] = int(碼) if 碼.isdigit() and 碼 == "200" else f"失敗：HTTP {碼 or '無回應'} {r.stderr.strip()[:150]}"
        except Exception as e:
            out[str(p)] = f"失敗：{str(e)[:200]}"
        print(p.name, out[str(p)])
    寫(上傳檔.with_name("上傳結果.json"), out)
    return 0 if all(v == 200 for v in out.values()) else 1


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    if len(sys.argv) != 3 or sys.argv[1] not in ("產圖", "上傳"):
        print(__doc__); raise SystemExit(2)
    raise SystemExit(產圖(Path(sys.argv[2])) if sys.argv[1] == "產圖" else 上傳(Path(sys.argv[2])))
