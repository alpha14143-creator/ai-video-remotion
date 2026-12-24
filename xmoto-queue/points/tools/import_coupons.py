"""把一個資料夾裡的優惠券圖片匯入集點系統。

用法（同一批券的使用期限要相同）：
    python import_coupons.py 資料夾 --from 2026-12-01 --to 2026-12-31 --url https://points.xmotofy.com

券上寫的是民國年：115 年 = 2026 年、116 年 = 2027 年。
管理金鑰從環境變數 POINTS_ADMIN_KEY 讀取，不要寫在指令裡。
每張圖會讀出 QR Code 代碼；讀不出來或代碼重複的會跳過並列出來。加 --dry-run 只檢查不上傳。
"""
import argparse
import base64
import json
import os
import sys
import urllib.request
from pathlib import Path

import cv2


def decode(path: Path):
    img = cv2.imread(str(path))
    if img is None:
        return None, None
    code, _, _ = cv2.QRCodeDetector().detectAndDecode(img)
    return (code or None), img


def preview_jpeg(img) -> bytes:
    h, w = img.shape[:2]
    scale = min(1.0, 600 / max(h, w))
    small = cv2.resize(img, (int(w * scale), int(h * scale)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 85])
    return buf.tobytes()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("folder")
    ap.add_argument("--from", dest="valid_from", required=True)
    ap.add_argument("--to", dest="valid_to", required=True)
    ap.add_argument("--url", default="")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()

    key = os.environ.get("POINTS_ADMIN_KEY", "")
    if not a.dry_run and (not key or not a.url):
        sys.exit("需要 --url 和環境變數 POINTS_ADMIN_KEY")

    files = sorted(p for p in Path(a.folder).iterdir() if p.suffix.lower() in (".png", ".jpg", ".jpeg"))
    seen, ok, skipped = set(), 0, []
    for p in files:
        code, img = decode(p)
        if not code:
            skipped.append(f"{p.name}：讀不到 QR Code")
            continue
        if code in seen:
            skipped.append(f"{p.name}：代碼和前面重複")
            continue
        seen.add(code)
        if a.dry_run:
            ok += 1
            continue
        png = p.read_bytes() if p.suffix.lower() == ".png" else cv2.imencode(".png", img)[1].tobytes()
        body = json.dumps({
            "code": code,
            "validFrom": a.valid_from,
            "validTo": a.valid_to,
            "image": base64.b64encode(png).decode(),
            "preview": base64.b64encode(preview_jpeg(img)).decode(),
        }).encode()
        req = urllib.request.Request(
            a.url.rstrip("/") + "/api/admin/coupon", data=body, method="POST",
            headers={"content-type": "application/json", "x-api-key": key},
        )
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                res = json.load(r)
        except urllib.error.HTTPError as e:
            res = json.load(e)
        if res.get("ok"):
            ok += 1
        else:
            skipped.append(f"{p.name}：{res.get('error')}")

    print(f"{'檢查' if a.dry_run else '匯入'}成功 {ok} 張，期限 {a.valid_from} ～ {a.valid_to}")
    for s in skipped:
        print("  跳過 " + s)


if __name__ == "__main__":
    main()
