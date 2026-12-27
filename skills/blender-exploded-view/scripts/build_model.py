"""零件描述文件（spec.json）→ Blender 精细建模 → model.glb + parts.json + model.blend

用法：blender -b --factory-startup -P build_model.py -- spec.json 输出目录
  （Blender 路径：setup_env.sh 写在 ~/.config/blender-exploded-view/blender_path）

坐标约定（和网页 three.js 一致）：毫米，Y 朝上，产品正面朝 +Z，地面 y = 0，左右居中。脚本里换成 Blender 的米、Z 朝上，导出 glb 时再换回 Y 朝上。
每个零件导出成一个节点，节点名 = 零件 id，原点在零件包围盒中心（或 pivot），网页按 parts.json 里的爆炸方向挪它。
格式说明见 references/spec-format.md。形状（prims）一览：
  box      size [x,y,z]、bevel、bevel_seg
  cyl      r、h、axis(x/y/z)、r2（锥台）、r_in（空心管）、seg、bevel
  lathe    profile [[半径, 高度], ...]（沿 axis 旋转一圈；phi 只转一部分）
  torus    R、r、axis
  sphere   r、scale [sx,sy,sz]
  extrude  shape [[x,y],...]、holes [[[x,y],...], ...]、depth、round（拐角圆角）、edge（棱边圆角，真圆弧）
  gear     teeth、module、depth、bore、hub_r、hub_h（渐开线直齿轮）
  tube     points [[x,y,z],...]、r、smooth（线缆、管子；smooth=true 走样条曲线）
  loft     axis、sections [[t, c1, c2, 宽, 高, 方度n], ...]（机壳、把手这类曲面）
  bolt     d、l、head(hex/socket/pan/flat)、drive(phillips/hex/slot/none)、thread（画螺纹）
  text     text、size、depth、font（字体文件；中文要给中文字体）、align
  mesh     file（stl/obj/ply/glb）、scale（文件单位换成毫米的倍数，米制 STL 写 1000）、max_tris
  decal    image（png）、size [宽,高]（贴在 +Z 面上的印刷面板）
  array    count、step、rot_step、item {形状}
每个形状都可以写 pos、rot（three 的 XYZ 欧拉角，度）、mat，以及 cut: [形状...]（布尔挖掉：孔、槽、沉孔）。
"""
import json
import math
import os
import sys

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

args = sys.argv[sys.argv.index("--") + 1:]
spec_path, out_dir = os.path.abspath(args[0]), os.path.abspath(args[1])
os.makedirs(out_dir, exist_ok=True)
spec = json.load(open(spec_path, encoding="utf-8"))
BASE = os.path.dirname(spec_path)
MM = 0.001
C = Matrix(((1, 0, 0), (0, 0, -1), (0, 1, 0))).to_4x4()   # three（Y 上）→ Blender（Z 上）
bpy.ops.wm.read_factory_settings(use_empty=True)
scene = bpy.context.scene
scene.unit_settings.system = "METRIC"


def v3(p):
    return Vector((p[0] * MM, p[1] * MM, p[2] * MM))


def rot_three(deg):
    """three 的 XYZ 欧拉角 = 矩阵 Rx·Ry·Rz，等于 mathutils 的 'ZYX' 顺序"""
    return Euler([math.radians(a) for a in (deg or [0, 0, 0])], "ZYX").to_matrix().to_4x4()


def place(pos=None, rot=None):
    return C @ Matrix.Translation(v3(pos or [0, 0, 0])) @ rot_three(rot)


def fpath(p):
    return p if os.path.isabs(p) else os.path.join(BASE, p)


# ---------------- 材质（PBR，导出成 glTF 的 KHR 扩展） ----------------
def srgb_to_lin(h):
    h = h.lstrip("#")
    s = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in s]


