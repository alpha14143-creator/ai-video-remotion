"""Blender 室內漫遊：照「路線設定檔」排鏡頭、打燈，輸出關鍵畫面與預覽影片。

在 Blender 背景執行：
  blender.exe -b -P blender_漫遊.py -- 路線.json [--只出關鍵畫面] [--品質 預覽|正式]

路線.json 範例：
{
  "模型": "C:/.../1F.obj",            # OBJ（用 fbx轉obj.py 轉出）或 .blend
  "輸出": "C:/.../05_Blender/預覽",
  "比例": "9:16",                     # 9:16 或 16:9
  "fps": 24,
  "色溫K": 3000,                      # 室內燈；0 = 不開燈
  "時段": "中午",                     # 清晨／中午／午後／黃昏／晚上（決定日光強弱與顏色）
  "眼高": 1.5,                        # 沒寫 z 時用這個高度（公尺）
  "鏡頭mm": 16,
  "關鍵點": [                          # t 秒、pos 相機位置 [x,y(,z)]、look 看向的點 [x,y(,z)]、name 選填
    {"t": 0, "pos": [7.6, 1.2], "look": [10, 4.6, 0.9], "name": "玄關"},
    {"t": 4, "pos": [8.2, 2.6], "look": [9.3, -0.2, 0.9], "name": "客廳電視牆"},
    {"t": 4.05, "pos": [15, 2.6], "look": [17, 0.8, 0.9], "name": "廚房", "切": true}
  ],
  "燈": [[9, 3], [13, 2], [16, 1.5]]  # 選填：室內燈位置 [x,y]，沒寫就平均分布
}
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
CFG = json.load(open(argv[0], encoding="utf-8"))
ONLY_KEYS = "--只出關鍵畫面" in argv
FINAL = "--品質" in argv and argv[argv.index("--品質") + 1] == "正式"
OUT = CFG["輸出"]
os.makedirs(OUT, exist_ok=True)


def kelvin_rgb(k):
    t = k / 100
    if t <= 66:
        r, g = 255, 99.47 * math.log(t) - 161.12
        b = 0 if t <= 19 else 138.52 * math.log(t - 10) - 305.04
    else:
        r, g, b = 329.7 * (t - 60) ** -0.1332, 288.12 * (t - 60) ** -0.0755, 255
    return tuple(max(0, min(255, v)) / 255 for v in (r, g, b))


# ---------- 場景 ----------
model = CFG["模型"]
if model.lower().endswith(".blend"):
    bpy.ops.wm.open_mainfile(filepath=model)
    for o in [o for o in bpy.data.objects if o.type in ("LIGHT", "CAMERA")]:
        bpy.data.objects.remove(o)
else:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.wm.obj_import(filepath=model)
sc = bpy.context.scene
meshes = [o for o in sc.objects if o.type == "MESH"]
mn = Vector((1e9,) * 3)
mx = Vector((-1e9,) * 3)
for o in meshes:
    for c in o.bound_box:
        w = o.matrix_world @ Vector(c)
        mn = Vector(map(min, mn, w))
        mx = Vector(map(max, mx, w))
floor = CFG.get("地板高", 0.0)
print("模型範圍", [round(v, 2) for v in mn], [round(v, 2) for v in mx])

# ---------- 算圖設定 ----------
sc.render.engine = "BLENDER_EEVEE"
ee = sc.eevee
for attr, val in (("taa_render_samples", 64 if FINAL else 16), ("use_raytracing", True), ("use_shadows", True)):
    if hasattr(ee, attr):
        setattr(ee, attr, val)
try:
    sc.view_settings.view_transform = "AgX"
    sc.view_settings.look = "AgX - Medium High Contrast"
except TypeError:
    pass
sc.view_settings.exposure = CFG.get("曝光", 0.0)
w, h = (1080, 1920) if CFG.get("比例", "9:16") == "9:16" else (1920, 1080)
pct = 100 if FINAL else 50
sc.render.resolution_x, sc.render.resolution_y, sc.render.resolution_percentage = w, h, pct
fps = int(CFG.get("fps", 24))
sc.render.fps = fps

# ---------- 燈光 ----------
TIME = {  # 日光強度、顏色（K）、天空亮度、太陽高度角
    "清晨": (2.0, 6500, 0.6, 12), "中午": (4.5, 5600, 1.0, 60), "午後": (3.5, 4800, 0.8, 35),
    "黃昏": (2.5, 2800, 0.4, 8), "晚上": (0.0, 6500, 0.05, -10),
}
sun_e, sun_k, sky, elev = TIME.get(CFG.get("時段", "中午"), TIME["中午"])
world = bpy.data.worlds.new("天空")
sc.world = world
world.use_nodes = True
bg = world.node_tree.nodes["Background"]
bg.inputs[0].default_value = (*kelvin_rgb(7500 if sky > 0.2 else 9000), 1)
bg.inputs[1].default_value = sky
if sun_e > 0:
    sun = bpy.data.objects.new("太陽", bpy.data.lights.new("太陽", "SUN"))
    sun.data.energy = sun_e
    sun.data.color = kelvin_rgb(sun_k)
    sun.data.angle = math.radians(2)
    sun.rotation_euler = (math.radians(90 - elev), 0, math.radians(CFG.get("太陽方位", 200)))
    sc.collection.objects.link(sun)
K = int(CFG.get("色溫K", 3000))
ceil = floor + CFG.get("天花板高", 2.7)
if K:
    spots = CFG.get("燈") or [[mn.x + (mx.x - mn.x) * (i + 0.5) / 4, mn.y + (mx.y - mn.y) * (j + 0.5) / 2] for i in range(4) for j in range(2)]
    for i, (x, y) in enumerate(spots):
        L = bpy.data.objects.new(f"室內燈{i}", bpy.data.lights.new(f"室內燈{i}", "AREA"))
        L.data.energy = CFG.get("燈瓦數", 120)
        L.data.size = 1.2
        L.data.color = kelvin_rgb(K)
        L.location = (x, y, ceil - 0.05)
        sc.collection.objects.link(L)

# ---------- 鏡頭路線 ----------
eye = CFG.get("眼高", 1.5)
keys = CFG["關鍵點"]
cam = bpy.data.objects.new("鏡頭", bpy.data.cameras.new("鏡頭"))
sc.collection.objects.link(cam)
cam.data.lens = CFG.get("鏡頭mm", 16)
cam.data.sensor_fit = "AUTO"
cam.data.clip_start = 0.05
tgt = bpy.data.objects.new("看向", None)
sc.collection.objects.link(tgt)
tr = cam.constraints.new("TRACK_TO")
tr.target = tgt
tr.track_axis = "TRACK_NEGATIVE_Z"
tr.up_axis = "UP_Y"
sc.camera = cam


def p3(p, z):
    return Vector((p[0], p[1], floor + (p[2] if len(p) > 2 else z)))


for k in keys:
    f = 1 + round(k["t"] * fps)
    cam.location = p3(k["pos"], eye)
    cam.keyframe_insert("location", frame=f)
    tgt.location = p3(k["look"], 1.0)
    tgt.keyframe_insert("location", frame=f)
def fcurves(ob):
    a = ob.animation_data.action
    if hasattr(a, "fcurves"):
        return list(a.fcurves)
    out = []  # Blender 4.4 以後的分層動作
    for ly in a.layers:
        for st in ly.strips:
            for cb in st.channelbags:
                out += list(cb.fcurves)
    return out


# 「切": true 的關鍵點＝硬切：前一點停住，到這一點直接跳過去（例如穿不過的玻璃隔間）
cut_frames = [1 + round(keys[i - 1]["t"] * fps) for i in range(1, len(keys)) if keys[i].get("切")]
for ob in (cam, tgt):
    for fc in fcurves(ob):
        for kp in fc.keyframe_points:
            kp.interpolation = "CONSTANT" if round(kp.co[0]) in cut_frames else "BEZIER"
sc.frame_start = 1
sc.frame_end = 1 + round(keys[-1]["t"] * fps)

# ---------- 輸出 ----------
sc.render.image_settings.file_format = "PNG"
for i, k in enumerate(keys):
    sc.frame_set(1 + round(k["t"] * fps))
    sc.render.filepath = os.path.join(OUT, f"關鍵_{i + 1:02d}_{k.get('name', '')}.png")
    bpy.ops.render.render(write_still=True)
if not ONLY_KEYS:
    sc.render.image_settings.file_format = "JPEG"
    sc.render.image_settings.quality = 90
    sc.render.filepath = os.path.join(OUT, "frames", "f_")
    bpy.ops.render.render(animation=True)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, "漫遊.blend"))
print("完成", OUT, "影格", sc.frame_end, "fps", fps)
