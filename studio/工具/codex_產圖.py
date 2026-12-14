"""用 ChatGPT 訂閱（Codex CLI）產生細節圖，不另外花 API 費用。

在老闆電腦上執行（剪輯區 venv 的 python 即可）：
  python codex_產圖.py --prompt 提示詞.txt --out 輸出.png [--ref 參考圖1.png --ref 參考圖2.png]

做法：把提示詞從標準輸入送給 `codex exec`（唯讀模式、不改任何檔案），
等 Codex 用內建產圖功能畫好後，從 ~/.codex/generated_images/ 找出這次新產生的圖，複製到 --out。
不讀、不印任何登入資訊。
"""
from __future__ import annotations

import argparse
import glob
import os
import shutil
import subprocess
import sys
import time

CODEX = os.path.join(os.environ.get("LOCALAPPDATA", ""), "XMOTO-CodexCLI", "node_modules", ".bin", "codex.cmd")
IMG_DIR = os.path.join(os.path.expanduser("~"), ".codex", "generated_images")

規則 = """
（固定要求）只用圖片生成工具產生「一張」圖，不要做其他事、不要建立或修改任何檔案。
不要文字、Logo、浮水印。完成後只回覆一句「完成」。
"""


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser()
    ap.add_argument("--prompt", required=True, help="提示詞文字檔（UTF-8）")
    ap.add_argument("--out", required=True, help="輸出圖檔路徑（.png）")
    ap.add_argument("--ref", action="append", default=[], help="參考圖，可重複")
    ap.add_argument("--timeout", type=int, default=900)
    a = ap.parse_args()

    if not os.path.isfile(CODEX):
        print("錯誤：找不到 Codex CLI：", CODEX)
        return 2
    for r in a.ref:
        if not os.path.isfile(r):
            print("錯誤：參考圖不存在：", r)
            return 2
    if os.path.exists(a.out):
        print("錯誤：輸出檔已存在，不覆蓋：", a.out)
        return 2

    prompt = open(a.prompt, encoding="utf-8").read().strip() + "\n" + 規則
    cmd = [CODEX, "exec", "--skip-git-repo-check", "-s", "read-only"]
    for r in a.ref:
        cmd += ["-i", r]
    cmd.append("-")

    start = time.time()
    log = os.path.splitext(a.out)[0] + "_codex紀錄.txt"
    os.makedirs(os.path.dirname(os.path.abspath(a.out)), exist_ok=True)
    with open(log, "w", encoding="utf-8") as f:
        r = subprocess.run(cmd, input=prompt.encode("utf-8"), stdout=f, stderr=subprocess.STDOUT, timeout=a.timeout)

    new = [p for p in glob.glob(os.path.join(IMG_DIR, "**", "*.*"), recursive=True)
           if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp")) and os.path.getmtime(p) >= start - 1]
    new.sort(key=os.path.getmtime)
    if not new:
        print(f"失敗：Codex 結束（代碼 {r.returncode}）但沒有產生圖片，請看 {log}")
        return 1
    shutil.copy2(new[-1], a.out)
    print(f"完成：{a.out}（{time.time() - start:.0f} 秒，這次共產生 {len(new)} 張，取最後一張）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