PRESETS = {
    "aluminum": {"color": "#c8cbd0", "metal": 1, "rough": 0.32}, "anodized_black": {"color": "#26272a", "metal": 0.85, "rough": 0.38},
    "steel": {"color": "#a8acb2", "metal": 1, "rough": 0.28}, "chrome": {"color": "#e8e9ec", "metal": 1, "rough": 0.06},
    "brass": {"color": "#c9a24a", "metal": 1, "rough": 0.3}, "copper": {"color": "#c9774a", "metal": 1, "rough": 0.3},
    "plastic_black": {"color": "#1d1e21", "rough": 0.45}, "plastic_white": {"color": "#eeeeec", "rough": 0.42},
    "abs_grey": {"color": "#8d9096", "rough": 0.5}, "rubber": {"color": "#141414", "rough": 0.9},
    "pcb_green": {"color": "#1f5d36", "rough": 0.35, "clearcoat": 0.6}, "pcb_black": {"color": "#18191b", "rough": 0.3, "clearcoat": 0.6},
    "glass": {"color": "#e8f1f8", "rough": 0.03, "transmission": 1}, "smoke": {"color": "#2e2b30", "rough": 0.2, "alpha": 0.82},
    "wood": {"color": "#b78a5c", "rough": 0.6}, "fabric": {"color": "#5a5d63", "rough": 0.95, "sheen": 0.6},
}
MATS = {}


def material(name):
    if name in MATS:
        return MATS[name]
    d = {**PRESETS.get(name, {"color": "#888888"}), **spec.get("materials", {}).get(name, {})}
    if "preset" in d:
        d = {**PRESETS[d["preset"]], **d}
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes["Principled BSDF"]
    b.inputs["Base Color"].default_value = (*srgb_to_lin(d["color"]), 1)
    b.inputs["Metallic"].default_value = float(d.get("metal", 0))
    b.inputs["Roughness"].default_value = float(d.get("rough", 0.5))
    if d.get("alpha", 1) < 1:
        b.inputs["Alpha"].default_value = d["alpha"]
        m.surface_render_method = "BLENDED"
    if d.get("emit"):
        b.inputs["Emission Color"].default_value = (*srgb_to_lin(d["emit"]), 1)
        b.inputs["Emission Strength"].default_value = d.get("emit_strength", 2.0)
    for key, inp in (("clearcoat", "Coat Weight"), ("sheen", "Sheen Weight"), ("transmission", "Transmission Weight"), ("aniso", "Anisotropic")):
        if d.get(key):
            b.inputs[inp].default_value = d[key]
    if d.get("clearcoat"):
        b.inputs["Coat Roughness"].default_value = d.get("clearcoat_rough", 0.06)
    if d.get("ior"):
        b.inputs["IOR"].default_value = d["ior"]
    if d.get("image"):
        t = m.node_tree.nodes.new("ShaderNodeTexImage")
        t.image = bpy.data.images.load(fpath(d["image"]))
        m.node_tree.links.new(t.outputs["Color"], b.inputs["Base Color"])
    MATS[name] = m
    return m


# ---------------- 基本工具 ----------------
def link(name, data):
    o = bpy.data.objects.new(name, data)
    scene.collection.objects.link(o)
    return o


def from_bm(name, bm, mat):
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = link(name, me)
    me.materials.append(mat)
    return o


def select_only(o):
    for x in scene.objects:
        x.select_set(False)
    o.select_set(True)
    bpy.context.view_layer.objects.active = o


def apply_mod(o, mod):
    select_only(o)
    bpy.ops.object.modifier_apply(modifier=mod.name)


def bevel(o, w, seg=3, angle=40):
    """棱边倒圆：真实零件没有绝对锐利的边，加 0.2–1 mm 的小圆角，打光以后才有高光线条"""
    if not w:
        return
    m = o.modifiers.new("bevel", "BEVEL")
    m.width, m.segments, m.limit_method, m.angle_limit = w * MM, seg, "ANGLE", math.radians(angle)
    m.harden_normals = True
    m.use_clamp_overlap = True
    apply_mod(o, m)


def smooth(o, angle=32):
    me = o.data
    if hasattr(me, "shade_smooth_by_angle"):
        me.shade_smooth_by_angle(angle=math.radians(angle))
    else:
        for f in me.polygons:
            f.use_smooth = True


def to_mesh(o):
    select_only(o)
    bpy.ops.object.convert(target="MESH")
    return bpy.context.view_layer.objects.active


def join(objs, name):
    objs = [o for o in objs if o]
    for o in objs:
        if o.type == "MESH" and not o.data.uv_layers:
            o.data.uv_layers.new(name="UVMap")
    for x in scene.objects:
        x.select_set(False)
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    if len(objs) > 1:
        bpy.ops.object.join()
    o = bpy.context.view_layer.objects.active
    o.name = o.data.name = name
    return o


AXIS = {"y": Matrix.Identity(4), "x": Matrix.Rotation(-math.pi / 2, 4, "Z"), "z": Matrix.Rotation(math.pi / 2, 4, "X")}


