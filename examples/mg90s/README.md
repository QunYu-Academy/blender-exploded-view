# 示例：MG90S 舵机爆炸图

16 个零件：底盖、中壳（带安装耳）、上壳、控制板、电机、电位器、两级金属齿轮、齿轮轴、输出轴、舵盘、舵盘螺丝、4 颗外壳长螺丝、三芯线和插头。
外形尺寸按 Tower Pro MG90S 规格书，内部布局按拆机照片（示意）。

```bash
S=../../skills/blender-exploded-view/scripts
B=$(cat ~/.config/blender-exploded-view/blender_path)
python3 make_spec.py                                                   # → spec.json
$B -b --factory-startup -P $S/build_model.py -- spec.json out           # → out/model.glb、parts.json、model.blend
python3 $S/check_model.py out spec.json                                 # 穿模 0 对、网格全封闭、爆炸后不叠
$B -b out/model.blend -P $S/render_views.py -- out iso exploded front   # Cycles 渲染图
python3 $S/build_page.py out page --offline                             # 展示页
node $S/shots.mjs page shots                                            # 电脑 + 手机截图验收
cd page && python3 -m http.server 8000                                  # 打开 http://localhost:8000
```

上次运行结果：16 个零件，76,624 个三角面，glb 2.7 MB；装好时穿模 0 对，不封闭网格 0 个，爆炸后重叠 0 对；10 张截图报错 0、跑出画面的零件 0。
