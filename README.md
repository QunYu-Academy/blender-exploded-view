<img src=".claude-plugin/icon.png" alt="" width="96" align="right">

# Blender 3D 爆炸图展示页

群鱼学院 · `v1.2.0` · `$blender-exploded-view` · MIT

把一件真实产品做成能转、能拆、能点开看每个零件的网页。给 Agent 说明书、产品照片或 CAD 文件，它用 Blender 按真实尺寸精细建模（圆角、挖孔、渐开线齿轮、螺丝刀槽、线缆都是真建出来的），查穿模、和照片同角度对比，最后生成一个可交互的展示页：

- [**写实棚拍**](skills/blender-exploded-view/references/studio.md) 采用 Cycles、HDR 环境反射和面光源，可另存带灯光的 Blender 场景。
- **网页实时光影**　默认棚拍后生成网页时，五盏矩形灯、HDR 反射和投影会随拆解更新。可用 `build_page.py` 的 `--basic` 选项生成轻量版。
- **装好视角**：随意旋转、缩放，正面 / 侧面 / 顶面 / 斜视一键切换
- **爆炸视角**：滑块控制拆开多少，零件按拆卸顺序依次飞出，可以打开编号
- **零件视角**：只看一个零件，规格卡片写着尺寸、材质、数量、说明；打开“透视”看它在整机里的位置
- 电脑和手机都能用，成品是一个文件夹，放到任何静态网站上就能访问

![MG90S 爆炸图渲染](examples/mg90s/preview/render_exploded.jpg)

| 爆炸视角 | 零件视角 | 手机 |
|---|---|---|
| ![](examples/mg90s/preview/desktop_2_exploded.jpg) | ![](examples/mg90s/preview/desktop_4_part.jpg) | ![](examples/mg90s/preview/phone_3_numbers.jpg) |

上面是仓库里的完整示例 [examples/mg90s](examples/mg90s/)：MG90S 舵机，16 个零件，外形尺寸按规格书。装好时穿模 0 对，拆开后零件互不遮挡，截图验收报错 0。

## 它怎么做

1. **装环境**：检查 Blender（没有就自动装：macOS Homebrew、Windows winget、Linux snap / 官方包）、Python 检查库、截图用的 Playwright
2. **收资料**：说明书、多角度照片、规格书、CAD，记下每个尺寸的出处
3. **定几何来源**：装配好的 CAD > 仿真模型 > 单件 CAD + 说明书 > 规格书 + 照片自建；不用 AI 生成的 3D 外形
4. **写描述文件**：用脚本生成 spec.json，尺寸是变量，零件按真实能拆的样子分，每个零件写好拆卸方向
5. **Blender 建模** → `model.glb` + `parts.json` + `model.blend`
6. **查精度**：尺寸核对、装好时两两查穿模（要求 0）、网格封闭、拆开后不重叠
7. **渲染对比**：Cycles 棚拍渲染和照片同一个角度，并排、叠加、做差异图，逐张看
8. **生成展示页并验收**：电脑、手机各拍一组截图，查报错和跑出画面的零件

详细步骤见 [SKILL.md](skills/blender-exploded-view/SKILL.md)，描述文件格式见 [spec-format.md](skills/blender-exploded-view/references/spec-format.md)，精度规矩和踩过的坑见 [precision.md](skills/blender-exploded-view/references/precision.md)。

## 安装

**Claude Code**

```
/plugin marketplace add QunYu-Academy/blender-exploded-view
/plugin install blender-exploded-view@blender-exploded-view
```

**Codex / 其他支持 Skill 的 Agent**：把 `skills/blender-exploded-view/` 复制到 Agent 的 skills 目录（Codex 是 `~/.codex/skills/`，Claude Code 是 `~/.claude/skills/`），或者：

```
npx skills add QunYu-Academy/blender-exploded-view
```

然后对 Agent 说：“照着这份说明书 / 这几张照片做一个可以拆开看的 3D 爆炸图展示页”。

## 需要什么

- Blender 4.2 以上（Skill 会帮你装）
- Python 3.9+（numpy、trimesh；有 STEP 文件时再装 cascadio）
- Node 18+（截图验收用 Playwright，Skill 会装在 `~/.config/blender-exploded-view/node`）

## 目录

```
skills/blender-exploded-view/
  SKILL.md                 步骤和规矩
  scripts/                 setup_env.sh · build_model.py · check_model.py · render_studio.py · render_views.py · compare.py · step_to_mesh.py · build_page.py · shots.mjs
  templates/viewer/        展示页模板（three.js 0.170）
  references/              spec-format.md · precision.md · studio.md · checklist.md
examples/mg90s/            完整示例：make_spec.py → spec.json → 模型、渲染、展示页
```

## 许可

MIT。示例模型按公开规格书和拆机照片建模，不含任何品牌标志。