def rounded(pts, r, n=8):
    """多边形拐角换成半径 r 的圆弧"""
    if not r:
        return [tuple(p) for p in pts]
    out, k = [], len(pts)
    for i in range(k):
        p0, p1, p2 = Vector(pts[i - 1]), Vector(pts[i]), Vector(pts[(i + 1) % k])
        d0, d1 = (p0 - p1).normalized(), (p2 - p1).normalized()
        a = d0.angle(d1, 0)
        if a < 1e-3 or a > math.pi - 1e-3:
            out.append(tuple(p1))
            continue
        t = min(r / math.tan(a / 2), (p0 - p1).length * 0.49, (p2 - p1).length * 0.49)
        A, B = p1 + d0 * t, p1 + d1 * t
        for j in range(n + 1):
            u = j / n
            q = A * (1 - u) ** 2 + p1 * 2 * u * (1 - u) + B * u * u
            out.append((q.x, q.y))
    return out


def circle(cx, cy, r, n=48):
    return [(cx + r * math.cos(2 * math.pi * i / n), cy + r * math.sin(2 * math.pi * i / n)) for i in range(n)]


def profile_obj(name, contours, depth, edge=0.0, mat=None):
    """平面轮廓（第一圈是外形，后面的是孔）→ 沿 Z 拉伸、居中。用曲线填充做，孔自动挖空；edge 给棱边一个真圆弧"""
    cu = bpy.data.curves.new(name, "CURVE")
    cu.dimensions = "2D"
    cu.fill_mode = "BOTH"
    cu.extrude = max(depth / 2 - edge, 0.0001) * MM
    if edge:
        cu.bevel_depth, cu.bevel_resolution = edge * MM, 4
        cu.offset = -edge * MM if hasattr(cu, "offset") else 0
    for c in contours:
        sp = cu.splines.new("POLY")
        sp.points.add(len(c) - 1)
        for i, (x, y) in enumerate(c):
            sp.points[i].co = (x * MM, y * MM, 0, 1)
        sp.use_cyclic_u = True
    o = link(name, cu)
    o.data.materials.append(mat)
    o = to_mesh(o)
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    bm.to_mesh(o.data)
    bm.free()
    return o


def gear_outline(z, m, pa=20.0, steps=6, backlash=None):
    """渐开线直齿轮外形（毫米）：z 齿数、m 模数；backlash 齿侧间隙（默认 0.04·m/0.3 毫米），两个齿轮按标准中心距放也不会算成相交"""
    rp, rb = m * z / 2, m * z / 2 * math.cos(math.radians(pa))
    ra, rf = rp + m, max(rp - 1.25 * m, 0.3)
    inv = lambda a: math.tan(a) - a
    bl = 0.04 * m / 0.3 if backlash is None else backlash
    half = math.pi / (2 * z) + inv(math.radians(pa)) - bl / 2 / rp
    pts = []
    for k in range(z):
        c = 2 * math.pi * k / z
        r0 = max(rb, rf)
        rs = [r0 + (ra - r0) * i / steps for i in range(steps + 1)]
        flank = [(r, half - inv(math.acos(min(1, rb / r)))) for r in rs]
        pts.append((rf * math.cos(c - half - 0.6 * math.pi / z), rf * math.sin(c - half - 0.6 * math.pi / z)))
        for r, t in flank:
            pts.append((r * math.cos(c - t), r * math.sin(c - t)))
        for r, t in reversed(flank):
            pts.append((r * math.cos(c + t), r * math.sin(c + t)))
    return pts


