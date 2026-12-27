"""示例：MG90S 金属齿微型舵机的爆炸图 → spec.json

尺寸出处（毫米）：
  外形 22.8 × 12.2，机身高 22.7，安装耳长 32.5、厚 2.5、上表面离底 18.2，耳孔距 27.6，
  输出轴离机身一端 5.9，轴座 Ø11.8 高 4，花键 Ø4.8 高 3，双臂舵盘长 34、宽 6.2：
  Tower Pro MG90S 规格书，和 OKO-1 开源项目 ft_params.py 里实测核对过的数值一致。
内部结构（电机、电位器、三级齿轮、电路板）按 MG90S 拆机照片的布局画：电机在远离输出轴的一端，电位器在输出轴正下方，
  齿轮模数 0.3（齿数和中心距按能啮合算出来，示意级精度；外壳、耳、轴是规格书精度）。
坐标：three 习惯，毫米，Y 朝上，正面 +Z；机身中心在 x = 0，底面 y = 0，输出轴在 x = −5.5。
用法：python3 make_spec.py  → 同目录 spec.json
"""
import json
import math
from pathlib import Path

L, W, H = 22.8, 12.2, 22.7          # 机身
T0, T1 = 15.7, 18.2                  # 安装耳上下表面
SX = -5.5                            # 输出轴 x
MX = SX + 11.4                       # 电机轴 x（三级齿轮中心距 5.7 + 5.7）
GX = SX + 5.7                        # 中间齿轮 x
M = 0.3                              # 齿轮模数
CORNER = [(sx * 9.9, sz * 4.6) for sx in (-1, 1) for sz in (-1, 1)]     # 四颗长螺丝
YB, YM, YT = 4.0, 18.2, H            # 底盖顶面、中壳顶面（齿轮层底）、上壳顶面
wall = 1.0

mats = {
    "case": {"preset": "smoke", "color": "#2b2830", "alpha": 0.9, "rough": 0.22, "label": "半透明黑色 PA 塑料"},
    "case_solid": {"color": "#26242a", "rough": 0.35, "label": "黑色 PA 塑料"},
    "gear": {"preset": "brass", "color": "#d1b06a", "rough": 0.28, "label": "铜合金（金属齿）"},
    "gear_steel": {"preset": "steel", "label": "钢"},
    "motor_can": {"preset": "steel", "color": "#c9ccd2", "rough": 0.22, "label": "镀镍钢壳"},
    "motor_cap": {"color": "#2d2f34", "rough": 0.5, "label": "塑料端盖"},
    "copper": {"preset": "copper", "label": "铜"},
    "pot": {"color": "#e8e4d6", "rough": 0.45, "label": "电位器（塑料外壳）"},
    "pcb": {"preset": "pcb_green", "label": "FR-4 电路板"},
    "chip": {"color": "#121214", "rough": 0.4, "label": "芯片"},
    "nylon": {"color": "#f1f0ea", "rough": 0.45, "label": "尼龙"},
    "screw": {"preset": "steel", "color": "#b9bcc2", "label": "镀锌钢"},
    "wire_brown": {"color": "#5a3320", "rough": 0.55}, "wire_red": {"color": "#c22b22", "rough": 0.55}, "wire_orange": {"color": "#e8862a", "rough": 0.55},
    "plug": {"color": "#18191b", "rough": 0.5, "label": "黑色塑料插头"},
}


def box(x0, x1, y0, y1, z0, z1, **k):
    return {"type": "box", "size": [x1 - x0, y1 - y0, z1 - z0], "pos": [(x0 + x1) / 2, (y0 + y1) / 2, (z0 + z1) / 2], **k}


def cyl(x, z, r, y0, y1, **k):
    return {"type": "cyl", "r": r, "h": y1 - y0, "pos": [x, (y0 + y1) / 2, z], **k}


