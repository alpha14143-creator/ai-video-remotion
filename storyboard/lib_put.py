# 把素材 PUT 到 Higgsfield 預簽網址（電腦上執行）。用法：python -X utf8 lib_put.py b1.txt [資料夾]
# 每行：相對路徑(資料夾底下，預設 01_細節圖) 空白 網址路徑(upload.higgsfield.ai/ 之後)
# 已成功(200)的會跳過，所以失敗時可以直接再跑一次。
import sys, os, json, hashlib, subprocess
BASE = sys.argv[2] if len(sys.argv) > 2 else r"C:\Users\User\Desktop\自動化製作影片\資產庫\01_細節圖"
src = sys.argv[1]
raw = open(src, "rb").read()
print("md5", hashlib.md5(raw.replace(b"\r\n", b"\n").strip()).hexdigest())
res = {}
outp = os.path.splitext(src)[0] + "_結果.json"
if os.path.exists(outp):
    res = json.load(open(outp, encoding="utf-8"))
for line in raw.decode("utf-8").splitlines():
    line = line.strip()
    if not line:
        continue
    rel, path = line.split(" ", 1)
    mid = path.split("/")[1].split(".")[0]
    if res.get(mid) == "200":
        continue
    f = os.path.join(BASE, rel)
    CT = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".mp3": "audio/mpeg", ".wav": "audio/wav", ".m4a": "audio/mp4"}
    ct = CT.get(os.path.splitext(path.split("?")[0])[1].lower(), "application/octet-stream")  # 要跟預簽網址的副檔名一致（wav 上傳後也叫 .mp3）
    r = subprocess.run(["curl.exe", "-s", "-o", "NUL", "-w", "%{http_code}", "-X", "PUT",
                        "-H", "Content-Type: " + ct, "-H", "If-None-Match: *",
                        "--data-binary", "@" + f, "https://upload.higgsfield.ai/" + path],
                       capture_output=True, text=True)
    res[mid] = r.stdout.strip() or ("err " + r.stderr[:100])
    json.dump(res, open(outp, "w", encoding="utf-8"), ensure_ascii=False)
    print(rel, res[mid], flush=True)
print("完成", sum(v == "200" for v in res.values()), "/", len(res))
