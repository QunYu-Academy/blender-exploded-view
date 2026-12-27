---
name: blender-exploded-view
description: 从说明书、产品照片或 CAD 文件，用 Blender 高精度建出可以拆开的 3D 模型，做成一个可交互的展示页：装好视角、爆炸视角（滑块控制拆开多少）、单个零件视角，带零件清单、编号、规格卡片，电脑和手机都能用。用户说“做个 3D 爆炸图”“把这个产品做成可以拆开看的 3D”“照着说明书 / 照片建 3D 模型”“做一个能转能拆的产品展示页”“零件拆解图”“3D 产品展示”时使用。没装 Blender 会先帮用户装上。
---

# Blender 3D 爆炸图展示页

把一件真实产品变成能转、能拆、能点开看每个零件的网页。成品是一个文件夹（`index.html` + `model.glb` + `parts.json`），任何静态网站都能放。

**做法的核心只有一句：精确第一，好看第二，两样都要。** 尺寸从资料里量出来，不估；零件按真实能拆开的样子分；每个细节都用 Blender 的倒角、布尔、渐开线齿轮、样条线建出来，不贴图糊弄；最后用程序查穿模、用渲染图和照片同角度对比，确认对了才交。

目录里的东西：
- `scripts/setup_env.sh`：检查并安装 Blender、Python 检查库、截图用的 Playwright
- `scripts/build_model.py`：描述文件 spec.json → Blender 建模 → `model.glb`、`parts.json`、`model.blend`
- `scripts/check_model.py`：尺寸、装好时的穿模、爆炸后零件是否还叠着
- `scripts/render_studio.py`：默认写实产品棚拍，按 [studio.md](references/studio.md) 设置室内反射、微表面和灯光
- `scripts/render_views.py`：Cycles 棚拍渲染（装好 / 爆炸 / 任意角度），用来和照片对比
- `scripts/compare.py`：照片和渲染图并排 + 叠加对比
- `scripts/step_to_mesh.py`：STEP 装配体拆成一个个零件网格（位置保持装好的样子）
- `scripts/build_page.py`：拼出展示页；`scripts/shots.mjs`：电脑、手机两种尺寸截图验收
- `templates/viewer/`：展示页模板（three.js，不写死任何坐标）
- `references/spec-format.md`：描述文件的全部字段；`references/precision.md`：精度规矩和踩过的坑；`references/checklist.md`：交付前逐条核对
- 仓库里的 `examples/mg90s/`：一个完整的例子（MG90S 舵机，16 个零件），先跑一遍它就知道每一步长什么样

## 第 0 步：环境（没有 Blender 就先装）

```bash
bash <skill 目录>/scripts/setup_env.sh
```

它会依次检查，缺什么装什么，并把 Blender 的路径写到 `~/.config/blender-exploded-view/blender_path`：
- **Blender**（必需，4.2 以上，推荐 4.5 LTS 或更新）：macOS 用 `brew install --cask blender`（没有 Homebrew 就提示去 blender.org 下载），Windows 用 `winget install BlenderFoundation.Blender`，Linux 用 snap / flatpak，都没有就下载官方压缩包到 `~/.local/blender`。
- **Python 的 numpy、trimesh**：检查尺寸和穿模用。拿到 STEP 文件时另外装 `cascadio`。
- **Node + Playwright**：给展示页截图验收，装在 `~/.config/blender-exploded-view/node`，不污染用户的项目。

装 Blender 要下载几百 MB，先告诉用户在装什么、大概多久。装不上（没有包管理器、没有权限）就把下载地址给用户，装好后重跑脚本。后面所有命令里的 `blender` 都用这个文件里记下的路径：`B=$(cat ~/.config/blender-exploded-view/blender_path)`。

## 第 1 步：收资料，记出处

1. 把用户给的所有东西放进工作目录的 `refs/`：说明书 PDF、产品照片、规格书、CAD（STEP / STL / OBJ / URDF）、官网链接。每样记下来源和日期。
2. **照片要多角度**：正面、侧面、顶面、45° 斜视，最好有一张带已知尺寸的东西（尺子、硬币、产品自己标注过的尺寸）。缺角度就向用户要，或者上官网、电商详情页、拆机视频里找。
3. **说明书里找尺寸图和爆炸图**：爆炸图告诉你零件怎么分、从哪个方向拆；零件表告诉你名称、数量、螺丝规格。
4. **许可和品牌**：开源硬件看 LICENSE，页面里写清楚署名和许可；商品的品牌 Logo 不画（画成素面），页面写“示意模型，不含品牌标志”。

