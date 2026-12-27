# 产品棚拍与实时预览

从 build_model.py 输出的干净 model.blend 开始。保留零件、材质编号和装配坐标，另存带相机和灯光的场景。先小图判断材质和灯位，再出大图。

## 操作

```bash
S="$HOME/.codex/skills/blender-exploded-view"
B=$(cat "$HOME/.config/blender-exploded-view/blender_path")
"$B" -b out/model.blend --python-exit-code 1 -P "$S/scripts/render_studio.py" -- out iso exploded --size 960 --height 640 --samples 16 --label preview
"$B" -b out/model.blend --python-exit-code 1 -P "$S/scripts/render_studio.py" -- out iso exploded --size 2400 --height 1600 --samples 128 --save
python3 "$S/scripts/build_page.py" out page --offline
node "$S/scripts/shots.mjs" page shots
```

- 视角支持 iso、front、side、top、back、exploded 和自定义的 35,20 或 exploded:30,17。可用 --hide cover,bolt1,bolt2 隐藏指定 ID 制作开盖图，ID 按实际清单填写。加 --label cut 使文件名与整机区分。不要用开盖图暗示实机可敞盖运行。
- 深色台面使用 --theme slate，浅色使用 --theme pearl，透明底使用 --transparent。对比图固定相机和曝光。默认 78 mm 镜头，按当前可见部件的投影范围取景。五盏矩形面光源按模型尺度调整面积与功率。光线过暗先看材质基色与反射环境，再试 --exposure 0.3。
- 默认读取 Blender 自带的 studio.exr，并写入 studio-light.exr 供网页使用。该文件为 Greg Zaal / Poly Haven 的 CC0 环境图，见 Blender 安装目录 datafiles/studiolights/world/license.txt。没有内置图时用面光源与中性环境。--hdri 可指向自有 HDR 或 EXR，--rotation 以度调整方向。自选环境文件会打包进 --save 生成的场景，分享前检查许可。网页只自动使用默认灯光文件，复用输出目录时留意已有的 studio-light.exr。
- 自动尝试本机可用的 Cycles 设备。遇到显存或设备驱动问题用 --cpu。--save 输出 studio_iso.blend 和 studio_exploded.blend 等场景副本，原始 model.blend 保持不变。相机、灯光、细节节点只作用于棚拍场景。切换设备后先渲一帧，核实环境图可用。
- 保留 render_views.py 供旧项目复现。三维网页用 Three.js 环境反射、阴影贴图与表面微纹理近似，不能把网页截图标成 Cycles 成片。

## 材质选择

在 spec 的 materials 中明确写出 finish。它使用物体局部坐标和米制空间生成微表面与粗糙度变化。已连接凹凸或粗糙度贴图时保留原节点。数值仅供试灯，按参考实物修改。

```json
{
  "blue_paint": {"color":"#14578b","metal":0.03,"rough":0.35,"clearcoat":0.22,"clearcoat_rough":0.26,"finish":"enamel"},
  "shaft": {"color":"#b5c3cc","metal":0.96,"rough":0.24,"finish":"machined"},
  "foundry": {"color":"#414750","metal":0.7,"rough":0.53,"finish":"cast"},
  "seal": {"color":"#202126","metal":0,"rough":0.66,"finish":"rubber"}
}
```

喷漆层按非金属面处理。裸露机加工金属需要可辨的亮带与暗带。近看加工纹默认沿本地 X 轴变化，有明确纹理方向时按实际零件调整。避免给所有零件统一加划痕、油污或磨损。只对确有平端面的零件使用 face_axis，防止螺孔边缘的平滑法线扩散到端面。

## 检查成片

1. 整机图中核对接地、明暗分离、漆面颗粒、紧固件边缘和高光。特别检查接地阴影是否悬浮、有无大面积过曝和意外硬边。
2. 爆炸图中检查前后层次，零件不得切出画面。内腔和外壳材质应符合资料。开盖视图按需另做。
3. 对动画抽看起始、分离中途、完全分离、复位和近景。帧间固定光源，控制闪烁。报告实际输出尺寸、采样上限、是否降噪、静态检查与动画检查的范围。
4. 网页在断网环境测试主视图和单件放大。只有生成过默认 studio-light.exr 的页面会自动加载它，缺失时保留中性环境。

## 参考源与取舍

以下是实现思路出处。此目录的程序独立编写，无需安装这些仓库或连接远程渲染服务。

- [backyard-pov 场景参数](https://github.com/RezAIT00/agent-demos/blob/e10f51f88e4dcf0127054dd5504badad353a0dc7/prompts/backyard-pov/generations/opus-5.6-claude-code-team/source/core/settings.py) 与 [分层材质](https://github.com/RezAIT00/agent-demos/blob/e10f51f88e4dcf0127054dd5504badad353a0dc7/prompts/backyard-pov/generations/opus-5.6-claude-code-team/source/work/DOOR/mats.py)。借鉴分档采样、辅助通道降噪、多尺度表面细节。本地支持 Metal，未带入户外场景及做旧素材。
- [blender-skills 产品布光](https://github.com/arjun988/blender-skills/blob/357fc8f940ecebb71ded65d114c1f4b8ee115c26/.claude/skills/lighting/references/cinematic-light-rigs.md) 与 [材质参数参考](https://github.com/arjun988/blender-skills/blob/357fc8f940ecebb71ded65d114c1f4b8ee115c26/.claude/skills/materials/references/surface-recipes.md)。采用大面积柔光、轮廓灯、底面反射和喷漆分层。根据产品大小独立计算灯光功率。
- [mcp-for-blender 环境图导入](https://github.com/ahujasid/mcp-for-blender/blob/ed60f22a78d1a30e57178622092dcb6bda0fa9e6/addon.py#L3298-L3365)。参考 HDR 线性色彩处理和打包方式。使用本机环境图，未引入插件或网络下载代码。
