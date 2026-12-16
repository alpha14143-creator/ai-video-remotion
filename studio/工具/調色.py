"""平面圖變實景用：把圖片或影片調成老闆選的「時段＋燈光色溫」，或對齊「風格參考圖」的色調。

圖片階段和影片後製用同一套數值，老闆在 App 看到的圖片顏色，就是影片最後會調成的顏色。

  python 調色.py --in 空間_客廳.png --out 空間_客廳_調色.png --時段 黃昏 --色溫 2700
  python 調色.py --in 段1.mp4 --out 段1_調色.mp4 --參考 風格參考.jpg [--強度 0.8]
  python 調色.py --in 段1.mp4 --out 段1_調色.mp4 --參考 風格參考.jpg --時段 晚上 --色溫 3000

做法：
- 時段／色溫：ffmpeg 的 colortemperature＋eq（輕度，AI 已照提示詞打光，這裡只是統一色調）。
- 參考圖：在 Lab 色彩空間把畫面的平均與對比對齊參考圖（Reinhard 色彩轉移），做成 3D LUT（.cube），
  再用 ffmpeg lut3d 套用；影片整支用同一個 LUT，不會一格一格閃爍。
需要：ffmpeg、ffprobe 在 PATH；Python 套件 numpy、Pillow。
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
import tempfile

import numpy as np
from PIL import Image

# 時段 → (畫面白平衡 K, 亮度, 飽和度, 對比)；6500 是不偏色
TIMES = {
    "清晨": (7200, -0.02, 0.95, 1.00),
    "中午": (6500, 0.02, 1.00, 1.03),
    "午後": (6000, 0.00, 1.03, 1.02),
    "黃昏": (4800, -0.04, 1.08, 1.04),
    "晚上": (5600, -0.08, 0.95, 1.06),
}
VIDEO = (".mp4", ".mov", ".webm", ".mkv")


def run(cmd: list[str]) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if r.returncode != 0:
        raise SystemExit("ffmpeg 失敗：\n" + r.stderr[-1500:])


# ---------- sRGB <-> Lab ----------
def _lin(c):
    return np.where(c <= 0.04045, c / 12.92, ((c + 0.055) / 1.055) ** 2.4)


def _gam(c):
    c = np.clip(c, 0, 1)
    return np.where(c <= 0.0031308, c * 12.92, 1.055 * c ** (1 / 2.4) - 0.055)


M = np.array([[0.4124, 0.3576, 0.1805], [0.2126, 0.7152, 0.0722], [0.0193, 0.1192, 0.9505]])
WHITE = np.array([0.95047, 1.0, 1.08883])


def rgb2lab(rgb):
    xyz = _lin(rgb) @ M.T / WHITE
    f = np.where(xyz > 0.008856, np.cbrt(xyz), 7.787 * xyz + 16 / 116)
    return np.stack([116 * f[..., 1] - 16, 500 * (f[..., 0] - f[..., 1]), 200 * (f[..., 1] - f[..., 2])], -1)


def lab2rgb(lab):
    fy = (lab[..., 0] + 16) / 116
    f = np.stack([fy + lab[..., 1] / 500, fy, fy - lab[..., 2] / 200], -1)
    xyz = np.where(f ** 3 > 0.008856, f ** 3, (f - 16 / 116) / 7.787) * WHITE
    return _gam(xyz @ np.linalg.inv(M).T)


def stats(path: str):
    im = Image.open(path).convert("RGB")
    im.thumbnail((512, 512))
    lab = rgb2lab(np.asarray(im, dtype=np.float64) / 255).reshape(-1, 3)
    return lab.mean(0), lab.std(0) + 1e-6


def frame(video: str, out: str) -> None:
    d = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", video],
                       capture_output=True, text=True).stdout.strip()
    t = max(0.0, float(d or 0) / 2)
    run(["ffmpeg", "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", video, "-frames:v", "1", out])


def make_lut(src_img: str, ref_img: str, strength: float, path: str, n: int = 33) -> None:
    sm, ss = stats(src_img)
    rm, rs = stats(ref_img)
    g = np.linspace(0, 1, n)
    b, gg, r = np.meshgrid(g, g, g, indexing="ij")  # .cube：R 變化最快
    rgb = np.stack([r, gg, b], -1).reshape(-1, 3)
    lab = rgb2lab(rgb)
    moved = (lab - sm) * (rs / ss) + rm
    lab = lab + (moved - lab) * strength
    out = lab2rgb(lab)
    with open(path, "w", encoding="ascii") as f:
        f.write(f"LUT_3D_SIZE {n}\n")
        for v in out:
            f.write(f"{v[0]:.6f} {v[1]:.6f} {v[2]:.6f}\n")


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="平面圖變實景調色（時段、燈光色溫、參考圖）")
    ap.add_argument("--in", dest="src", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--時段", choices=list(TIMES))
    ap.add_argument("--色溫", type=int, help="室內燈光色溫 K（1800～10000，可自訂），不開燈就不要帶")
    ap.add_argument("--參考", help="風格參考圖：把色調對齊這張")
    ap.add_argument("--強度", type=float, default=0.8, help="對齊參考圖的強度 0～1（預設 0.8）")
    a = ap.parse_args()
    if not (a.時段 or a.色溫 or a.參考):
        raise SystemExit("至少要帶 --時段、--色溫、--參考 其中一個")
    is_video = a.src.lower().endswith(VIDEO)
    filters = []
    tmp = tempfile.mkdtemp(prefix="grade_")
    if a.參考:
        probe = a.src
        if is_video:
            probe = os.path.join(tmp, "frame.png")
            frame(a.src, probe)
        lut = os.path.join(tmp, "ref.cube")
        make_lut(probe, a.參考, max(0.0, min(1.0, a.強度)), lut)
        filters.append("lut3d=file='" + lut.replace("\\", "/").replace(":", "\\:") + "'")
    if a.時段 or a.色溫:
        k, br, sa, co = TIMES.get(a.時段 or "中午")
        if a.色溫:  # 室內燈越黃，畫面整體再偏暖一點（燈光影響約三成）
            k = round(k * 0.7 + max(1800, min(10000, a.色溫)) * 0.3)
        filters.append(f"colortemperature=temperature={k}:mix=0.6")
        filters.append(f"eq=brightness={br}:saturation={sa}:contrast={co}")
    cmd = ["ffmpeg", "-y", "-v", "error", "-i", a.src, "-vf", ",".join(filters)]
    if is_video:
        cmd += ["-c:v", "libx264", "-preset", "veryfast", "-crf", "18", "-pix_fmt", "yuv420p", "-c:a", "copy"]
    else:
        cmd += ["-frames:v", "1"]
    run(cmd + [a.out])
    print(f"✅ 已調色：{a.out}（{'、'.join(x for x in [a.時段, f'{a.色溫}K' if a.色溫 else '', '參考圖' if a.參考 else ''] if x)}）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
