#!/usr/bin/env python3
"""
Xmoto 現場等候機車計數器

在店內一台電腦（與 Tapo C210 同一個 Wi-Fi / 區網）上執行：
  1. 透過 RTSP 讀取 Tapo C210 畫面
  2. 用 YOLO 偵測「機車」(COCO class 3: motorcycle)
  3. 只計算落在「等候區多邊形」內的機車 → 等候數量
  4. 「機器區」內有機車 → 機器使用中
  5. 取最近幾次的中位數/多數決，避免路人/遮擋造成數字亂跳
  6. 產生 status.json 並上傳到 Cloudflare R2（網頁每 30 秒讀取一次）

隱私：只上傳數字，不上傳任何影像。

用法：
  python queue_counter.py --config config.json            # 正式執行
  python queue_counter.py --config config.json --once     # 只跑一次（測試）
  python queue_counter.py --config config.json --preview  # 存一張標註圖 preview.jpg，用來調整等候區
  python queue_counter.py --config config.json --source test.jpg --once --no-upload  # 用圖片測試
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import signal
import statistics
import sys
import time
from collections import deque
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote

import cv2
import numpy as np

log = logging.getLogger("xmoto-queue")

MOTORCYCLE_CLASS = 3  # COCO
os.environ.setdefault("OPENCV_FFMPEG_CAPTURE_OPTIONS", "rtsp_transport;tcp")


# ---------------------------------------------------------------- config
def load_secrets_file(path: Path) -> None:
    """讀取 secrets.env（KEY=VALUE 一行一個），已設定的環境變數優先。"""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = value.strip().strip('"').strip("'")
        if value:
            os.environ.setdefault(key.strip(), value)


def load_config(path: str) -> dict:
    load_secrets_file(Path(path).resolve().parent / "secrets.env")
    with open(path, encoding="utf-8") as f:
        cfg = json.load(f)
    # 密碼等敏感資訊可改用環境變數覆寫，避免寫死在檔案
    cam = cfg.setdefault("camera", {})
    cam["password"] = os.environ.get("TAPO_PASSWORD", cam.get("password", ""))
    r2 = cfg.setdefault("r2", {})
    r2["access_key_id"] = os.environ.get("R2_ACCESS_KEY_ID", r2.get("access_key_id", ""))
    r2["secret_access_key"] = os.environ.get("R2_SECRET_ACCESS_KEY", r2.get("secret_access_key", ""))
    return cfg


def rtsp_url(cam: dict, ip: str | None = None) -> str:
    user = quote(cam["username"], safe="")
    pwd = quote(cam["password"], safe="")
    stream = cam.get("stream", "stream1")  # stream1 = 高畫質, stream2 = 低畫質
    return f"rtsp://{user}:{pwd}@{ip or cam['ip']}:{cam.get('port', 554)}/{stream}"


# ---------------------------------------------------------------- camera
class Camera:
    """每次需要時才連線抓一張最新畫面，避免長時間連線的緩衝延遲與斷線問題。

    店內 Wi-Fi 的 IP 可能會變（DHCP 浮動）：
    camera.ip 設為 "auto"，或連續連不到時，會自動掃描同網段找出攝影機。
    """

    def __init__(self, source: str | None = None, cam: dict | None = None):
        self.source = source          # 測試用的固定來源（圖片 / 影片 / RTSP）
        self.cam = cam or {}
        self.ip = None if self.cam.get("ip", "auto") == "auto" else self.cam["ip"]
        self.fails = 0

    @staticmethod
    def _read(url: str) -> np.ndarray | None:
        if not url.startswith("rtsp://") and Path(url).is_file():
            return cv2.imread(url)
        cap = cv2.VideoCapture(url, cv2.CAP_FFMPEG)
        try:
            if not cap.isOpened():
                return None
            frame = None
            # 丟掉前幾張（可能是舊的緩衝畫面或花屏）
            for _ in range(5):
                ok, f = cap.read()
                if ok:
                    frame = f
            return frame
        finally:
            cap.release()

    def grab(self) -> np.ndarray | None:
        if self.source:
            return self._read(self.source)
        if self.ip is None or self.fails >= 2:
            found = find_camera(self.cam)
            if found:
                if found != self.ip:
                    log.info("找到攝影機：%s", found)
                self.ip, self.fails = found, 0
            elif self.ip is None:
                return None
        frame = self._read(rtsp_url(self.cam, self.ip))
        self.fails = 0 if frame is not None else self.fails + 1
        return frame


def local_subnets() -> list[str]:
    """回傳本機所在的 /24 網段前綴，例如 ['192.168.1']。"""
    import socket

    prefixes = set()
    try:  # 不會真的送出封包，只是讓系統選出對外的網卡 IP
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        prefixes.add(s.getsockname()[0].rsplit(".", 1)[0])
        s.close()
    except OSError:
        pass
    return sorted(p for p in prefixes if not p.startswith("127."))


def arp_table() -> dict[str, str]:
    """IP → MAC（小寫、冒號分隔）。Linux / Mac / Windows 皆可。"""
    import re
    import subprocess

    out = ""
    for cmd in (["ip", "neigh"], ["arp", "-a"]):
        try:
            out += subprocess.run(cmd, capture_output=True, text=True, timeout=5).stdout
        except (OSError, subprocess.SubprocessError):
            pass
    table = {}
    for line in out.splitlines():
        ip = re.search(r"(\d+\.\d+\.\d+\.\d+)", line)
        mac = re.search(r"([0-9a-fA-F]{1,2}[:-]){5}[0-9a-fA-F]{1,2}", line)
        if ip and mac:
            table[ip.group(1)] = ":".join(x.zfill(2) for x in re.split("[:-]", mac.group(0).lower()))
    return table


def find_camera(cam: dict) -> str | None:
    """掃描區網中開著 RTSP(554) 的裝置，用帳密實際抓一張畫面確認是攝影機。
    若設定了 camera.mac，就只認那一台（店內有多台攝影機時使用）。"""
    import socket
    from concurrent.futures import ThreadPoolExecutor

    port = int(cam.get("port", 554))
    want_mac = (cam.get("mac") or "").lower().replace("-", ":") or None

    def open_port(ip: str) -> str | None:
        try:
            with socket.create_connection((ip, port), timeout=0.6):
                return ip
        except OSError:
            return None

    candidates = []
    for prefix in local_subnets():
        with ThreadPoolExecutor(max_workers=64) as pool:
            candidates += [ip for ip in pool.map(open_port, (f"{prefix}.{i}" for i in range(1, 255))) if ip]
    if want_mac:
        table = arp_table()
        candidates = [ip for ip in candidates if table.get(ip) == want_mac]
    for ip in candidates:
        if Camera._read(rtsp_url(cam, ip)) is not None:
            return ip
    log.warning("區網內找不到攝影機（候選：%s）", candidates or "無")
    return None


# ---------------------------------------------------------------- detection
class Counter:
    def __init__(self, cfg: dict):
        from ultralytics import YOLO  # 延後載入，--help 時不用等

        d = cfg.get("detection", {})
        self.model = YOLO(d.get("model", "yolov8s.pt"))
        self.conf = float(d.get("confidence", 0.35))
        self.imgsz = int(d.get("image_size", 960))
        # 等候區：以 0~1 的比例座標表示，與解析度無關
        self.roi = np.array(cfg.get("queue_zone", [[0, 0], [1, 0], [1, 1], [0, 1]]), dtype=np.float32)
        # 機器區：機器內有機車 = 使用中；這裡的車不算等候
        # 洗車間玻璃有水痕時 AI 可能看不清楚，所以另外和「空機照片」比對：
        # 畫面跟所有空機照片都差很多 → 也判定為使用中
        self.machines = []
        for i, m in enumerate(cfg.get("machine_zones", [])):
            refs = m.get("empty_references", [])
            self.machines.append({
                "name": m.get("name", f"機器{i + 1}"),
                "zone": np.array(m["zone"], dtype=np.float32),
                "change_zone": np.array(m.get("change_zone", m["zone"]), dtype=np.float32),
                "refs": [img for img in (cv2.imread(r) for r in refs) if img is not None],
                "ref_paths": refs,
                "threshold": float(m.get("change_threshold", 0.15)),
            })
            missing = len(refs) - len(self.machines[-1]["refs"])
            if missing:
                log.warning("%s：有 %d 張空機照片讀不到", self.machines[-1]["name"], missing)
        # 排除區（例如擦車區、展示車、員工車）：可寫成座標陣列，或 {"name": ..., "zone": ...}
        self.excludes = [np.array(p["zone"] if isinstance(p, dict) else p, dtype=np.float32)
                         for p in cfg.get("exclude_zones", [])]
        # 超大的框通常是牆上海報之類的誤判（車子不會佔滿整個畫面高度）
        self.max_box_height = float(d.get("max_box_height", 0.7))

    @staticmethod
    def _inside(poly_norm: np.ndarray, pt: tuple[float, float], w: int, h: int) -> bool:
        poly = (poly_norm * [w, h]).astype(np.float32)
        return cv2.pointPolygonTest(poly, pt, False) >= 0

    @staticmethod
    def _prep(img: np.ndarray, size: tuple[int, int]) -> np.ndarray:
        g = cv2.cvtColor(cv2.resize(img, size), cv2.COLOR_BGR2GRAY)
        g = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)  # 降低明暗變化影響
        return cv2.GaussianBlur(g, (9, 9), 0)

    def change_score(self, frame: np.ndarray, m: dict) -> float | None:
        """機器區和空機照片相比，有多少比例的畫面明顯不同（0~1）。取與各張空機照片中最像的那張。"""
        if not m["refs"]:
            return None
        size = (640, 360)
        mask = np.zeros(size[::-1], np.uint8)
        cv2.fillPoly(mask, [(m["change_zone"] * size).astype(np.int32)], 255)
        cur = self._prep(frame, size)
        # Estimate camera movement from fixed surroundings, excluding the wash bay.
        background = cv2.bitwise_not(cv2.dilate(mask, np.ones((25, 25), np.uint8)))
        background[:35] = 0  # camera timestamp
        background[-35:] = 0
        points = cv2.goodFeaturesToTrack(cur, 200, 0.015, 9, mask=background)
        scores = []
        for ref in m["refs"]:
            baseline = self._prep(ref, size)
            if points is not None and len(points) >= 16:
                target, ok, _ = cv2.calcOpticalFlowPyrLK(cur, baseline, points, None)
                if target is not None and np.count_nonzero(ok) >= 16:
                    src = target[ok.ravel() == 1].reshape(-1, 2)
                    dst = points[ok.ravel() == 1].reshape(-1, 2)
                    transform, inliers = cv2.estimateAffinePartial2D(src, dst, ransacReprojThreshold=2)
                    if transform is not None and inliers is not None:
                        fixed = dst[inliers.ravel() == 1]
                        if (len(fixed) >= max(16, len(dst) * 0.5)
                                and np.ptp(fixed[:, 0]) > size[0] * 0.35
                                and np.ptp(fixed[:, 1]) > size[1] * 0.3
                                and abs(transform[0, 0] - 1) < 0.08
                                and abs(transform[1, 0]) < 0.08
                                and max(abs(transform[:, 2])) < 45):
                            baseline = cv2.warpAffine(baseline, transform, size, borderMode=cv2.BORDER_REPLICATE)
            diff = cv2.absdiff(cur, baseline)
            changed = (diff > 35) & (mask > 0)
            scores.append(changed.sum() / max(1, (mask > 0).sum()))
        return float(min(scores))

    def detect(self, frame: np.ndarray) -> tuple[list[dict], list[bool]]:
        h, w = frame.shape[:2]
        res = self.model.predict(frame, classes=[MOTORCYCLE_CLASS], conf=self.conf,
                                 imgsz=self.imgsz, verbose=False)[0]
        out = []
        for box, conf in zip(res.boxes.xyxy.tolist(), res.boxes.conf.tolist()):
            x1, y1, x2, y2 = box
            if (y2 - y1) > self.max_box_height * h:
                continue
            # 用車子「底部中心」判斷位置（輪子著地點），比框中心更準
            anchor = ((x1 + x2) / 2, y2 - (y2 - y1) * 0.1)
            machine = next((i for i, m in enumerate(self.machines)
                            if self._inside(m["zone"], anchor, w, h)), None)
            counted = machine is None and self._inside(self.roi, anchor, w, h) and not any(
                self._inside(ex, anchor, w, h) for ex in self.excludes)
            out.append({"box": box, "conf": conf, "anchor": anchor,
                        "counted": counted, "machine": machine})
        in_use = []
        self.last_scores = []
        for i, m in enumerate(self.machines):
            score = self.change_score(frame, m)
            self.last_scores.append(score)
            seen = any(d["machine"] == i for d in out)
            in_use.append(seen or (score is not None and score >= m["threshold"]))
        return out, in_use

    def annotate(self, frame: np.ndarray, dets: list[dict]) -> np.ndarray:
        img = frame.copy()
        h, w = img.shape[:2]
        cv2.polylines(img, [(self.roi * [w, h]).astype(np.int32)], True, (0, 220, 255), 3)
        for ex in self.excludes:
            cv2.polylines(img, [(ex * [w, h]).astype(np.int32)], True, (60, 60, 255), 3)
        for i, m in enumerate(self.machines):
            pts = (m["zone"] * [w, h]).astype(np.int32)
            cv2.polylines(img, [pts], True, (255, 120, 0), 3)
            score = self.last_scores[i] if i < len(getattr(self, "last_scores", [])) else None
            label = f"M{i + 1}" + (f" change {score:.2f}/{m['threshold']:.2f}" if score is not None else "")
            cv2.putText(img, label, tuple(pts[0] + [6, 34]), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (255, 120, 0), 3)
        for d in dets:
            x1, y1, x2, y2 = map(int, d["box"])
            color = ((0, 140, 255) if d.get("parked") else (80, 200, 80)) if d["counted"] else (255, 120, 0) if d["machine"] is not None else (150, 150, 150)
            cv2.rectangle(img, (x1, y1), (x2, y2), color, 2)
            cv2.circle(img, tuple(map(int, d["anchor"])), 6, color, -1)
            cv2.putText(img, f"{d['conf']:.2f}", (x1, max(20, y1 - 6)),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)
        n = sum(d["counted"] and not d.get("parked") for d in dets)
        cv2.putText(img, f"queue: {n}", (20, 50), cv2.FONT_HERSHEY_SIMPLEX, 1.4, (0, 220, 255), 3)
        return img


# ---------------------------------------------------------------- parked filter
def mark_departures(previous, current, width, height):
    """Match nearby bikes in two consecutive outdoor images; ramp is at lower right."""
    def position(d):
        x, y = d["anchor"]
        return np.array([x / width, y / height])

    def area(d):
        x1, y1, x2, y2 = d["box"]
        return max(1, (x2 - x1) * (y2 - y1))

    pairs = []
    for i, before in enumerate(previous):
        for j, after in enumerate(current):
            distance = float(np.linalg.norm(position(before) - position(after)))
            ratio = area(after) / area(before)
            if distance < 0.22 and 0.5 < ratio < 2:
                pairs.append((distance + 0.06 * abs(np.log(ratio)), i, j))
    for cost, i, j in pairs:
        if any((k == i or l == j) and (k, l) != (i, j) and c < cost + 0.025
               for c, k, l in pairs):
            continue
        x, y = position(previous[i])
        nx, ny = position(current[j])
        # Signed distance proxy from the slanted edge of the metal ramp.
        start = x + 0.34 * y
        end = nx + 0.34 * ny
        if y >= 0.46 and start >= 0.96 and start - end >= 0.032:
            current[j]["from_wash_exit"] = True


class ParkedFilter:
    """太久沒動的機車不算等待。

    每次偵測後，用位置重疊度（IoU）把這次的機車和之前看到的機車配對：
    同一個位置連續出現超過 parked_after_minutes 分鐘 → 視為停放車，不算等待。
    排隊的車會往前移或離開，所以不會被誤判（門檻要比最長等待時間長）。
    偶爾被人擋住、漏偵測的車，grace_seconds 內再出現仍視為同一台。
    追蹤資料存檔，每日重開機後不會把停放車重新算成等待。
    """

    def __init__(self, cfg: dict, state_file: str = "parked_tracks.json"):
        pf = cfg.get("parked_filter", {})
        self.enabled = bool(pf.get("enabled", True))
        self.limit = float(pf.get("parked_after_minutes", 30)) * 60
        self.grace = float(pf.get("grace_seconds", 180))
        self.iou_min = float(pf.get("match_iou", 0.4))
        # 個別區域可用較短的時間，例如左側靠牆：剛到算等待，停滿 5 分鐘沒動就算停放
        self.zones = [(np.array(z["zone"], dtype=np.float32), float(z["parked_after_minutes"]) * 60)
                      for z in pf.get("zones", [])]
        self.state_file = Path(state_file)
        self.tracks: list[dict] = []
        self._load()

    def _limit_for(self, anchor, w: int, h: int) -> float:
        return min([self.limit] + [sec for zone, sec in self.zones if Counter._inside(zone, anchor, w, h)])

    @staticmethod
    def _iou(a, b) -> float:
        ix = max(0.0, min(a[2], b[2]) - max(a[0], b[0]))
        iy = max(0.0, min(a[3], b[3]) - max(a[1], b[1]))
        inter = ix * iy
        union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
        return inter / union if union > 0 else 0.0

    def _load(self) -> None:
        try:
            data = json.loads(self.state_file.read_text(encoding="utf-8"))
            if time.time() - data.get("savedAt", 0) < self.grace + 600:  # 停機太久就不沿用
                self.tracks = data.get("tracks", [])
        except (OSError, ValueError):
            pass

    def _save(self) -> None:
        try:
            self.state_file.write_text(json.dumps({"savedAt": time.time(), "tracks": self.tracks}), encoding="utf-8")
        except OSError:
            pass

    def update(self, dets: list[dict], w: int, h: int, now: float | None = None,
               tag_new_as_washed: bool = False) -> None:
        """在每個 det 加上 parked（是否停放）、washed（洗完在擦車）與 stay_min（已停留分鐘）。

        tag_new_as_washed=True 時（洗車機剛洗完的幾分鐘內），這一輪「新出現」的機車
        會被標成洗完的車，之後一直不算等待，直到離開。
        """
        now = time.time() if now is None else now
        for d in dets:
            d["parked"], d["washed"], d["stay_min"] = False, False, 0.0
        if not self.enabled:
            return
        boxes = [[d["box"][0] / w, d["box"][1] / h, d["box"][2] / w, d["box"][3] / h] for d in dets]
        used: set[int] = set()
        # 依重疊度由高到低配對
        pairs = sorted(((self._iou(b, t["box"]), i, j) for i, b in enumerate(boxes)
                        for j, t in enumerate(self.tracks)), reverse=True)
        matched: dict[int, int] = {}
        for iou, i, j in pairs:
            if iou < self.iou_min or i in matched or j in used:
                continue
            matched[i] = j
            used.add(j)
        for i, b in enumerate(boxes):
            if i in matched:
                t = self.tracks[matched[i]]
                t["box"], t["last"] = b, now
            else:
                t = {"box": b, "first": now, "last": now, "washed": tag_new_as_washed}
                self.tracks.append(t)
            if dets[i].get("from_wash_exit"):
                t["washed"] = True
            stay = now - t["first"]
            dets[i]["stay_min"] = stay / 60
            dets[i]["parked"] = stay >= self._limit_for(dets[i]["anchor"], w, h)
            dets[i]["washed"] = bool(t.get("washed"))
        self.tracks = [t for t in self.tracks if now - t["last"] <= self.grace]
        self._save()


# ---------------------------------------------------------------- publish
class Publisher:
    def __init__(self, cfg: dict, enabled: bool):
        self.local_path = Path(cfg.get("output", {}).get("local_file", "status.json"))
        self.client = None
        if not enabled:
            return
        r2 = cfg.get("r2", {})
        if not (r2.get("account_id") and r2.get("bucket") and r2.get("access_key_id")):
            log.warning("未設定 R2，只會寫入本機 %s", self.local_path)
            return
        import boto3

        self.client = boto3.client(
            "s3",
            endpoint_url=f"https://{r2['account_id']}.r2.cloudflarestorage.com",
            aws_access_key_id=r2["access_key_id"],
            aws_secret_access_key=r2["secret_access_key"],
            region_name="auto",
        )
        self.bucket = r2["bucket"]
        self.key = r2.get("key", "queue/status.json")

    def publish(self, status: dict) -> None:
        body = json.dumps(status, ensure_ascii=False).encode("utf-8")
        self.local_path.write_bytes(body)
        if self.client:
            self.client.put_object(
                Bucket=self.bucket, Key=self.key, Body=body,
                ContentType="application/json; charset=utf-8",
                CacheControl="no-store, max-age=0",
            )


def now_iso() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds").replace("+00:00", "Z")


def in_business_hours(cfg: dict) -> bool:
    bh = cfg.get("business_hours")
    if not bh:
        return True
    now = datetime.now()
    day = str(now.isoweekday())  # 1=一 ... 7=日
    span = bh.get(day)
    if not span:
        return False
    start, end = span
    hm = now.strftime("%H:%M")
    return start <= hm < end


# ---------------------------------------------------------------- main loop
def main() -> int:
    ap = argparse.ArgumentParser(description="Xmoto 等候機車計數器")
    ap.add_argument("--config", default="config.json")
    ap.add_argument("--source", help="改用影片/圖片/其他 RTSP 來源（測試用）")
    ap.add_argument("--once", action="store_true", help="只執行一次")
    ap.add_argument("--preview", action="store_true", help="輸出 preview.jpg 標註圖後結束")
    ap.add_argument("--save-reference", metavar="檔名",
                    help="把目前畫面存成空機照片（請在機器內沒有車時執行），例如 empty_day.jpg")
    ap.add_argument("--no-upload", action="store_true", help="不上傳 R2，只寫本機 status.json")
    args = ap.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    cfg = load_config(args.config)
    interval = float(cfg.get("interval_seconds", 30))
    window = int(cfg.get("smoothing_samples", 3))

    camera = Camera(source=args.source, cam=cfg["camera"])
    if args.save_reference:
        frame = camera.grab()
        if frame is None:
            log.error("讀不到攝影機畫面")
            return 1
        cv2.imwrite(args.save_reference, frame)
        log.info("已存成 %s，請把檔名加進 config.json 的 empty_references", args.save_reference)
        return 0
    counter = Counter(cfg)
    parked = ParkedFilter(cfg)
    publisher = Publisher(cfg, enabled=not (args.no_upload or args.preview))
    history: deque[int] = deque(maxlen=max(1, window))
    machine_history: deque[list[bool]] = deque(maxlen=max(1, window))

    stop = False

    def _stop(*_):
        nonlocal stop
        stop = True

    signal.signal(signal.SIGINT, _stop)
    signal.signal(signal.SIGTERM, _stop)

    fails = 0
    while not stop:
        started = time.monotonic()
        try:
            if not in_business_hours(cfg):
                publisher.publish({"connected": True, "open": False, "count": 0,
                                   "machines": [], "updatedAt": now_iso()})
                log.info("非營業時間")
            else:
                frame = camera.grab()
                if frame is None:
                    fails += 1
                    log.warning("讀不到攝影機畫面（連續 %d 次）", fails)
                    # 不更新 status.json → 網頁 2 分鐘後自動顯示「資料已過期」
                else:
                    fails = 0
                    dets, in_use = counter.detect(frame)
                    if not args.preview:
                        parked.update(dets, frame.shape[1], frame.shape[0])
                    n_parked = sum(d["counted"] and d.get("parked", False) for d in dets)
                    raw = sum(d["counted"] and not d.get("parked", False) for d in dets)
                    if args.preview:
                        cv2.imwrite("preview.jpg", counter.annotate(frame, dets))
                        log.info("已輸出 preview.jpg（偵測到 %d 台機車，等候區 %d 台，機器使用中：%s，畫面變化：%s）",
                                 len(dets), raw, in_use,
                                 [None if x is None else round(x, 3) for x in counter.last_scores])
                        return 0
                    history.append(raw)
                    count = int(round(statistics.median(history)))
                    machine_history.append(in_use)
                    machines = [{"name": m["name"],
                                 "inUse": sum(h[i] for h in machine_history) * 2 > len(machine_history)}
                                for i, m in enumerate(counter.machines)]
                    status = {"connected": True, "open": True, "count": count,
                              "machines": machines, "updatedAt": now_iso()}
                    publisher.publish(status)
                    log.info("等候 %d 台（另有停放 %d 台不算）→ 顯示 %d 台；機器：%s", raw, n_parked, count,
                             ", ".join(f"{m['name']}={'使用中' if m['inUse'] else '空閒'}" for m in machines) or "未設定")
        except Exception:
            log.exception("執行錯誤，稍後重試")
        if args.once or args.preview:
            break
        time.sleep(max(1.0, interval - (time.monotonic() - started)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