def gear(x, z, teeth, y0, y1, bore=0.0, **k):
    return {"type": "gear", "teeth": teeth, "module": M, "depth": y1 - y0, "bore": bore, "pos": [x, (y0 + y1) / 2, z], "rot": k.pop("rot", [-90, 0, 0]), **k}


parts = []


def ear_outline():
    """安装耳外形：32.5 × 12.2 的圆角长方形，两端各一个 Ø2.2 孔连一道 0.9 宽的开口槽（MG90S 的耳孔是开口的）。
    外轮廓逆时针走，走到槽口时拐进去、顺时针绕孔一圈再出来"""
    th0 = math.degrees(math.asin(0.45 / 1.1))
    arc = lambda cx, a0, a1: [(cx + 1.1 * math.cos(math.radians(a0 + (a1 - a0) * k / 24)), 1.1 * math.sin(math.radians(a0 + (a1 - a0) * k / 24))) for k in range(25)]
    E = 16.25
    pts = [(-E + 1.2, -W / 2), (E - 1.2, -W / 2), (E, -W / 2 + 1.2), (E, -0.45)] + arc(13.8, -th0, -360 + th0) + [(E, 0.45), (E, W / 2 - 1.2), (E - 1.2, W / 2),
           (-E + 1.2, W / 2), (-E, W / 2 - 1.2), (-E, 0.45)] + arc(-13.8, 180 - th0, -180 + th0) + [(-E, -0.45), (-E, -W / 2 + 1.2)]
    return [[round(x, 3), round(y, 3)] for x, y in pts]


def part(pid, name, prims, mat, desc="", group="", explode=None, order=0, **k):
    p = {"id": pid, "name": name, "desc": desc, "group": group, "mat": mat, "prims": prims, "order": order, **k}
    if explode is not None:
        p["explode"] = explode
    parts.append(p)


# ---------- 外壳 ----------
screw_holes = lambda y0, y1, r: [cyl(x, z, r, y0, y1, seg=24) for x, z in CORNER]
part("bottom_cover", "底盖", [box(-L / 2, L / 2, 0, YB, -W / 2, W / 2, bevel=0.5,
                                cut=screw_holes(-1, YB + 1, 1.05) + [cyl(x, z, 1.9, -1, 1.2, seg=32) for x, z in CORNER]
                                + [box(-L / 2 + wall, L / 2 - wall, YB - 1.2, YB + 1, -W / 2 + wall, W / 2 - wall)])],
     "case_solid", "舵机最下面那块盖子，四个角有沉孔，长螺丝从这里穿上去把三层外壳夹在一起。", "外壳", [0, -16, 0], 1,
     specs={"沉孔": "Ø3.8 深 1.2 × 4"}, expect={"size": [22.8, 4.0, 12.2], "tol": 0.2})
mid = [box(-L / 2, L / 2, YB, YM - 0.8, -W / 2, W / 2, bevel=0.4,
           cut=[box(-L / 2 + wall, L / 2 - wall, YB - 1, YM - 0.8 + 1, -W / 2 + wall, W / 2 - wall),
                box(L / 2 - 2, L / 2 + 1, YB + 1.0, YB + 3.6, -2.4, 2.4)]),                               # 出线口
       box(-L / 2, L / 2, YM - 0.8, YM, -W / 2, W / 2, bevel=0.3,
           cut=[cyl(SX, 0, 1.3, YM - 2, YM + 1), cyl(MX, 0, 0.8, YM - 2, YM + 1), cyl(GX, 0, 0.55, YM - 2, YM + 1)]),   # 齿轮层底板：电位器轴、电机轴、中间轴的孔
       {"type": "extrude", "shape": ear_outline(), "depth": T1 - T0, "pos": [0, (T0 + T1) / 2, 0], "rot": [90, 0, 0], "bevel": 0.2,
        "holes": [[[-L / 2 + wall, -W / 2 + wall], [L / 2 - wall, -W / 2 + wall], [L / 2 - wall, W / 2 - wall], [-L / 2 + wall, W / 2 - wall]]]},   # 安装耳：一圈法兰，中间让出机身内腔
       {"type": "text", "text": "MG90S", "size": 2.6, "depth": 0.12, "pos": [2.6, 10.5, W / 2], "mat": "case_solid"}]
