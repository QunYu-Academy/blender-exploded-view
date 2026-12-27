"""STEP（装配体或单件）→ 每个实体一份 STL（毫米，three 坐标）+ parts_from_step.json。位置保持 STEP 里装好的位置，直接能拼成整机。

用法：python3 step_to_mesh.py 输入.step 输出目录 [--up z|y] [--front -y|+y|+x|-x] [--tol 0.02]
  --up：STEP 里哪个轴朝上（大多数 CAD 是 z）；--front：产品正面朝 STEP 的哪个方向（换成 three 的 +Z）。
  装了 cascadio 才能用（pip install cascadio trimesh）。转出来先看 parts_from_step.json 的名字和包围盒，用“头在前面、屏幕朝外”这类看得见的事实核对方向。
"""
import json
import re
import sys
import tempfile
from pathlib import Path

import numpy as np
import trimesh

import cascadio

a = [x for x in sys.argv[1:] if not x.startswith("--")]
opt = lambda k, d: sys.argv[sys.argv.index(k) + 1] if k in sys.argv else d
src, out = Path(a[0]), Path(a[1])
up, front, tol = opt("--up", "z"), opt("--front", "-y"), float(opt("--tol", "0.02"))
out.mkdir(parents=True, exist_ok=True)
glb = Path(tempfile.mkdtemp()) / "a.glb"
cascadio.step_to_glb(str(src), str(glb), tol_linear=tol, tol_angular=0.2)
sc = trimesh.load(glb, force="scene")       # 顶点还在 STEP 自己的坐标里（cascadio 不换轴），单位米
AX = {"x": [1, 0, 0], "-x": [-1, 0, 0], "+x": [1, 0, 0], "y": [0, 1, 0], "+y": [0, 1, 0], "-y": [0, -1, 0], "z": [0, 0, 1], "+z": [0, 0, 1], "-z": [0, 0, -1]}
u, f = np.array(AX[up], float), np.array(AX[front], float)
assert abs(u @ f) < 1e-9, "朝上和正面不能是同一根轴"
R = np.array([np.cross(u, f), u, f])        # three：X = 右手边，Y = 朝上，Z = 正面
rows, used = [], {}
for node in sc.graph.nodes_geometry:
    T, g = sc.graph[node]
    m = sc.geometry[g].copy()
    m.apply_transform(T)
    v = (m.vertices * 1000) @ R.T
    name = re.sub(r"[^A-Za-z0-9_\-]+", "_", node).strip("_").lower() or "part"
    used[name] = used.get(name, 0) + 1
    if used[name] > 1:
        name = f"{name}_{used[name]}"
    mm = trimesh.Trimesh(v, m.faces, process=True)       # 合并重复顶点：glTF 在法线接缝处拆开了顶点
    mm.export(out / f"{name}.stl")
    rows.append({"id": name, "node": node, "file": f"{name}.stl", "tris": int(len(m.faces)), "watertight": bool(mm.is_watertight),
                 "lo": np.round(v.min(0), 3).tolist(), "hi": np.round(v.max(0), 3).tolist()})
allv = np.array([[r["lo"], r["hi"]] for r in rows])
lo, hi = allv[:, 0].min(0), allv[:, 1].max(0)
shift = np.array([-(lo[0] + hi[0]) / 2, -lo[1], -(lo[2] + hi[2]) / 2])          # 地面 y=0、左右前后居中
for r in rows:
    r["shift_to_ground"] = np.round(shift, 3).tolist()
(out / "parts_from_step.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1))
print(f"{len(rows)} 个实体 → {out}；整机 {np.round(hi - lo, 1).tolist()} mm；不封闭的 {sum(not r['watertight'] for r in rows)} 个")
print("spec 里用：{\"type\": \"mesh\", \"file\": \"<输出目录>/<id>.stl\", \"pos\": shift_to_ground}")