# ---------------- 形状 ----------------
def prim(p, dmat, name):
    t = p["type"]
    mat = material(p.get("mat", dmat))
    o = None
    flat = False          # 平面多的形状：默认给棱边倒一点圆角
    if t == "box":
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1)
        bmesh.ops.scale(bm, verts=bm.verts, vec=v3(p["size"]))
        o = from_bm(name, bm, mat)
        flat = True
    elif t == "cyl":
        seg = p.get("seg", 64)
        if p.get("r_in"):
            pr = [[p["r_in"], -p["h"] / 2], [p["r"], -p["h"] / 2], [p.get("r2", p["r"]), p["h"] / 2], [p["r_in"], p["h"] / 2], [p["r_in"], -p["h"] / 2]]
            return prim({**p, "type": "lathe", "profile": pr, "seg": seg}, dmat, name)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=p["r"] * MM, radius2=p.get("r2", p["r"]) * MM, depth=p["h"] * MM)
        bmesh.ops.transform(bm, matrix=Matrix.Rotation(-math.pi / 2, 4, "X"), verts=bm.verts)
        bmesh.ops.transform(bm, matrix=AXIS[p.get("axis", "y")], verts=bm.verts)
        o = from_bm(name, bm, mat)
        flat = True
    elif t == "lathe":
        seg = p.get("seg", 72)
        prof = [(r * MM, y * MM) for r, y in p["profile"]]
        a0, a1 = [math.radians(v) for v in p.get("phi", [0, 360])]
        full = abs(a1 - a0 - 2 * math.pi) < 1e-6
        cols = seg if full else seg + 1
        ang = [a0 + (a1 - a0) * i / seg for i in range(cols)]
        bm = bmesh.new()
        rows = [[bm.verts.new((r * math.cos(a), y, r * math.sin(a))) for a in ang] for r, y in prof]
        for k in range(len(rows) - 1):
            for i in range(seg):
                j = (i + 1) % cols
                try:
                    bm.faces.new((rows[k][i], rows[k + 1][i], rows[k + 1][j], rows[k][j]))
                except ValueError:
                    pass
        bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-7)
        bmesh.ops.transform(bm, matrix=AXIS[p.get("axis", "y")], verts=bm.verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        o = from_bm(name, bm, mat)
    elif t == "torus":
        bm = bmesh.new()
        R, r, n1, n2 = p["R"] * MM, p["r"] * MM, p.get("seg", 72), p.get("ring", 16)
        rings = [[bm.verts.new(((R + r * math.cos(b)) * math.cos(a), r * math.sin(b), (R + r * math.cos(b)) * math.sin(a)))
                  for b in (2 * math.pi * j / n2 for j in range(n2))] for a in (2 * math.pi * i / n1 for i in range(n1))]
        for i in range(n1):
            for j in range(n2):
                a, b = rings[i], rings[(i + 1) % n1]
                bm.faces.new((a[j], b[j], b[(j + 1) % n2], a[(j + 1) % n2]))
        bmesh.ops.transform(bm, matrix=AXIS[p.get("axis", "y")], verts=bm.verts)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        o = from_bm(name, bm, mat)
    elif t == "sphere":
        bm = bmesh.new()
        bmesh.ops.create_uvsphere(bm, u_segments=p.get("seg", 48), v_segments=p.get("seg", 48) // 2, radius=p["r"] * MM)
        if p.get("scale"):
            bmesh.ops.scale(bm, verts=bm.verts, vec=Vector(p["scale"]))
        o = from_bm(name, bm, mat)
    elif t == "extrude":
        cs = [rounded(p["shape"], p.get("round", 0))] + [rounded(h, p.get("hole_round", 0)) for h in p.get("holes", [])]
        cs += [circle(*c) for c in p.get("circles", [])]           # 圆孔：[[cx, cy, r], ...]
        o = profile_obj(name, cs, p["depth"], p.get("edge", 0), mat)
        flat = not p.get("edge")
    elif t == "gear":
        g = gear_outline(p["teeth"], p["module"], p.get("pressure_angle", 20), backlash=p.get("backlash"))
        cs = [g] + ([circle(0, 0, p["bore"] / 2, 32)] if p.get("bore") else [])
        o = profile_obj(name, cs, p["depth"], p.get("edge", 0.05), mat)
        if p.get("hub_r"):
            hub = prim({"type": "cyl", "r": p["hub_r"], "h": p["hub_h"], "axis": "z", "pos": [0, 0, p["depth"] / 2 + p["hub_h"] / 2 - 0.01],
                        **({"r_in": p["bore"] / 2} if p.get("bore") else {}), "mat": p.get("mat", dmat), "bevel": 0.1}, dmat, name + "_hub")
            hub.data.transform(C.inverted())       # prim() 已经放进 Blender 坐标，退回齿轮自己的坐标再合并
            o = join([o, hub], name)
    elif t == "tube":
        cu = bpy.data.curves.new(name, "CURVE")
        cu.dimensions = "3D"
        cu.bevel_depth, cu.bevel_resolution = p["r"] * MM, 4
        cu.use_fill_caps = True
        sm = p.get("smooth")
        sp = cu.splines.new("NURBS" if sm else "POLY")
        sp.points.add(len(p["points"]) - 1)
        for i, q in enumerate(p["points"]):
            sp.points[i].co = (*v3(q), 1)
        if sm:
            sp.order_u, sp.use_endpoint_u, sp.resolution_u = min(4, len(p["points"])), True, 12
        o = link(name, cu)
        o.data.materials.append(mat)
        o = to_mesh(o)
    elif t == "loft":
        n, ax = p.get("seg", 64), p.get("axis", "y")
        bm = bmesh.new()
        rings = []
        for t_, c1, c2, A, B, k in p["sections"]:
            ring = []
            for i in range(n):
                th = 2 * math.pi * i / n
                u = c1 + A / 2 * math.copysign(abs(math.cos(th)) ** (2 / k), math.cos(th))
                w = c2 + B / 2 * math.copysign(abs(math.sin(th)) ** (2 / k), math.sin(th))
                q = (u, w, t_) if ax == "z" else (u, t_, w) if ax == "y" else (t_, w, u)
                ring.append(bm.verts.new(v3(q)))
            rings.append(ring)
        for k in range(len(rings) - 1):
            for i in range(n):
                a, b = rings[k], rings[k + 1]
                bm.faces.new((a[i], a[(i + 1) % n], b[(i + 1) % n], b[i]))
        for r in (rings[0], rings[-1]):
            bm.faces.new(r)
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        o = from_bm(name, bm, mat)
    elif t == "bolt":
        o = bolt({**p, "mat": p.get("mat", dmat)}, mat, name)
    elif t == "text":
        cu = bpy.data.curves.new(name, "FONT")
        cu.body = p["text"]
        cu.size = p.get("size", 3) * MM
        cu.extrude = p.get("depth", 0.2) / 2 * MM
        cu.align_x, cu.align_y = p.get("align", "CENTER").upper(), "CENTER"
        if p.get("font"):
            cu.font = bpy.data.fonts.load(fpath(p["font"]))
        o = link(name, cu)
        o.data.materials.append(mat)
        o = to_mesh(o)
        o.data.transform(Matrix.Translation((0, 0, p.get("depth", 0.2) / 2 * MM)))
        flat = True
    elif t == "mesh":
        o = mesh_file(p, mat, name)
    elif t == "decal":
        bm = bmesh.new()
        bmesh.ops.create_grid(bm, x_segments=1, y_segments=1, size=0.5, calc_uvs=True)
        bmesh.ops.scale(bm, verts=bm.verts, vec=(p["size"][0] * MM, p["size"][1] * MM, 1))
        dm = bpy.data.materials.new(name + "_decal")
        dm.use_nodes = True
        b = dm.node_tree.nodes["Principled BSDF"]
        tx = dm.node_tree.nodes.new("ShaderNodeTexImage")
        tx.image = bpy.data.images.load(fpath(p["image"]))
        dm.node_tree.links.new(tx.outputs["Color"], b.inputs["Base Color"])
        dm.node_tree.links.new(tx.outputs["Alpha"], b.inputs["Alpha"])
        b.inputs["Roughness"].default_value = p.get("rough", 0.4)
        dm.surface_render_method = "BLENDED"
        o = from_bm(name, bm, dm)
        o.data.transform(Matrix.Translation((0, 0, 0.02 * MM)))
    else:
        raise ValueError(f"不认识的形状 {t}（{name}）")
    # 上面的形状都是在 three 的局部坐标里建的（Y 上、毫米已换成米），这里统一按 pos / rot 放进 Blender
    o.data.transform(place(p.get("pos"), p.get("rot")))
    bw = p.get("bevel", {"box": 0.3, "cyl": 0.2, "extrude": 0.2}.get(t, 0) if flat else 0)
    thin = {"box": lambda: min(p["size"]), "cyl": lambda: min(p["r"] * 2, p["h"]), "extrude": lambda: p["depth"]}.get(t)
    if bw and thin:                        # 圆角不能超过最薄处的 1/4，不然倒角会把薄片切成两半
        bw = min(bw, thin() * 0.25)
    if bw and t not in ("decal", "text"):
        bevel(o, bw, p.get("bevel_seg", 3))
    if p.get("cut"):
        cut(o, p["cut"], dmat, name)
    smooth(o, p.get("smooth_angle", 32))
    return o


def cut(o, cutters, dmat, name):
    """布尔差集（EXACT）：孔、槽、沉孔、凹位"""
    # 一个一个挖：几个刀具互相重叠时合成一个物体会自相交，EXACT 求解器会算反
    for i, c in enumerate(expand(cutters)):
        cs = prim({**c, "bevel": c.get("bevel", 0)}, dmat, f"{name}_cut{i}")
        m = o.modifiers.new("cut", "BOOLEAN")
        m.operation, m.solver, m.object = "DIFFERENCE", "EXACT", cs
        m.use_self, m.use_hole_tolerant = False, True
        apply_mod(o, m)
        bpy.data.objects.remove(cs)
    bm = bmesh.new()                       # 清掉布尔留下的零面积碎片和孤立点
    bm.from_mesh(o.data)
    bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-7)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context="VERTS")
    bm.to_mesh(o.data)
    bm.free()