for x, z in CORNER:   # 四根螺丝柱
    mid.append(cyl(x, z, 1.6, YB, YM - 0.8, seg=32, cut=[cyl(x, z, 1.05, YB - 1, YM + 1, seg=24)]))
part("middle_case", "中壳（带安装耳）", mid, "case", "装电机、电位器和电路板的中间那层壳，侧面伸出两只安装耳（孔距 27.6），上面是齿轮层的底板。", "外壳", [0, 0, 0], 3,
     specs={"安装耳": "32.5 × 2.5 mm，孔 Ø2.2，孔距 27.6 mm", "机身": "22.8 × 12.2 mm"})
top = [box(-L / 2, L / 2, YM, YT, -W / 2, W / 2, bevel=0.5, cut=[box(-L / 2 + wall, L / 2 - wall, YM - 1, YT - 0.8, -W / 2 + wall, W / 2 - wall), cyl(SX, 0, 2.55, YT - 1.5, YT + 1)]),
       {"type": "lathe", "profile": [[2.55, YT - 0.8], [5.9, YT - 0.8], [5.9, YT + 3.7], [5.6, YT + 4.0], [2.55, YT + 4.0], [2.55, YT - 0.8]], "seg": 72, "pos": [SX, 0, 0]},
       {"type": "lathe", "profile": [[0, YT - 0.8], [2.9, YT - 0.8], [2.9, YT + 3.8], [0, YT + 3.8]], "seg": 40, "pos": [SX + 6.5, 0, 0]}]
for x, z in CORNER:
    top.append(cyl(x, z, 1.6, YM, YT - 0.8, seg=32, cut=[cyl(x, z, 1.02, YM - 1, YT - 1.5, seg=20)]))   # 底孔画成螺纹大径：自攻牙咬进塑料的那 0.2 mm 不画，免得算成穿模
part("top_case", "上壳（齿轮盖）", top, "case", "盖住三级齿轮，上面是 Ø11.8 的轴座，输出轴从中间伸出来。里面四根螺丝柱带底孔，长螺丝拧进这里。", "外壳", [0, 24, 0], 6,
     specs={"轴座": "Ø11.8 × 4 mm", "到轴座顶": "26.7 mm"})

# ---------- 机芯 ----------
part("pcb", "控制板", [box(-10.2, 10.2, YB + 0.6, YB + 1.4, -4.9, 4.9, bevel=0.15, cut=[cyl(x, z, 1.7, YB, YB + 2, seg=32) for x, z in CORNER]),
                     box(-7.5, -3.5, YB + 1.4, YB + 2.0, -2.0, 2.0, mat="chip", bevel=0.1),
                     box(1.0, 3.2, YB + 1.4, YB + 1.9, -3.5, -1.8, mat="chip", bevel=0.05), box(1.0, 3.2, YB + 1.4, YB + 1.9, 1.8, 3.5, mat="chip", bevel=0.05),
                     *[box(8.6, 9.8, YB + 1.4, YB + 1.8, z - 0.5, z + 0.5, mat="copper", bevel=0.05) for z in (-1.3, 0, 1.3)]],
     "pcb", "读电位器的角度、和输入的脉宽比较，再驱动电机正反转。三根线焊在板子一端。", "机芯", [0, -9, 0], 2, specs={"输入": "50 Hz 脉宽 500–2500 µs"})
