# 描述文件 spec.json

一个产品一份。最好用 Python 脚本生成（尺寸写成变量），例子见仓库的 `examples/mg90s/make_spec.py`。

## 顶层

```jsonc
{
  "id": "mg90s",                       // 英文 id，用作文件名
  "name": "MG90S 舵机爆炸图",           // 页面标题
  "summary": "一句话介绍，显示在标题下面",
  "source": "尺寸出处：规格书、说明书第几页、照片",
  "credit": "页面右下角的署名 / 许可说明",
  "materials": { "<名字>": { ... } },  // 见「材质」
  "groups": { "外壳": "外壳", "机芯": "机芯" },   // 零件表分组：组 id → 显示名
  "views": { "back": [0, 0.2, -1] },  // 可选：额外的镜头方向（three 坐标，从模型中心指向镜头）
  "explode": { "mode": "radial", "scale": 1.0 },   // 零件没写 explode 时自动算：radial 从中心往外，axis 沿 axis 方向分层
  "draco": false,                      // true：glb 用 Draco 压缩（大模型用）
  "expect": { "size": [32.5, 32.6, 12.2], "tol": 0.5 },   // 可选：整机外形应为多少，check_model.py 核对
  "parts": [ ... ]
}
```

## 零件 parts[]

```jsonc
{
  "id": "bottom_cover",                // 唯一，英文；网页按它找节点
  "name": "底盖",                       // 零件表和卡片上的名字
  "desc": "这是什么、装在哪、起什么作用",
  "group": "外壳",                      // 对应 groups
  "mat": "case",                       // 默认材质（形状可以单独写 mat 覆盖）
  "qty": 1,                            // 卡片上显示的数量（同样的螺丝也建议每颗一个零件，qty 写 1）
  "specs": { "沉孔": "Ø3.8 深 1.2 × 4" },   // 卡片上的规格行（外形尺寸、材质会自动加）
  "explode": [0, -16, 0],              // 拆开后的偏移（毫米，three 坐标）
  "order": 1,                          // 拆开的先后：小的先走
  "pivot": [0, 0, 0],                  // 可选：节点原点（默认零件包围盒中心）
  "expect": { "size": [22.8, 4.0, 12.2], "tol": 0.2 },   // 可选：外形核对（宽 x、高 y、深 z）
  "smooth_angle": 32,                  // 可选：大于这个角度的棱是硬边
  "prims": [ ... ]                     // 拼成这个零件的形状
}
```

## 形状 prims[]

所有形状都可以写：`pos`（中心，毫米）、`rot`（three 的 XYZ 欧拉角，度：先绕 Z、再绕 Y、再绕 X，等于矩阵 Rx·Ry·Rz）、`mat`、`bevel`（棱边圆角，毫米）、`cut`（挖掉的形状列表，见下）。
坐标都是**整机坐标**（不是相对零件），`cut` 里的形状也是整机坐标。