def bolt(p, mat, name):
    """螺丝：头型 hex / socket（内六角圆柱头）/ pan（盘头）/ flat（沉头），刀槽 phillips / hex / slot。头朝 +Y，杆往 −Y，原点在头的底面"""
    d, L = p["d"], p["l"]
    head, drive = p.get("head", "socket"), p.get("drive", "hex" if p.get("head", "socket") == "socket" else "phillips")
    parts = []
    if head == "hex":
        s = p.get("s", d * 1.6)
        hh = p.get("hh", d * 0.68)
        parts.append(prim({"type": "lathe", "profile": [[0, 0], [s / math.cos(math.pi / 6) / 2, 0], [s / math.cos(math.pi / 6) / 2, hh], [0, hh]], "seg": 6, "mat": p.get("mat")}, p.get("mat"), name + "_h"))
        parts[-1].data.transform(Matrix.Rotation(math.pi / 6, 4, "Z"))
        top = hh
    elif head == "flat":
        dk, k = p.get("dk", d * 2.0), p.get("k", d * 0.6)
        parts.append(prim({"type": "lathe", "profile": [[0, -k], [d / 2, -k], [dk / 2, 0], [dk / 2, 0.15], [0, 0.15]], "mat": p.get("mat")}, p.get("mat"), name + "_h"))
        top = 0.15
    elif head == "pan":
        dk, k = p.get("dk", d * 1.9), p.get("k", d * 0.65)
        parts.append(prim({"type": "lathe", "profile": [[0, 0], [dk / 2, 0], [dk / 2, k * 0.55], [dk * 0.42, k * 0.9], [0, k]], "mat": p.get("mat")}, p.get("mat"), name + "_h"))
        top = k
    else:
        dk, k = p.get("dk", d * 1.6), p.get("k", d)
        parts.append(prim({"type": "lathe", "profile": [[0, 0], [dk / 2 - 0.15, 0], [dk / 2, 0.15], [dk / 2, k - 0.2], [dk / 2 - 0.2, k], [0, k]], "mat": p.get("mat")}, p.get("mat"), name + "_h"))
        top = k
    tip = 0.15 * d
    shank = [[0, -L], [d / 2 - tip, -L], [d / 2, -L + tip], [d / 2, 0.01], [0, 0.01]]
    parts.append(prim({"type": "lathe", "profile": shank, "seg": 32, "mat": p.get("mat")}, p.get("mat"), name + "_s"))
    if p.get("thread"):                       # 螺纹：沿杆的一圈圈细环（远看就是螺纹，面数可控）
        pitch = p.get("pitch", 0.2 * d)
        y = -L + tip + pitch
        while y < -pitch * 1.2:
            parts.append(prim({"type": "torus", "R": d / 2 - pitch * 0.18, "r": pitch * 0.28, "seg": 24, "ring": 6, "pos": [0, y, 0], "mat": p.get("mat")}, p.get("mat"), name + "_t"))
            y += pitch
    o = join(parts, name)
    if drive != "none":
        w = (p.get("dk", d * 1.7)) * 0.55
        dep = min(top * 0.6, d * 0.5)
        cutters = {"phillips": [{"type": "box", "size": [w, dep * 2, w * 0.22], "pos": [0, top, 0]}, {"type": "box", "size": [w * 0.22, dep * 2, w], "pos": [0, top, 0]}],
                   "slot": [{"type": "box", "size": [w * 1.3, dep * 2, w * 0.2], "pos": [0, top, 0]}],
                   "hex": [{"type": "cyl", "r": d * 0.45, "h": dep * 2, "seg": 6, "pos": [0, top, 0]}]}[drive]
        cut(o, cutters, p.get("mat"), name)
    o.data.transform(C.inverted())             # 上面每块都已经放进 Blender 坐标，退回螺丝自己的 three 坐标，由 prim() 统一放置
    return o