part("motor", "空心杯电机（带小齿轮）", [cyl(MX, 0, 4.0, YB + 2.9, YB + 12.7, seg=64, mat="motor_can", bevel=0.4),
                                  cyl(MX, 0, 3.6, YB + 12.7, YB + 13.3, seg=48, mat="motor_cap", bevel=0.2),
                                  cyl(MX, 0, 0.45, YB + 13.3, YM + 1.7, seg=16, mat="gear_steel"),
                                  gear(MX, 0, 10, YM + 0.3, YM + 1.7, bore=0.0, mat="gear_steel"),
                                  box(MX - 0.4, MX + 0.4, YB + 1.42, YB + 2.95, -2.6, -1.8, mat="copper"), box(MX - 0.4, MX + 0.4, YB + 1.42, YB + 2.95, 1.8, 2.6, mat="copper")],
     "motor_can", "Ø8 的小直流电机竖着装在远离输出轴的一端，轴上压着 10 齿的钢制小齿轮。", "机芯", [0, 0, 26], 4, specs={"小齿轮": "10 齿，模数 0.3"})
part("pot", "电位器", [cyl(SX, 0, 3.6, YB + 6.5, YB + 11.5, seg=48, mat="pot", bevel=0.3), cyl(SX, 0, 1.2, YB + 11.5, YM + 0.25, seg=24, mat="gear_steel"),
                     *[box(SX - 0.3 + d, SX + 0.3 + d, YB + 1.42, YB + 6.55, 2.6, 3.0, mat="copper") for d in (-1.6, 0, 1.6)]],
     "pot", "在输出轴正下方，跟着输出轴一起转，控制板靠它知道现在转到了多少度。", "机芯", [0, 0, -26], 4, specs={"量程": "约 180°"})
part("gear2", "中间齿轮（双联）", [gear(GX, 0, 28, YM + 0.3, YM + 1.3, bore=1.15, mat="gear", rot=[-90, 0, 180 / 28]), gear(GX, 0, 10, YM + 1.4, YM + 2.9, bore=1.15, mat="gear"),
                               cyl(GX, 0, 1.3, YM + 1.25, YM + 1.45, r_in=0.58, seg=32, mat="gear")],
     "gear", "大齿轮 28 齿和小齿轮 10 齿做成一体，大的被电机小齿轮带着转，小的带输出齿轮。", "齿轮", [0, 9, 0], 5, specs={"齿数": "28 / 10，模数 0.3", "减速": "2.8 : 1"})
part("pin", "中间齿轮轴", [cyl(GX, 0, 0.5, YM - 0.8, YT - 0.8, seg=20)], "gear_steel", "Ø1 的钢销，下端插在中壳底板，上端顶到上壳。", "齿轮", [0, 9, 0], 5)
part("gear_out", "输出齿轮和输出轴", [gear(SX, 0, 28, YM + 1.45, YM + 2.9, bore=0.0, mat="gear", rot=[-90, 0, 180 / 28]),   # 转半个齿：和对面齿轮的齿错开
                                  cyl(SX, 0, 1.0, YM + 0.3, YM + 1.5, seg=32, mat="gear_steel"),           # 下段细：旁边就是中间齿轮的大齿轮
                                  cyl(SX, 0, 2.45, YM + 2.9, YT + 7.0, seg=48, mat="gear_steel", cut=[cyl(SX, 0, 1.02, YT + 1.5, YT + 8, seg=20)]),
                                  {"type": "array", "count": 20, "around": [SX, 0, 0], "axis": "y",
                                   "item": box(SX + 2.25, SX + 2.55, YT + 4.0, YT + 7.0, -0.18, 0.18, mat="gear_steel")}],
     "gear", "28 齿的输出齿轮和带花键的输出轴是一体的，花键 Ø4.8、20 齿，舵盘就套在这里。", "齿轮", [0, 12, 0], 5,
     specs={"花键": "Ø4.8 × 20 齿", "总减速": "约 7.8 : 1（示意）"})
