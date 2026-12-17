"""把 SketchUp 匯出的「文字格式 FBX」轉成 Blender 讀得到的 OBJ＋MTL。

Blender 5.x 不能匯入 ASCII FBX，SketchUp 有時會匯出這種格式。
用 assimp_py（pip install assimp_py）讀 FBX，把所有物件套好位置後寫成一個 OBJ。
貼圖路徑改成「貼圖資料夾\\檔名」，貼圖資料夾預設是 FBX 旁邊、同名的資料夾（例：1F.fbx → 1F\\）。

用法：
  python -X utf8 fbx轉obj.py 1F.fbx [--out 1F.obj] [--貼圖 1F] [--單位 auto|m|cm|mm|inch]
"""
import argparse
import os
import sys
from array import array

import assimp_py as A

SCALE = {"m": 1.0, "cm": 0.01, "mm": 0.001, "inch": 0.0254}


def floats(mv):
    """assimp_py 的 memoryview → 平坦的 float 陣列。"""
    b = mv.tobytes() if isinstance(mv, memoryview) else bytes(mv)
    out = array("f")
    out.frombytes(b)
    return out


def ints(mv):
    b = mv.tobytes() if isinstance(mv, memoryview) else bytes(mv)
    out = array("I")
    out.frombytes(b)
    return out


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    ap = argparse.ArgumentParser(description="ASCII FBX → OBJ（給 Blender 用）")
    ap.add_argument("fbx")
    ap.add_argument("--out")
    ap.add_argument("--貼圖", dest="tex", help="貼圖資料夾（相對於輸出的 OBJ），預設是 FBX 同名資料夾")
    ap.add_argument("--單位", dest="unit", default="auto", choices=["auto", *SCALE])
    a = ap.parse_args()
    src = os.path.abspath(a.fbx)
    out = os.path.abspath(a.out or os.path.splitext(src)[0] + ".obj")
    tex = a.tex or os.path.splitext(os.path.basename(src))[0]
    flags = A.Process_Triangulate | A.Process_PreTransformVertices | A.Process_JoinIdenticalVertices
    if src.isascii():
        sc = A.import_file(src, flags)
    else:
        # assimp 在 Windows 打不開中文路徑：先複製到全英文的暫存資料夾再讀
        import shutil
        import tempfile
        with tempfile.TemporaryDirectory(prefix="fbx2obj_") as tmp:
            if not tmp.isascii():
                tmp = tempfile.mkdtemp(prefix="fbx2obj_", dir=os.path.splitdrive(src)[0] + os.sep)
            p = os.path.join(tmp, "model.fbx")
            shutil.copyfile(src, p)
            sc = A.import_file(p, flags)
    meshes = list(sc.meshes)
    # 量整體大小決定單位：室內一層樓通常 5～40 公尺
    lo = [1e18] * 3
    hi = [-1e18] * 3
    vlist = []
    for m in meshes:
        v = floats(m.vertices)
        vlist.append(v)
        for k in range(3):
            col = v[k::3]
            if col:
                lo[k] = min(lo[k], min(col))
                hi[k] = max(hi[k], max(col))
    span = max(h - l for h, l in zip(hi, lo))
    if a.unit == "auto":
        unit = "m" if span < 200 else "cm" if span < 20000 else "mm"
    else:
        unit = a.unit
    s = SCALE[unit]
    print(f"物件 {len(meshes)}、材質 {len(sc.materials)}、最大邊長 {span:.1f}（判斷單位：{unit}，換算後 {span * s:.2f} 公尺）")

    mtl = os.path.splitext(out)[0] + ".mtl"
    names = []
    missing = set()
    tex_dir = os.path.join(os.path.dirname(out), tex)
    with open(mtl, "w", encoding="utf-8") as f:
        for i, mat in enumerate(sc.materials):
            name = f"m{i:03d}_" + "".join(c if c.isalnum() or c in "_-" else "_" for c in str(mat.get("NAME", "")))[:60]
            names.append(name)
            kd = mat.get("COLOR_DIFFUSE") or [0.8, 0.8, 0.8]
            f.write(f"newmtl {name}\nKd {kd[0]:.4f} {kd[1]:.4f} {kd[2]:.4f}\nKs 0.05 0.05 0.05\nNs 20\n")
            op = mat.get("OPACITY", 1.0)
            if op is not None and op < 0.999:
                f.write(f"d {op:.3f}\n")
            texs = (mat.get("TEXTURES") or {}).get(A.TextureType_DIFFUSE) or (mat.get("TEXTURES") or {}).get(1)
            if texs:
                base = os.path.basename(str(texs[0]).replace("\\", "/"))
                f.write(f"map_Kd {tex}/{base}\n")
                if not os.path.exists(os.path.join(tex_dir, base)):
                    missing.add(base)
            f.write("\n")

    vo = to = no = 0
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(f"# 由 fbx轉obj.py 從 {os.path.basename(src)} 轉出，單位公尺，Y 軸朝上（Blender 匯入 OBJ 會自動轉成 Z 朝上）\nmtllib {os.path.basename(mtl)}\n")
        for mi, m in enumerate(meshes):
            v = vlist[mi]
            n = floats(m.normals) if m.normals is not None and len(m.normals) else array("f")
            uv = floats(m.texcoords[0]) if m.texcoords else array("f")
            uvc = m.num_uv_components[0] if m.texcoords else 0
            idx = ints(m.indices)
            nv = len(v) // 3
            f.write(f"o {mi:04d}_{''.join(c if c.isalnum() else '_' for c in str(m.name))[:40]}\nusemtl {names[m.material_index]}\n")
            # FBX（SketchUp）是 Y 朝上；Blender 匯入 OBJ 預設會把 Y 朝上轉成 Z 朝上，所以這裡維持 Y 朝上
            f.write("".join(f"v {v[3 * j] * s:.4f} {v[3 * j + 1] * s:.4f} {v[3 * j + 2] * s:.4f}\n" for j in range(nv)))
            if uvc:
                step = uvc
                f.write("".join(f"vt {uv[step * j]:.5f} {uv[step * j + 1]:.5f}\n" for j in range(nv)))
            if len(n) == len(v):
                f.write("".join(f"vn {n[3 * j]:.4f} {n[3 * j + 1]:.4f} {n[3 * j + 2]:.4f}\n" for j in range(nv)))
            hasn = len(n) == len(v)
            for t in range(0, len(idx) - 2, 3):
                ids = idx[t:t + 3]
                if hasn and uvc:
                    f.write("f " + " ".join(f"{vo + k + 1}/{to + k + 1}/{no + k + 1}" for k in ids) + "\n")
                elif uvc:
                    f.write("f " + " ".join(f"{vo + k + 1}/{to + k + 1}" for k in ids) + "\n")
                elif hasn:
                    f.write("f " + " ".join(f"{vo + k + 1}//{no + k + 1}" for k in ids) + "\n")
                else:
                    f.write("f " + " ".join(f"{vo + k + 1}" for k in ids) + "\n")
            vo += nv
            to += nv if uvc else 0
            no += nv if hasn else 0
    print(f"已寫出 {out}（{os.path.getsize(out) / 1e6:.1f} MB）與 {os.path.basename(mtl)}，頂點 {vo}")
    print(f"貼圖資料夾：{tex_dir}，找不到的貼圖 {len(missing)} 張" + (f"：{sorted(missing)[:5]}" if missing else ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