def mesh_file(p, mat, name):
    f = fpath(p["file"])
    ext = os.path.splitext(f)[1].lower()
    before = set(scene.objects)
    if ext == ".stl":
        bpy.ops.wm.stl_import(filepath=f)
    elif ext == ".obj":
        bpy.ops.wm.obj_import(filepath=f, forward_axis="NEGATIVE_Z", up_axis="Y")
    elif ext == ".ply":
        bpy.ops.wm.ply_import(filepath=f)
    elif ext in (".glb", ".gltf"):
        bpy.ops.import_scene.gltf(filepath=f)
    else:
        raise ValueError("mesh 只支持 stl / obj / ply / glb：" + f)
    new = [o for o in scene.objects if o not in before and o.type == "MESH"]
    for o in new:
        o.data.transform(o.matrix_world)
        o.matrix_world = Matrix.Identity(4)
    o = join(new, name)
    for o2 in [x for x in scene.objects if x not in before and x.type == "EMPTY"]:
        bpy.data.objects.remove(o2)
    s = p.get("scale", 1.0)
    if ext in (".glb", ".gltf"):
        o.data.transform(C.inverted())             # glTF 导入已转成 Z 上，退回 three 方向
        o.data.transform(Matrix.Scale(s * 1000, 4))   # glTF 是米
    elif ext == ".obj":
        o.data.transform(C.inverted())
        o.data.transform(Matrix.Scale(s, 4))
    else:
        o.data.transform(Matrix.Scale(s, 4))       # STL/PLY 当作 three 坐标的毫米（或乘 scale）
    o.data.transform(Matrix.Scale(MM, 4))
    o.data.materials.clear()
    o.data.materials.append(mat)
    if p.get("max_tris") and len(o.data.polygons) > p["max_tris"]:
        m = o.modifiers.new("dec", "DECIMATE")
        m.ratio = p["max_tris"] / len(o.data.polygons)
        apply_mod(o, m)
    return o


