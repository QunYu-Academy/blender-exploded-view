"""模型验收：尺寸对不对、装好时有没有零件互相穿进去、爆炸以后还有没有零件叠在一起。

用法：python3 check_model.py 模型输出目录 [spec.json] [--tol 0.05]
  spec.json 里写了 expect（整机）或 parts[].expect（单个零件）就核对尺寸：{"size": [宽, 高, 深], "tol": 0.3}
结果写到 模型输出目录/check.json；装好时有真穿模（穿进去超过 tol 毫米）返回码 1。
方法：每对包围盒相交的零件，在 A 的表面撒点，算这些点在 B 里面有多深（B 要是封闭网格），反过来再算一遍。
      贴在一起的面深度约等于 0，不算穿模；网格不封闭的零件没法算深度，会单独列出来（要修模型）。
"""
import json
import sys
from itertools import combinations
from pathlib import Path

import numpy as np
import trimesh

a = [x for x in sys.argv[1:] if not x.startswith("--")]
model = Path(a[0])
spec = json.loads(Path(a[1]).read_text(encoding="utf-8")) if len(a) > 1 else {}
tol = float(sys.argv[sys.argv.index("--tol") + 1]) if "--tol" in sys.argv else 0.05
info = json.loads((model / "parts.json").read_text(encoding="utf-8"))
sc = trimesh.load(model / "model.glb", force="scene")


def part_mesh(pid):
    """节点 pid 下所有网格合在一起，世界坐标，毫米"""
    ms = []
    for node in sc.graph.nodes_geometry:
        chain, x = [node], node
        while x in sc.graph.transforms.parents:
            x = sc.graph.transforms.parents[x]
            chain.append(x)
        if pid in chain:
            T, g = sc.graph[node]
            m = sc.geometry[g].copy()
            m.apply_transform(T)
            ms.append(m)
    m = trimesh.util.concatenate(ms) if len(ms) > 1 else ms[0]
    m.apply_scale(1000.0)
    m.merge_vertices(merge_tex=True, merge_norm=True)      # glTF 在 UV / 法线接缝处拆开了顶点，合回来才是封闭的
    return m


def shells(m):
    """一个零件由好几块形状拼成（没做布尔并集），按连通块拆开：每块单独是封闭的"""
    parts = m.split(only_watertight=False)
    return [c for c in parts if c.is_watertight and c.volume > 0], [c for c in parts if not c.is_watertight]


M = {p["id"]: part_mesh(p["id"]) for p in info["parts"]}
SH = {k: shells(m) for k, m in M.items()}
EX = {p["id"]: np.array(p["explode"], float) for p in info["parts"]}
rep = {"tol_mm": tol, "parts": len(M), "tris": int(sum(len(m.faces) for m in M.values())),
       "glb_kb": round((model / "model.glb").stat().st_size / 1024), "open_meshes": [], "size": {}, "clash": [], "exploded_overlap": []}

# ---------- 尺寸 ----------
allb = np.array([m.bounds for m in M.values()])
size = allb[:, 1].max(0) - allb[:, 0].min(0)
rep["size"]["整机"] = [round(float(x), 2) for x in size]
want = spec.get("expect", {})
if want.get("size"):
    d = np.abs(size - np.array(want["size"]))
    rep["size"]["整机_差"] = [round(float(x), 2) for x in d]
    rep["size"]["整机_通过"] = bool((d <= want.get("tol", 0.5)).all())
for p in spec.get("parts", []):
    e = p.get("expect")
    if e and p["id"] in M:
        s = M[p["id"]].extents
        d = np.abs(np.sort(s) - np.sort(e["size"])) if e.get("any_axis") else np.abs(s - np.array(e["size"]))
        rep["size"][p["id"]] = {"实际": [round(float(x), 2) for x in s], "应为": e["size"], "通过": bool((d <= e.get("tol", 0.3)).all())}

