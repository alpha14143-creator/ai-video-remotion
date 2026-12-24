"""Xmoto 等候計數器（店內電腦版）。

和模擬器版（emu_counter.py）用同一套判斷：
  - 室外攝影機：數等候區機車（排除停放、洗完擦車）
  - 洗車機攝影機：和空機照片比對，判斷使用中／空閒
差別是畫面直接從兩支 Tapo 攝影機的 RTSP 取得（不需要 BlueStacks），
結果直接上傳到 R2（不需要家裡的 n8n）。

用法：
  python store_counter.py --scan                 掃描區網裡的攝影機，每支存一張 scan_<IP>.jpg
  python store_counter.py --preview              抓一輪畫面，輸出標註圖 preview_queue.jpg / preview_machine.jpg
  python store_counter.py --save-reference 檔名  把洗車機攝影機目前畫面存成空機照片
  python store_counter.py --once --no-upload     只跑一輪、不上傳
  python store_counter.py                        正式執行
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
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from queue_counter import (Camera, Counter, ParkedFilter, Publisher, arp_table,  # noqa: E402
                           load_secrets_file, local_subnets, mark_departures, now_iso, rtsp_url)

log = logging.getLogger("store_counter")
VIEW = (900, 506)  # 區域座標與 view_transform 都是以這個大小的畫面校正的


def detection_view(frame, camera):
    """把畫面縮成 900x506，再用 view_transform 校正回當初畫區域時的視角（攝影機被碰歪過）。"""
    frame = cv2.resize(frame, VIEW)
    matrix = camera.get("view_transform")
    if matrix is None:
        return frame
    return cv2.warpPerspective(frame, np.asarray(matrix, dtype=float), VIEW)


class MachineView:
    """用洗車間外面固定不動的細節，把洗車機畫面對齊到參考照片（與模擬器版相同）。"""
    def __init__(self, reference):
        self.detector = cv2.SIFT_create(nfeatures=5000)
        mask = np.zeros((VIEW[1], VIEW[0]), np.uint8)
        mask[36:360, 20:315] = 255
        mask[36:350, 520:875] = 255
        self.points, self.features = self.detector.detectAndCompute(cv2.resize(reference, VIEW), mask)

    def align(self, frame, camera):
        frame = cv2.resize(frame, VIEW)
        points, features = self.detector.detectAndCompute(frame, None)
        if features is not None and self.features is not None:
            matches = cv2.BFMatcher().knnMatch(self.features, features, k=2)
            good = [p[0] for p in matches if len(p) == 2 and p[0].distance < 0.68 * p[1].distance]
            if len(good) >= 20:
                src = np.float32([points[m.trainIdx].pt for m in good])
                dst = np.float32([self.points[m.queryIdx].pt for m in good])
                h, accepted = cv2.findHomography(src, dst, cv2.RANSAC, 2.5)
                if h is not None:
                    fixed = dst[accepted.ravel().astype(bool)]
                    corners = np.float32([[[0, 0], [899, 0], [899, 505], [0, 505]]])
                    shifted = cv2.perspectiveTransform(corners, h)
                    if (len(fixed) >= max(20, len(good) * 0.45)
                            and np.ptp(fixed[:, 0]) > 250 and np.ptp(fixed[:, 1]) > 140
                            and np.max(np.abs(corners - shifted)) < 180):
                        return cv2.warpPerspective(frame, h, VIEW)
        return detection_view(frame, camera)


def cam_cfg(cfg: dict, role: str) -> dict:
    """合併共用帳號設定與各攝影機設定；密碼從 secrets.env 讀取。"""
    base = dict(cfg.get("camera_defaults", {}))
    base.update(cfg["cameras"][role])
    env_key = base.get("password_env", "TAPO_PASSWORD")
    base["password"] = os.environ.get(env_key, base.get("password", ""))
    base.setdefault("ip", "auto")
    return base


def scan(cfg: dict, base: Path) -> int:
    """找出區網內所有開著 RTSP 的裝置，用帳密試抓畫面，存檔方便辨認哪支是哪支。"""
    import socket
    from concurrent.futures import ThreadPoolExecutor

    cam = cam_cfg(cfg, "queue")

    def open_port(ip: str) -> str | None:
        try:
            with socket.create_connection((ip, int(cam.get("port", 554))), timeout=0.6):
                return ip
        except OSError:
            return None

    found = []
    for prefix in local_subnets():
        log.info("掃描 %s.1-254 ...", prefix)
        with ThreadPoolExecutor(max_workers=64) as pool:
            found += [ip for ip in pool.map(open_port, (f"{prefix}.{i}" for i in range(1, 255))) if ip]
    table = arp_table()
    if not found:
        log.warning("區網內找不到開著 RTSP(554) 的裝置")
        return 1
    for ip in found:
        frame = Camera._read(rtsp_url(cam, ip))
        mac = table.get(ip, "?")
        if frame is None:
            log.info("%s  MAC=%s  有 RTSP，但帳密不對或抓不到畫面", ip, mac)
            continue
        name = f"scan_{ip.replace('.', '_')}.jpg"
        cv2.imwrite(str(base / name), frame)
        log.info("%s  MAC=%s  %dx%d  → %s", ip, mac, frame.shape[1], frame.shape[0], name)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Xmoto 等候計數器（店內電腦版）")
    ap.add_argument("--config", default="store-config.json")
    ap.add_argument("--scan", action="store_true")
    ap.add_argument("--once", action="store_true")
    ap.add_argument("--preview", action="store_true")
    ap.add_argument("--save-reference", metavar="檔名")
    ap.add_argument("--no-upload", action="store_true")
    ap.add_argument("--test-images", nargs=2, metavar=("室外圖", "洗車機圖"), help="用兩張圖片代替攝影機（測試用）")
    args = ap.parse_args()

    base = Path(args.config).resolve().parent
    os.chdir(base)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s",
                        handlers=[logging.StreamHandler(),
                                  logging.FileHandler(base / "store_counter.log", encoding="utf-8")])
    load_secrets_file(base / "secrets.env")
    cfg = json.loads(Path(args.config).read_text(encoding="utf-8"))

    if args.scan:
        return scan(cfg, base)

    q_info, m_info = cam_cfg(cfg, "queue"), cam_cfg(cfg, "machine")
    if args.test_images:
        q_cam, m_cam = Camera(source=args.test_images[0]), Camera(source=args.test_images[1])
    else:
        q_cam, m_cam = Camera(cam=q_info), Camera(cam=m_info)

    if args.save_reference:
        frame = m_cam.grab()
        if frame is None:
            log.error("抓不到洗車機攝影機的畫面")
            return 1
        cv2.imwrite(str(base / args.save_reference), frame)
        log.info("已存成 %s（%dx%d）", args.save_reference, frame.shape[1], frame.shape[0])
        return 0

    det = cfg.get("detection", {})
    q_cfg = {"detection": det, **cfg["queue"]}
    m_cfg = {"detection": det, "queue_zone": [[0, 0], [0.001, 0], [0.001, 0.001]], **cfg["machine"]}
    m_cfg["machine_zones"] = [{**z, "empty_references": [str(base / r) for r in z.get("empty_references", [])]}
                              for z in m_cfg.get("machine_zones", [])]
    q_counter, m_counter = Counter(q_cfg), Counter(m_cfg)
    align_ref = cv2.imread(str(base / cfg.get("machine_alignment_reference", "empty_lf_day.jpg")))
    machine_view = MachineView(align_ref) if align_ref is not None else None
    if machine_view is None:
        log.warning("沒有洗車機對齊用參考照片，只用 view_transform 校正")
    parked =ParkedFilter(cfg, state_file=str(base / "parked_tracks.json"))
    r2 = dict(cfg.get("r2", {}))
    r2["access_key_id"] = os.environ.get("R2_ACCESS_KEY_ID", r2.get("access_key_id", ""))
    r2["secret_access_key"] = os.environ.get("R2_SECRET_ACCESS_KEY", r2.get("secret_access_key", ""))
    publisher = Publisher({"r2": r2, "output": {"local_file": str(base / "status.json")}},
                          enabled=not (args.no_upload or args.preview))

    window = int(cfg.get("smoothing_samples", 3))
    history: deque[int] = deque(maxlen=window)
    m_history: deque[list[bool]] = deque(maxlen=window)
    interval = float(cfg.get("interval_seconds", 30))
    prior_gap = float(cfg.get("departure_gap_seconds", 2))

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
            # 室外抓兩張（間隔約 2 秒），用來判斷從洗車機斜坡出來的車（洗完在擦車，不算等待）
            q_prior = q_cam.grab()
            time.sleep(prior_gap)
            q_frame = q_cam.grab()
            m_frame = m_cam.grab()
            if q_frame is None or m_frame is None:
                fails += 1
                log.warning("抓不到畫面（室外=%s，洗車機=%s，連續 %d 次）",
                            q_frame is not None, m_frame is not None, fails)
            else:
                fails = 0
                cv2.imwrite(str(base / "last_queue.jpg"), q_frame)
                cv2.imwrite(str(base / "last_machine.jpg"), m_frame)
                q_frame = detection_view(q_frame, q_info)
                m_frame = (machine_view.align(m_frame, m_info) if machine_view is not None
                           else detection_view(m_frame, m_info))
                q_dets, _ = q_counter.detect(q_frame)
                m_dets, in_use = m_counter.detect(m_frame)
                if args.preview:
                    cv2.imwrite(str(base / "preview_queue.jpg"), q_counter.annotate(q_frame, q_dets))
                    cv2.imwrite(str(base / "preview_machine.jpg"), m_counter.annotate(m_frame, m_dets))
                    log.info("已輸出 preview：等候區 %d 台，洗車機使用中=%s，畫面變化=%s",
                             sum(d["counted"] for d in q_dets), in_use,
                             [None if s is None else round(s, 3) for s in m_counter.last_scores])
                    return 0
                m_history.append(in_use)
                machines = [{"name": m["name"], "inUse": sum(h[i] for h in m_history) * 2 > len(m_history)}
                            for i, m in enumerate(m_counter.machines)]
                busy = bool(machines and machines[0]["inUse"])
                now_t = time.time()
                if q_prior is not None:
                    earlier, _ = q_counter.detect(detection_view(q_prior, q_info))
                    mark_departures(earlier, q_dets, q_frame.shape[1], q_frame.shape[0])
                parked.update(q_dets, q_frame.shape[1], q_frame.shape[0], now=now_t)
                raw = sum(d["counted"] and not d["parked"] and not d["washed"] for d in q_dets)
                n_parked = sum(d["counted"] and d["parked"] for d in q_dets)
                n_washed = sum(d["counted"] and d["washed"] and not d["parked"] for d in q_dets)
                history.append(raw)
                count = int(round(statistics.median(history)))
                status = {"connected": True, "open": True, "count": count,
                          "machines": machines, "updatedAt": now_iso()}
                publisher.publish(status)
                log.info("等候 %d 台（停放 %d、洗完擦車 %d 台不算）→ 顯示 %d；洗車機=%s（變化 %s）",
                         raw, n_parked, n_washed, count, "使用中" if busy else "空閒",
                         [None if s is None else round(s, 3) for s in m_counter.last_scores])
        except Exception:
            fails += 1
            log.exception("執行錯誤（連續 %d 次），稍後重試", fails)
        if args.once:
            break
        time.sleep(max(1.0, interval - (time.monotonic() - started)))
    return 0


if __name__ == "__main__":
    sys.exit(main())