## 第 2 步：定几何来源（越靠前越准，能用前面的就不用后面的）

1. **装配好的 CAD**（STEP 装配体、带位置的 glb）：零件形状和装好的位置直接用，零误差。STEP 用 `step_to_mesh.py` 拆成每个零件一份 STL。
2. **仿真模型**（URDF / MJCF + 网格）：按关节树算出每个零件装好的位置。
3. **单个零件的 STL / STEP + 说明书**：每个零件位置照说明书的配合关系摆，每个配合面都要量准。
4. **规格书尺寸 + 照片**：在 spec 里用 Blender 形状自己建（这个 skill 大部分精细功夫在这里）。
5. **绝对不用 AI 生成的 3D 外形**（图生 3D）：背面是空的、比例是猜的、细节糊成一团，做出来一眼假。

有 CAD 的零件和自建的零件可以混用：CAD 的放 `mesh`，缺的（螺丝、线、电路板、标准件）自己建。自建的细节必须收在 CAD 外形以内（见 `references/precision.md`）。

## 第 3 步：量尺寸，列尺寸表

动手建模之前，先在工作目录写 `dims.md`：每个零件的关键尺寸、出处（规格书第几页 / 哪张照片怎么量的）、精度等级（规格书 = 精确；照片量 = ±0.5 mm 级；示意 = 只看布局）。

照片量尺寸的方法（详见 `references/precision.md`）：找同一平面上一个已知长度当比例尺；只量正对镜头的面，斜着的面先换一张正对的照片；量三张取平均；量出来的数和常见规格（M2/M3 螺丝、2.54 mm 排针、标准轴径）对一下，接近的就用标准值。

## 第 4 步：写描述文件 spec.json

用 Python 脚本生成 spec.json（例子：`examples/mg90s/make_spec.py`），不要手写几百行 JSON：尺寸写成变量、零件之间的关系用算式，改一个尺寸全部跟着变。脚本开头的注释写清楚坐标约定和每个尺寸的出处。

- **坐标**：毫米，Y 朝上，产品正面朝 +Z，地面 y = 0，左右居中。上游 CAD 是别的轴向就在脚本开头写换算，并用“正面的按钮在 +Z 一侧”这类看得见的事实核对一遍。
- **怎么分零件**：按真实能拆下来的东西分，一个零件 = 爆炸时一起动的一块。螺丝、垫片每颗单独一个零件（数量多也要分开，拆开时才看得清）。同一个零件由几块形状拼成（`prims` 列表）。
- **精致的关键**（每条都在 `references/precision.md` 里有说明）：所有棱边都有 0.2–0.5 mm 的圆角（`bevel`，默认就有）；孔、槽、沉孔用 `cut` 真的挖出来；外壳做成有壁厚的空壳，里面的零件拆开才看得到；齿轮用 `gear`（渐开线）；螺丝用 `bolt`（头型、刀槽、螺纹）；线缆用 `tube` + `smooth`；文字和刻度用 `text` 做成凸起或凹刻，不贴图；颜色、粗糙度、金属度按照片调。
- **爆炸方向**：每个零件写 `explode`（拆开后相对装好位置的偏移，毫米）和 `order`（先后）。方向就是真实拆卸的方向：螺丝沿自己的轴退出来，盖子往外掀，里面的零件顺着装进去的方向反着出来。一层套一层的，外层走得远、里层走得近，拆开后谁也不挡谁。不写 `explode` 就按 spec 的 `explode.mode` 自动算（只适合粗看）。

字段全集见 `references/spec-format.md`。

## 第 5 步：建模

```bash
B=$(cat ~/.config/blender-exploded-view/blender_path)
$B -b --factory-startup -P <skill>/scripts/build_model.py -- spec.json out
```

输出 `out/model.glb`（每个零件一个节点）、`out/parts.json`（名称、规格、尺寸、爆炸方向）、`out/model.blend`（可以用 Blender 打开看、手工微调后再导出）。最后一行 `BUILD {...}` 打印零件数、三角面数、整机尺寸、glb 大小：整机尺寸先和规格书对一下。三角面一般控制在 30 万以内、glb 10 MB 以内，手机才流畅；太大就降 `seg`、给 CAD 网格设 `max_tris`，或在 spec 里写 `"draco": true` 压缩。

## 第 6 步：查精度和穿模（必须做到 0）

```bash
python3 <skill>/scripts/check_model.py out spec.json
```

