"""Tile test frames into one image: contact_sheet.py <dir> <out.png> f0 f60 ..."""
import sys
from pathlib import Path
from PIL import Image

d, out, names = Path(sys.argv[1]), sys.argv[2], sys.argv[3:]
ims = [Image.open(d / f"{n}.png").convert("RGB") for n in names]
w, h = ims[0].size
cols = 5
rows = (len(ims) + cols - 1) // cols
o = Image.new("RGB", (w * cols, h * rows), "white")
for i, im in enumerate(ims):
    o.paste(im, ((i % cols) * w, (i // cols) * h))
o.save(out)
