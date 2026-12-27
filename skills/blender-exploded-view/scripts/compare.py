"""实物照片和渲染图并排拼一张对比图（同一个角度），自己逐张看：轮廓、比例、孔位、颜色、标签位置。

用法：python3 compare.py 输出.jpg 照片1.jpg 渲染1.png [照片2.jpg 渲染2.png ...]
每一行左边是照片、右边是渲染，统一缩到同样高度；还会叠一张 50% 混合图（第三列），轮廓对不上一眼就看得出来。
"""
import sys

from PIL import Image, ImageChops, ImageDraw

out, files = sys.argv[1], sys.argv[2:]
assert files and len(files) % 2 == 0, "照片和渲染要成对给"
H = 520
rows = []
for photo, render in zip(files[0::2], files[1::2]):
    a, b = Image.open(photo).convert("RGB"), Image.open(render).convert("RGBA")
    bg = Image.new("RGBA", b.size, (236, 238, 241, 255))
    b = Image.alpha_composite(bg, b).convert("RGB")
    a = a.resize((int(a.width * H / a.height), H))
    b = b.resize((int(b.width * H / b.height), H))
    w = max(a.width, b.width)
    mix = Image.blend(a.resize((w, H)), b.resize((w, H)), 0.5)
    edge = ImageChops.difference(a.resize((w, H)).convert("L"), b.resize((w, H)).convert("L"))
    row = Image.new("RGB", (a.width + b.width + w * 2 + 30, H + 26), "white")
    x = 0
    for im, t in ((a, "照片"), (b, "渲染"), (mix, "叠加 50%"), (edge.convert("RGB"), "差异")):
        row.paste(im, (x, 26))
        ImageDraw.Draw(row).text((x + 6, 6), t + "  " + (photo if t == "照片" else render if t == "渲染" else ""), fill="black")
        x += im.width + 10
    rows.append(row)
W = max(r.width for r in rows)
sheet = Image.new("RGB", (W, sum(r.height for r in rows)), "white")
y = 0
for r in rows:
    sheet.paste(r, (0, y))
    y += r.height
sheet.save(out, quality=88)
print("对比图：", out)