part("horn", "双臂舵盘", [{"type": "extrude", "shape": [[-17, -2.4], [-3.2, -3.1], [3.2, -3.1], [17, -2.4], [17, 2.4], [3.2, 3.1], [-3.2, 3.1], [-17, 2.4]], "round": 2.2,
                          "depth": 1.9, "pos": [SX, YT + 8.6 - 0.95, 0], "rot": [90, 0, 0], "edge": 0.3,
                          "circles": [[0, 0, 2.6]] + [[sx * (7 + 2.3 * k), 0, 0.55] for sx in (-1, 1) for k in range(5)]},
                         {"type": "cyl", "r": 3.6, "h": 4.4, "pos": [SX, YT + 4.2 + 2.2, 0], "seg": 48, "r_in": 2.6, "bevel": 0.2}],
     "nylon", "白色尼龙双臂舵盘，长 34 mm，每边 5 个孔，用来接连杆。套上花键后用中间那颗小螺丝锁住。", "附件", [0, 32, 0], 7, specs={"长度": "34 mm", "孔": "Ø1.1 × 10"})
part("horn_screw", "舵盘螺丝", [{"type": "bolt", "d": 2.0, "l": 6, "head": "pan", "drive": "phillips", "dk": 4.0, "pos": [SX, YT + 8.6, 0]}],
     "screw", "M2 × 6 十字盘头自攻螺丝，从舵盘中间拧进输出轴的底孔。", "附件", [0, 44, 0], 8)
for i, (x, z) in enumerate(CORNER):
    part(f"screw{i + 1}", "外壳长螺丝", [{"type": "bolt", "d": 2.0, "l": 20.0, "head": "pan", "drive": "phillips", "k": 1.0, "dk": 3.5, "pos": [x, 1.2, z], "rot": [180, 0, 0]}],
         "screw", "M2 × 20 十字盘头自攻螺丝，从底盖沉孔穿过中壳的螺丝柱，拧进上壳的底孔。", "外壳", [0, -30, 0], 0, qty=1, specs={"规格": "M2 × 20"})

# ---------- 线和插头 ----------
cy, ex = YB + 2.3, L / 2
wire = []
for k, m in enumerate(("wire_brown", "wire_red", "wire_orange")):
    z = (k - 1) * 1.15
    wire.append({"type": "tube", "r": 0.5, "smooth": True, "mat": m,
                 "points": [[9.2, cy, z], [ex - 0.8, cy, z], [ex + 4, cy, z], [ex + 12, cy - 0.8, z], [ex + 22, 2.0, z * 1.05], [ex + 34, 1.3, z]]})
plug = [box(ex + 34, ex + 48, 0.0, 2.6, -3.9, 3.9, mat="plug", bevel=0.3, cut=[box(ex + 46, ex + 49, 0.5, 2.1, z - 0.55, z + 0.55) for z in (-2.54, 0, 2.54)])]
part("cable", "三芯线和插头", wire + plug, "wire_red", "棕 = 地，红 = 电源（4.8–6 V），橙 = 信号。线长约 25 cm，3D 里缩短了画。", "附件", [14, -4, 0], 2,
     specs={"线色": "棕 GND / 红 V+ / 橙 信号", "插头": "2.54 mm 间距 3 针"})

spec = {"id": "mg90s", "name": "MG90S 舵机爆炸图", "summary": "金属齿微型舵机：外壳、电机、齿轮、电位器、电路板和螺丝都可以拆开看",
        "source": "外形尺寸：Tower Pro MG90S 规格书；内部布局：拆机照片（示意）", "credit": "示例模型 · 按公开规格书和拆机照片建模，不含任何品牌标志",
        "materials": mats, "groups": {"外壳": "外壳", "机芯": "机芯", "齿轮": "齿轮", "附件": "附件"}, "parts": parts}
Path(__file__).with_name("spec.json").write_text(json.dumps(spec, ensure_ascii=False, indent=1), encoding="utf-8")
print("spec.json：", len(parts), "个零件")
