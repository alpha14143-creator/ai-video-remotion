# 把細節圖 PUT 到 Higgsfield 預簽網址（電腦上執行）。用法：python -X utf8 lib_put.py b1.txt
# 每行：相對路徑(01_細節圖 底下) 空白 網址路徑(upload.higgsfield.ai/ 之後)
# 已成功(200)的會跳過，所以失敗時可以直接再跑一次。
import sys, os, json, hashlib, subprocess
BASE = r"C:\Users\User\Desktop\自動化製作影片\資產庫\01_細節圖"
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
    ct = "image/jpeg" if f.lower().endswith((".jpg", ".jpeg")) else "image/png"
    r = subprocess.run(["curl.exe", "-s", "-o", "NUL", "-w", "%{http_code}", "-X", "PUT",
                        "-H", "Content-Type: " + ct, "-H", "If-None-Match: *",
                        "--data-binary", "@" + f, "https://upload.higgsfield.ai/" + path],
                       capture_output=True, text=True)
    res[mid] = r.stdout.strip() or ("err " + r.stderr[:100])
    json.dump(res, open(outp, "w", encoding="utf-8"), ensure_ascii=False)
    print(rel, res[mid], flush=True)
print("完成", sum(v == "200" for v in res.values()), "/", len(res))