- **装好时穿模**：两两检查，零件 A 的表面有没有扎进零件 B 超过 0.05 mm。要求 **0 对**。贴在一起的面不算。
- **尺寸**：spec 里写了 `expect` 的零件和整机逐个核对。
- **不封闭的网格**：有的话那块形状建坏了（常见：倒角大过板厚、布尔挖穿了边），要修。
- **爆炸后还叠着的**：拆开以后包围盒还重叠一大半的零件，说明爆炸方向或距离不够，调 `explode`。

有穿模先怀疑**自己加的细节**（螺丝杆比孔粗、线穿过了别的零件、薄片倒角），再怀疑位置。修法见 `references/precision.md` 的“穿模怎么修”。

## 第 7 步：写实棚拍与实物比对

默认使用 `render_studio.py`。建模前根据 [棚拍指南](references/studio.md) 给材质设置 finish，处理有孔平端面时按需指定 face_axis。先用 16 次采样小图检查布光和纹理，再出高清整机、爆炸图与参考角度。旧项目需要还原原先光照时可继续使用 render_views.py。

```bash
"$B" -b out/model.blend --python-exit-code 1 -P <skill>/scripts/render_studio.py -- out iso exploded 35,20 --size 2400 --height 1600 --samples 128 --save
python3 <skill>/scripts/compare.py out/compare.jpg refs/photo_iso.jpg out/studio_35_20.png
```

交付带灯光的 studio_*.blend 副本和高清图，同时保留原始模型。网页由 WebGL 实时渲染，单独验收。

**自己逐张看对比图**（Read 图片），一项项核对：外轮廓、长宽高比例、孔和按钮的位置、颜色深浅、文字和刻度的位置、圆角大小。看叠加图和差异图最快：轮廓对不上的地方会出现双边。对不上就回第 3 步改尺寸，不要凭感觉微调。

## 第 8 步：生成展示页并验收

```bash
python3 <skill>/scripts/build_page.py out page --offline     # --offline：three.js 一起复制进去，断网也能打开
node <skill>/scripts/shots.mjs page shots
```

输出目录中有默认棚拍的 `studio-light.exr` 时，页面启用五盏矩形灯、AgX、动态遮挡和地面接触阴影。核对高光、内腔和底座时，按 [棚拍指南](references/studio.md) 固定相机与画幅，分别保存网页截图和 Cycles 图。低性能设备可另建目录并加 `--basic` 生成轻量版。

展示页有三种看法：**装好**、**爆炸**（底部滑块控制拆开多少，零件按 order 依次飞出）、**零件**（只留选中的一个居中放大；打开“透视”就把其他零件变半透明，看它在整机里的位置）。左边零件清单（按组、带编号、可搜索），右边规格卡片，“编号”在模型上标出每个零件，还有正面、侧面、顶面、斜视和自动旋转。点零件选中，双击进零件视角，键盘 E 切换爆炸、方向键换零件、Esc 取消。手机上零件表收在底部，模型自动放在没被挡住的那块区域正中。

`shots.mjs` 在电脑（1440×900）和手机（390×844）上各拍 5 张：装好、爆炸、编号、零件、透视。它会报告页面报错和跑出画面的零件，两项都要是“无”。**截图要自己逐张看**：模型在不在画面中间、有没有被面板挡住、颜色对不对、编号标签有没有挤在一起、手机上能不能看清。

本地预览：`cd page && python3 -m http.server 8000`，打开 http://localhost:8000（不能双击 file:// 打开，浏览器不让读 glb）。

## 第 9 步：交付和汇报

交给用户：`page/` 文件夹（可以直接放到任何静态网站：Cloudflare Pages、GitHub Pages、Vercel、自己的服务器）、`spec.json` 和生成它的脚本（以后改尺寸重跑就行）、渲染图、对比图。

汇报用中文、先说结论：做完没有、页面在哪、怎么打开；然后给具体数字（零件数、整机尺寸和规格书差多少、穿模几对、三角面数和文件大小、截图报错几个）；最后老实说哪些是精确的（规格书、CAD）、哪些是照片量的、哪些是示意（看不到的内部结构、没有资料的零件），以及哪里和资料不一致。

## 规矩（都是真出过问题的）

- 测试没跑完不说“通过”；截图没看过不说“没问题”。
- 用户指出模型不对，先查证再回答，是就认，改好说清原因。
- 尺寸不确定就标“示意”，不编精确数字；资料互相矛盾时以说明书和规格书为准，并在汇报里写出来。
- 品牌 Logo 不画；开源项目写清署名和许可。
- 要露出来的面（屏幕、指示灯、接口、刻度）一定朝外：建完从正面打射线或看渲染图确认，前面没有被别的零件挡住。
