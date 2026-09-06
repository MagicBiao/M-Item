"""生成 M-Item 应用图标（favicon + PWA 图标）。一次性脚本，产物已提交仓库。"""
from pathlib import Path

from PIL import Image, ImageDraw

OUT = Path(__file__).resolve().parents[1] / "frontend" / "public"
BG = (79, 110, 242)          # 靛蓝
FG = (255, 255, 255)


def draw_icon(size: int) -> Image.Image:
    s = size * 4  # 超采样抗锯齿
    img = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    radius = int(s * 0.24)
    d.rounded_rectangle([0, 0, s, s], radius=radius, fill=BG)
    # 用粗线条画一个 "M"
    w = int(s * 0.13)
    pts = [
        (s * 0.22, s * 0.74),
        (s * 0.22, s * 0.30),
        (s * 0.50, s * 0.58),
        (s * 0.78, s * 0.30),
        (s * 0.78, s * 0.74),
    ]
    d.line(pts, fill=FG, width=w, joint="curve")
    # 圆头端点
    r = w // 2
    for p in (pts[0], pts[-1]):
        d.ellipse([p[0] - r, p[1] - r, p[0] + r, p[1] + r], fill=FG)
    return img.resize((size, size), Image.LANCZOS)


OUT.mkdir(parents=True, exist_ok=True)
draw_icon(512).save(OUT / "icons" / "icon-512.png")
draw_icon(192).save(OUT / "icons" / "icon-192.png")
draw_icon(64).save(OUT / "favicon.png")
print("icons generated:", OUT)
