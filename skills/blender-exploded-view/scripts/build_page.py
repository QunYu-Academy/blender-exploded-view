"""把 build_model.py 的输出（model.glb + parts.json）和展示页模板拼成一个能直接打开的文件夹。

用法：python3 build_page.py 模型输出目录 页面目录 [--offline] [--basic]
  --basic 使用轻量版中性环境，关闭实时棚拍灯组和多通道阴影。
  --offline：把 three.js 复制进页面（vendor/three），断网也能打开；不加就从 jsDelivr 读固定版本 three@0.170.0。
打开方式：页面要从 http 服务读 glb，不能双击 file:// 打开：cd 页面目录 && python3 -m http.server 8000，再开 http://localhost:8000
"""
import html
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
TPL = HERE.parent / "templates" / "viewer"
THREE_VER = "0.170.0"
CDN = f"https://cdn.jsdelivr.net/npm/three@{THREE_VER}"
NEED = ["build", "examples/jsm/controls", "examples/jsm/loaders/GLTFLoader.js", "examples/jsm/loaders/DRACOLoader.js",
        "examples/jsm/loaders/EXRLoader.js", "examples/jsm/libs/fflate.module.js", "examples/jsm/lights", "examples/jsm/environments", "examples/jsm/utils", "examples/jsm/libs/draco"]


def vendor_three(dst):
    """从 ~/.config/blender-exploded-view/node 里的 npm 包复制 three；没有就装一份"""
    tools = Path.home() / ".config" / "blender-exploded-view" / "node"
    src = tools / "node_modules" / "three"
    if not (src / "package.json").exists() or json.loads((src / "package.json").read_text())["version"] != THREE_VER:
        tools.mkdir(parents=True, exist_ok=True)
        if not (tools / "package.json").exists():
            subprocess.run(["npm", "init", "-y"], cwd=tools, check=True, capture_output=True)
        subprocess.run(["npm", "i", "-s", f"three@{THREE_VER}"], cwd=tools, check=True)
    for rel in NEED:
        s, d = src / rel, dst / rel
        d.parent.mkdir(parents=True, exist_ok=True)
        if s.is_dir():
            shutil.copytree(s, d, dirs_exist_ok=True)
        else:
            shutil.copy2(s, d)


def main():
    a = [x for x in sys.argv[1:] if not x.startswith("--")]
    model, page = Path(a[0]), Path(a[1])
    offline = "--offline" in sys.argv
    page.mkdir(parents=True, exist_ok=True)
    info = json.loads((model / "parts.json").read_text(encoding="utf-8"))
    three = "./vendor/three" if offline else CDN
    if offline:
        vendor_three(page / "vendor" / "three")
    t = (TPL / "index.html").read_text(encoding="utf-8")
    t = (t.replace("{{TITLE}}", html.escape(info.get("name") or info["id"])).replace("{{SUMMARY}}", html.escape(info.get("summary", "")))
          .replace("{{CREDIT}}", html.escape(info.get("credit", ""))).replace("{{THREE}}", three))
    (page / "index.html").write_text(t, encoding="utf-8")
    for f in ("viewer.js", "studio.js", "rig.js", "style.css"):
        shutil.copy2(TPL / f, page / f)
    shutil.copy2(model / "model.glb", page / "model.glb")
    if "--basic" not in sys.argv and (model / "studio-light.exr").is_file():
        shutil.copy2(model / "studio-light.exr", page / "studio-light.exr")
        info["studioLight"] = True
    else:
        info.pop("studioLight", None)
    (page / "parts.json").write_text(json.dumps(info, ensure_ascii=False), encoding="utf-8")
    for f in model.glob("*.png"):          # 渲染图（render_views.py）一起带上，可以当封面
        (page / "renders").mkdir(exist_ok=True)
        shutil.copy2(f, page / "renders" / f.name)
    kb = sum(p.stat().st_size for p in page.rglob("*") if p.is_file()) / 1024
    print(f"页面已生成：{page}（{len(info['parts'])} 个零件，{kb:.0f} KB，three.js {'本地' if offline else 'CDN'}）")
    print(f"预览：cd {page} && python3 -m http.server 8000  然后打开 http://localhost:8000")


if __name__ == "__main__":
    main()