def expand(prims):
    out = []
    for p in prims:
        if p.get("type") != "array":
            out.append(p)
            continue
        for i in range(p["count"]):
            q = json.loads(json.dumps(p["item"]))
            st = p.get("step", [0, 0, 0])
            q["pos"] = [q.get("pos", [0, 0, 0])[k] + st[k] * i for k in range(3)]
            if p.get("rot_step"):
                q["rot"] = [q.get("rot", [0, 0, 0])[k] + p["rot_step"][k] * i for k in range(3)]
            if p.get("around"):                    # 绕一根轴均布：around [轴心 x,y,z]、axis
                a = math.radians(360 / p["count"] * i)
                ax = p.get("axis", "y")
                c = p["around"]
                base = [q["pos"][k] - st[k] * i for k in range(3)]
                rel = [base[k] - c[k] for k in range(3)]
                if ax == "y":
                    rel = [rel[0] * math.cos(a) + rel[2] * math.sin(a), rel[1], -rel[0] * math.sin(a) + rel[2] * math.cos(a)]
                    q["rot"] = [q.get("rot", [0, 0, 0])[0], q.get("rot", [0, 0, 0])[1] + math.degrees(a), q.get("rot", [0, 0, 0])[2]]
                elif ax == "z":
                    rel = [rel[0] * math.cos(a) - rel[1] * math.sin(a), rel[0] * math.sin(a) + rel[1] * math.cos(a), rel[2]]
                    q["rot"] = [q.get("rot", [0, 0, 0])[0], q.get("rot", [0, 0, 0])[1], q.get("rot", [0, 0, 0])[2] + math.degrees(a)]
                q["pos"] = [c[k] + rel[k] for k in range(3)]
            if q.get("type") == "tube":
                q["points"] = [[pt[k] + st[k] * i for k in range(3)] for pt in q["points"]]
            out.extend(expand([q]))
    return out


# ---------------- 零件 ----------------
def world_box(o):
    ws = [o.matrix_world @ Vector(c) for c in o.bound_box]
    return Vector((min(w.x for w in ws), min(w.y for w in ws), min(w.z for w in ws))), Vector((max(w.x for w in ws), max(w.y for w in ws), max(w.z for w in ws)))