| type | 参数 | 用在哪 |
|---|---|---|
| `box` | `size [x,y,z]`；默认 `bevel` 0.3（自动不超过最薄处的 1/4） | 外壳、板子、块 |
| `cyl` | `r`、`h`、`axis`（x/y/z，默认 y）、`r2`（顶面半径 → 锥台）、`r_in`（内径 → 管子 / 垫圈）、`seg`（默认 64） | 轴、柱、电机、垫圈 |
| `lathe` | `profile [[半径, 高度], ...]`（沿 axis 旋转）、`phi [起, 止]`（只转一部分）、`seg` | 旋钮、瓶子、轴座、阶梯轴、螺丝头 |
| `torus` | `R`（大半径）、`r`（管半径）、`axis` | 密封圈、轮胎 |
| `sphere` | `r`、`scale [sx,sy,sz]`（椭球） | 按钮帽、球头 |
| `extrude` | `shape [[x,y], ...]`（XY 平面外轮廓）、`holes [[[x,y],...], ...]`（内孔轮廓）、`circles [[cx,cy,r], ...]`（圆孔）、`depth`（沿 Z，居中）、`round`（轮廓拐角圆角）、`edge`（棱边真圆弧，比 bevel 更圆润） | 安装耳、法兰、面板、舵盘、异形板 |
| `gear` | `teeth`、`module`、`depth`、`bore`（孔径）、`hub_r`/`hub_h`（轮毂）、`backlash`（齿侧间隙，默认 0.04·m/0.3）、`pressure_angle`（默认 20°）；齿轮轴沿局部 Z，用 `rot: [-90,0,0]` 转成竖着 | 齿轮（真渐开线齿形） |
| `tube` | `points [[x,y,z], ...]`、`r`、`smooth`（true：走样条曲线，线缆自然弯） | 线缆、软管、弯管 |
| `loft` | `axis`、`sections [[t, c1, c2, 宽, 高, 方度], ...]`（方度 2 = 椭圆，越大越方） | 机壳曲面、把手、鼠标外壳 |
| `bolt` | `d`、`l`、`head`（hex / socket / pan / flat）、`drive`（phillips / hex / slot / none）、`thread`（true 画螺纹）、`dk`/`k`（头径 / 头高）；头朝 +Y、杆朝 −Y，`pos` 是头的底面 | 每颗螺丝 |
| `text` | `text`、`size`（字高）、`depth`（凸起厚度）、`font`（字体文件路径；中文必须给中文字体，例如 macOS 的 `/System/Library/Fonts/STHeiti Medium.ttc`）、`align`；字面朝 +Z，底面在 `pos` | 型号、刻度、按键字 |
| `mesh` | `file`（stl / obj / ply / glb，相对 spec 所在目录）、`scale`（文件单位换成毫米的倍数：米制 STL 写 1000）、`max_tris`（超过就减面） | 有现成 CAD 的零件 |
| `decal` | `image`（png，带透明）、`size [宽,高]`；贴在局部 +Z 面上 | 只有照片里的复杂印刷图案（尽量用 text） |
| `array` | `count`、`item {形状}`、`step [dx,dy,dz]`（直线排列）或 `around [x,y,z]` + `axis`（绕轴均布）、`rot_step` | 花键齿、散热片、一排孔 |

### cut：挖孔挖槽

```jsonc
{"type": "box", "size": [22.8, 4, 12.2], "pos": [0, 2, 0], "bevel": 0.5,
 "cut": [
   {"type": "cyl", "r": 1.05, "h": 6, "pos": [9.9, 2, 4.6]},          // 通孔
   {"type": "cyl", "r": 1.9, "h": 2.2, "pos": [9.9, 0.1, 4.6]},       // 沉孔
   {"type": "box", "size": [20.8, 2.2, 10.2], "pos": [0, 3.9, 0]}      // 掏空成盒子
 ]}
```

刀具一个一个挖（重叠的刀具不会互相干扰）。刀具要比被挖的面多出 0.5–1 mm，不要正好齐平（齐平的面布尔会出碎片）。挖完再倒角的边是锐的；想要孔口也有圆角，就先挖再给零件整体加一个 `lathe` 倒角环，或者用 `extrude` 的 `holes` 直接画轮廓。

## 材质

```jsonc
"materials": {
  "case": { "preset": "smoke", "color": "#2b2830", "alpha": 0.9, "rough": 0.22, "label": "半透明黑色 PA 塑料" }
}
```

字段：`color`（照片里取的 sRGB 颜色，脚本会换成线性值）、`metal`（0–1）、`rough`（0–1）、`alpha`（<1 半透明）、`clearcoat`（烤漆、电路板阻焊层的亮面）、`transmission`（玻璃）、`ior`、`sheen`（布料）、`aniso`（拉丝金属）、`emit` + `emit_strength`（发光：指示灯、屏幕）、`image`（贴图）、`label`（卡片上显示的材质名）。

预设（`preset` 或直接用名字当材质）：aluminum、anodized_black、steel、chrome、brass、copper、plastic_black、plastic_white、abs_grey、rubber、pcb_green、pcb_black、glass、smoke、wood、fabric。

## 输出的 parts.json（网页读它）

`build_model.py` 写出：每个零件的 `id`、`name`、`desc`、`group`、`qty`、`specs`、`material`、`center`（毫米）、`size`（外形，毫米）、`explode`、`order`、`tris`；顶层的 `name`、`summary`、`credit`、`groups`、`views`、`size_mm`、`materials`。网页不写死任何坐标，全部从 `model.glb` 和这个文件来。

### 产品棚拍选项

材料可添加 `"finish":"enamel"`、`"machined"`、`"cast"` 或 `"rubber"`。零件可添加 `"face_axis":"x"`（也支持 y、z，对应装配坐标），仅在该轴垂直于机加工端面时使用。脚本对平行于此轴的面法线取消平滑，避免布尔孔边缘拖影。选材示例和出图命令见 [studio.md](studio.md)。
