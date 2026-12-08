"""Cut a character out of a painted image (transparent PNG), keeping soft watercolour edges.

Needs rembg (MIT) and Pillow. Default model: BiRefNet-general (MIT); u2net and isnet-general-use also work.
  python scripts/cutout.py <image> <out_dir> [model]
Writes <out_dir>/<name>.png (RGBA, cropped with margin) and <out_dir>/<name>-check.png
(the cut-out on a checkerboard, dark green and sky blue, to judge the edges).
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter
from rembg import new_session, remove

src = Path(sys.argv[1])
out_dir = Path(sys.argv[2])
model = sys.argv[3] if len(sys.argv) > 3 else "birefnet-general"
name = src.stem

img = Image.open(src).convert("RGB")
mask = remove(img, session=new_session(model), only_mask=True)  # L, 0..255, soft
a = np.asarray(mask).astype(np.float32) / 255.0
# soften only the very edge a touch so it reads as watercolour, not a hard sticker
a = np.asarray(Image.fromarray((a * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))).astype(np.float32) / 255
a[a < 0.03] = 0
rgba = np.dstack([np.asarray(img), (a * 255).astype(np.uint8)])
cut = Image.fromarray(rgba, "RGBA")
bbox = cut.getchannel("A").point(lambda v: 255 if v > 8 else 0).getbbox()
m = 24
bbox = (max(bbox[0] - m, 0), max(bbox[1] - m, 0), min(bbox[2] + m, cut.width), min(bbox[3] + m, cut.height))
cut = cut.crop(bbox)
out_dir.mkdir(parents=True, exist_ok=True)
cut.save(out_dir / f"{name}.png")

# check sheet: checkerboard | dark green | sky blue
w, h = cut.size
tiles = []
cb = Image.new("RGB", (w, h), (255, 255, 255))
px = cb.load()
for y in range(h):
    for x in range(w):
        if (x // 16 + y // 16) % 2:
            px[x, y] = (200, 200, 200)
for bg in (cb, Image.new("RGB", (w, h), (40, 70, 45)), Image.new("RGB", (w, h), (170, 210, 240))):
    t = bg.copy(); t.paste(cut, (0, 0), cut); tiles.append(t)
sheet = Image.new("RGB", (w * 3 + 20, h), (255, 255, 255))
for i, t in enumerate(tiles):
    sheet.paste(t, (i * (w + 10), 0))
sheet.save(out_dir / f"{name}-check.png")
print("saved", out_dir / f"{name}.png", cut.size, "model", model)