def b2t(v):
    """Blender 米 → three 毫米"""
    return [round(v.x / MM, 3), round(v.z / MM, 3), round(-v.y / MM, 3)]


objs = {}
for part in spec["parts"]:
    pid = part["id"]
    pieces = [prim(p, part.get("mat", "steel"), f"{pid}_{i}") for i, p in enumerate(expand(part["prims"]))]
    o = join(pieces, pid)
    smooth(o, part.get("smooth_angle", 32))
    if part.get("weighted_normals", True):
        m = o.modifiers.new("wn", "WEIGHTED_NORMAL")
        m.keep_sharp = True
        apply_mod(o, m)
    if part.get("face_axis"):
        axis = {"x": 0, "y": 2, "z": 1}[part["face_axis"]]
        for polygon in o.data.polygons:
            if abs(polygon.normal[axis]) > .999999:
                polygon.use_smooth = False
        o.data.update()
    lo, hi = world_box(o)
    pv = place(part["pivot"]) @ Vector((0, 0, 0)) if part.get("pivot") else (lo + hi) / 2
    o.data.transform(Matrix.Translation(-pv))
    o.matrix_world = Matrix.Translation(pv)
    o["part_id"] = pid
    objs[pid] = (o, lo, hi, pv)

# ---------------- 爆炸方向：零件里写了 explode 就用它，否则按 spec.explode 自动算 ----------------
alo = Vector((min(v[1].x for v in objs.values()), min(v[1].y for v in objs.values()), min(v[1].z for v in objs.values())))
ahi = Vector((max(v[2].x for v in objs.values()), max(v[2].y for v in objs.values()), max(v[2].z for v in objs.values())))
center = (alo + ahi) / 2
EX = spec.get("explode", {})
mode, scale = EX.get("mode", "radial"), EX.get("scale", 1.0)
diag = (ahi - alo).length / MM
meta = []
for part in spec["parts"]:
    pid = part["id"]
    o, lo, hi, pv = objs[pid]
    c = (lo + hi) / 2
    if "explode" in part:
        ex = part["explode"]
    else:
        tc = Vector(b2t(c)) - Vector(b2t(center))
        if mode == "axis":
            ax = Vector(EX.get("axis", [0, 1, 0])).normalized()
            ex = list(ax * (tc.dot(ax) * 1.2 * scale))
        else:
            ex = list(tc.normalized() * diag * 0.35 * scale) if tc.length > 1e-6 else [0, diag * 0.4 * scale, 0]
    size = hi - lo
    tris = sum(len(pg.vertices) - 2 for pg in o.data.polygons)
    meta.append({"id": pid, "name": part.get("name", pid), "desc": part.get("desc", ""), "group": part.get("group", ""),
                 "qty": part.get("qty", 1), "specs": part.get("specs", {}), "material": part.get("mat", ""),
                 "center": b2t(pv), "size": [round(size.x / MM, 2), round(size.z / MM, 2), round(size.y / MM, 2)],
                 "explode": [round(float(x), 2) for x in ex], "order": part.get("order", 0), "tris": tris})

bpy.context.view_layer.update()
glb = os.path.join(out_dir, "model.glb")
bpy.ops.export_scene.gltf(filepath=glb, export_format="GLB", export_yup=True, export_apply=True,
                          export_draco_mesh_compression_enable=bool(EX.get("draco") or spec.get("draco")))
info = {"id": spec.get("id", "model"), "name": spec.get("name", ""), "summary": spec.get("summary", ""), "source": spec.get("source", ""),
        "credit": spec.get("credit", ""), "groups": spec.get("groups", {}), "views": spec.get("views", {}),
        "size_mm": [round((ahi - alo).x / MM, 1), round((ahi - alo).z / MM, 1), round((ahi - alo).y / MM, 1)],
        "center": b2t(center), "parts": meta, "materials": {k: {**PRESETS.get(k, {}), **v} for k, v in spec.get("materials", {}).items()}}
json.dump(info, open(os.path.join(out_dir, "parts.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out_dir, "model.blend"))
print("BUILD " + json.dumps({"parts": len(meta), "tris": sum(m["tris"] for m in meta), "size_mm": info["size_mm"], "glb_kb": round(os.path.getsize(glb) / 1024)}))