# ---------- 装好状态：两两穿模 ----------
for pid, (ok, bad) in SH.items():
    if bad:
        rep["open_meshes"].append({"id": pid, "open_shells": len(bad), "closed_shells": len(ok)})


def depth(A, B, n=3000):
    """A 表面的点在 B 的各个封闭块里面最深多少（毫米）"""
    return max([depth1(a, b, n) for a in SH_A(A) for b in SH[B][0] if overlap(a, b)] or [0.0])


SH_A = lambda pid: SH[pid][0] + SH[pid][1]
overlap = lambda a, b: not (np.any(a.bounds[1] < b.bounds[0] - 1e-3) or np.any(b.bounds[1] < a.bounds[0] - 1e-3))


def depth1(A, B, n):
    lo, hi = np.maximum(A.bounds[0], B.bounds[0]) - 0.01, np.minimum(A.bounds[1], B.bounds[1]) + 0.01
    pts, _ = trimesh.sample.sample_surface_even(A, n) if len(A.faces) > 50 else (A.vertices, None)
    pts = np.vstack([pts, A.vertices])
    pts = pts[np.all((pts > lo) & (pts < hi), axis=1)]
    if not len(pts):
        return 0.0
    inside = B.contains(pts)
    if not inside.any():
        return 0.0
    q = trimesh.proximity.ProximityQuery(B)
    return float(np.max(np.abs(q.signed_distance(pts[inside]))))


ids = list(M)
for x, y in combinations(ids, 2):
    A, B = M[x], M[y]
    if np.any(A.bounds[1] < B.bounds[0] - 1e-3) or np.any(B.bounds[1] < A.bounds[0] - 1e-3):
        continue
    d = max(depth(x, y), depth(y, x))
    if d > tol:
        rep["clash"].append({"a": x, "b": y, "depth_mm": round(d, 3)})

# ---------- 爆炸状态：包围盒还叠在一起的零件（拆开以后看不清） ----------
for x, y in combinations(ids, 2):
    if np.allclose(EX[x], EX[y]):          # 一起移动的（销子在齿轮孔里）本来就叠着
        continue
    a0, a1 = M[x].bounds + EX[x]
    b0, b1 = M[y].bounds + EX[y]
    ov = np.minimum(a1, b1) - np.maximum(a0, b0)
    if np.all(ov > 0):
        vol = float(np.prod(ov))
        small = min(np.prod(a1 - a0), np.prod(b1 - b0))
        if small > 0 and vol / small > 0.25:
            rep["exploded_overlap"].append({"a": x, "b": y, "share": round(vol / small, 2)})

(model / "check.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
print(f"零件 {rep['parts']}，三角面 {rep['tris']}，glb {rep['glb_kb']} KB，整机 {' × '.join(map(str, rep['size']['整机']))} mm")
for k, v in rep["size"].items():
    if isinstance(v, dict) and not v["通过"]:
        print(f"  尺寸不对：{k} 实际 {v['实际']}，应为 {v['应为']}")
if "整机_通过" in rep["size"]:
    print("  整机尺寸", "通过" if rep["size"]["整机_通过"] else f"不对（差 {rep['size']['整机_差']}）")
print(f"装好时穿模 {len(rep['clash'])} 对（深度 > {tol} mm）")
for c in rep["clash"]:
    print(f"  {c['a']} ↔ {c['b']}：{c['depth_mm']} mm {c.get('note', '')}")
print(f"有不封闭网格块的零件 {len(rep['open_meshes'])} 个（这些块只能当被检查方，不能当容器）", [o["id"] for o in rep["open_meshes"]][:12])
print(f"爆炸后还叠着的 {len(rep['exploded_overlap'])} 对", [f"{o['a']}/{o['b']}" for o in rep["exploded_overlap"][:12]])
sys.exit(1 if any(c["depth_mm"] is None or c["depth_mm"] > tol for c in rep["clash"]) else 0)
