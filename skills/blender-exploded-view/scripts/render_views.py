"""高质量渲染（Cycles）：装好的样子 + 爆炸图，固定几个角度，用来和实物照片同角度对比，也可以当展示页封面。

用法：blender -b 模型输出目录/model.blend -P render_views.py -- 模型输出目录 [视角...] [--samples 128] [--size 1600] [--transparent]
  视角：iso front side top back exploded（默认 iso front side exploded）；也可以写 az,el（方位角, 仰角，度），例如 35,20
  照片对比时，先估出照片的拍摄角度（正面偏多少度、俯视多少度），用 az,el 渲染同一个角度。
"""
import json
import math
import os
import sys

import bpy
from mathutils import Vector

a = sys.argv[sys.argv.index("--") + 1:]
out = os.path.abspath(a[0])
opt = lambda k, d: type(d)(a[a.index(k) + 1]) if k in a else d
samples, size, transparent = opt("--samples", 128), opt("--size", 1600), "--transparent" in a
DIR = {"iso": (35, 22), "front": (0, 8), "side": (90, 8), "top": (0, 89), "back": (180, 15), "exploded": (35, 24)}
views = [x for x in a[1:] if x in DIR or ("," in x and not x.startswith("--"))] or ["iso", "front", "side", "exploded"]
info = json.load(open(os.path.join(out, "parts.json"), encoding="utf-8"))
scene = bpy.context.scene
MM = 0.001

# ---------- 渲染设置：Cycles、降噪、Filmic/AgX ----------
scene.render.engine = "CYCLES"
scene.cycles.samples = samples
scene.cycles.use_denoising = True
try:
    scene.cycles.device = "GPU"
except Exception:
    pass
scene.render.resolution_x = scene.render.resolution_y = size
scene.render.film_transparent = transparent
scene.view_settings.view_transform = "AgX" if "AgX" in [i.identifier for i in scene.view_settings.bl_rna.properties["view_transform"].enum_items] else "Filmic"
scene.view_settings.look = "None"

# ---------- 棚拍灯光：主光、补光、轮廓光 + 浅灰渐变背景 + 接阴影的地面 ----------
parts = [o for o in scene.objects if o.type == "MESH"]
lo = Vector((min((o.matrix_world @ Vector(c)).x for o in parts for c in o.bound_box), min((o.matrix_world @ Vector(c)).y for o in parts for c in o.bound_box), min((o.matrix_world @ Vector(c)).z for o in parts for c in o.bound_box)))
hi = Vector((max((o.matrix_world @ Vector(c)).x for o in parts for c in o.bound_box), max((o.matrix_world @ Vector(c)).y for o in parts for c in o.bound_box), max((o.matrix_world @ Vector(c)).z for o in parts for c in o.bound_box)))
R = (hi - lo).length
c0 = (lo + hi) / 2
world = bpy.data.worlds.new("studio")
world.use_nodes = True
nt = world.node_tree
bg = next((n for n in nt.nodes if n.type == "BACKGROUND"), None) or nt.nodes.new("ShaderNodeBackground")
wo = next((n for n in nt.nodes if n.type == "OUTPUT_WORLD"), None) or nt.nodes.new("ShaderNodeOutputWorld")
nt.links.new(bg.outputs[0], wo.inputs[0])
bg.inputs[0].default_value = (0.82, 0.83, 0.85, 1)
bg.inputs[1].default_value = 0.6
scene.world = world
for name, d, e, ang in (("key", (0.7, -0.9, 1.1), 3.2, 8), ("fill", (-1.1, -0.5, 0.45), 1.1, 25), ("rim", (-0.3, 1.0, 0.9), 2.2, 5)):
    L = bpy.data.objects.new(name, bpy.data.lights.new(name, "SUN"))       # 平行光：亮度和模型大小无关（毫米级小零件也不会过曝）
    L.data.energy = e
    L.data.angle = math.radians(ang)                                          # 角度越大影子越软
    L.rotation_euler = (-Vector(d)).to_track_quat("-Z", "Y").to_euler()
    scene.collection.objects.link(L)
bpy.ops.mesh.primitive_plane_add(size=R * 30, location=(c0.x, c0.y, lo.z - 0.0001))
floor = bpy.context.active_object
floor.is_shadow_catcher = True
cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
cam.data.lens = 85
scene.collection.objects.link(cam)
scene.camera = cam
home = {o.name: o.location.copy() for o in parts}
ex = {p["id"]: Vector((p["explode"][0] * MM, -p["explode"][2] * MM, p["explode"][1] * MM)) for p in info["parts"]}


def shoot(name, az, el, exploded=False):
    for o in parts:
        o.location = home[o.name] + (ex.get(o.name, Vector()) if exploded else Vector())
    bpy.context.view_layer.update()
    pts = [o.matrix_world @ Vector(c) for o in parts for c in o.bound_box]
    lo_ = Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi_ = Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    c, r = (lo_ + hi_) / 2, (hi_ - lo_).length / 2
    floor.location.z = lo_.z - 0.0001
    A, E = math.radians(az), math.radians(el)
    d = Vector((math.sin(A) * math.cos(E), -math.cos(A) * math.cos(E), math.sin(E)))     # three 的正面 +Z = Blender 的 −Y
    dist = r / math.sin(cam.data.angle / 2) * 1.05
    cam.location = c + d * dist
    cam.rotation_euler = (-d).to_track_quat("-Z", "Y").to_euler()
    cam.data.clip_start, cam.data.clip_end = dist * 0.01, dist * 10
    scene.render.filepath = os.path.join(out, f"render_{name}.png")
    bpy.ops.render.render(write_still=True)
    print("RENDER", scene.render.filepath)


for v in views:
    if "," in v:
        az, el = map(float, v.split(","))
        shoot(f"az{int(az)}_el{int(el)}", az, el)
    else:
        shoot(v, *DIR[v], exploded=(v == "exploded"))
