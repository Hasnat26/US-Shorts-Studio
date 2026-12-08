"""Pull check frames from a final MP4 with the Shorts unsafe zones tinted red, and tile them.

Run (Python with Pillow; ffmpeg on PATH):
    python scripts/check_frames.py out/demo.mp4 out/check 0.3 2.5 5.0
Writes <outdir>/t<sec>.png and <outdir>/sheet.png.
Unsafe = bottom 25% (y >= 1440) and right 15% (x >= 918) of 1080 x 1920.
"""
import subprocess
import sys
from pathlib import Path

from PIL import Image

mp4, out, times = sys.argv[1], Path(sys.argv[2]), sys.argv[3:]
out.mkdir(parents=True, exist_ok=True)
vf = ("drawbox=x=0:y=1440:w=1080:h=480:color=red@0.28:t=fill,drawbox=x=918:y=0:w=162:h=1440:color=red@0.28:t=fill,"
      "drawbox=x=0:y=1437:w=1080:h=4:color=red@0.9:t=fill,drawbox=x=916:y=0:w=4:h=1440:color=red@0.9:t=fill,scale=360:-1")
names = []
for t in times:
    p = out / f"t{t}.png"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", t, "-i", mp4, "-frames:v", "1", "-vf", vf, str(p)], check=True)
    names.append(p)
ims = [Image.open(p).convert("RGB") for p in names]
w, h = ims[0].size
cols = min(len(ims), 6)
rows = (len(ims) + cols - 1) // cols
sheet = Image.new("RGB", (w * cols, h * rows), "white")
for i, im in enumerate(ims):
    sheet.paste(im, ((i % cols) * w, (i // cols) * h))
sheet.save(out / "sheet.png")
print(out / "sheet.png")
