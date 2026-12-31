"""One story object in a rendered video: exactly one copy in every frame, and one size (held or set down).

  python scripts/check_prop.py VIDEO.mp4 assets/props/THING.png

The object is found by its colour, so this suits a prop with a strong colour of its own that the painting
does not share. A copy more than half hidden reads as a wrong size: look at the frames it names.
Needs numpy, Pillow, scipy and ffmpeg.
"""
import colorsys
import json
import subprocess
import sys

TOLERANCE = 0.10


def problems(frames):
    """frames = one list of copy sizes (pixels) per video frame -> {problem: [frame numbers]}."""
    singles = sorted(f[0] for f in frames if len(f) == 1)
    usual = singles[len(singles) // 2] if singles else 0
    found = {"no copy": [i for i, f in enumerate(frames) if not f],
             "two or more copies": [i for i, f in enumerate(frames) if len(f) > 1],
             f"size more than {TOLERANCE:.0%} off the usual {usual} px (half size)":
                 [i for i, f in enumerate(frames) if len(f) == 1 and abs(f[0] - usual) > TOLERANCE * usual]}
    return {k: v for k, v in found.items() if v}


def copies(rgb, colour):
    """Longest side of every patch of `colour` (r, g, b) in an HxWx3 array."""
    import numpy as np
    from scipy import ndimage
    hue, sat, val = colorsys.rgb_to_hsv(*(c / 255 for c in colour))
    a = rgb.astype(float) / 255
    high, low = a.max(axis=2), a.min(axis=2)
    spread = np.where(high > low, high - low, 1)
    r, g, b = a[..., 0], a[..., 1], a[..., 2]
    h = np.where(high == r, (g - b) / spread, np.where(high == g, 2 + (b - r) / spread, 4 + (r - g) / spread)) / 6
    off = np.abs((h - hue + 0.5) % 1 - 0.5)
    mask = (off < 0.03) & ((high - low) > 0.75 * sat * high) & (high > 0.5 * val)
    labels, _ = ndimage.label(ndimage.binary_closing(mask, iterations=2))
    least = 0.0007 * mask.size  # smaller patches are tongues, buttons and caption marks
    return [max(s.stop - s.start for s in box) for i, box in enumerate(ndimage.find_objects(labels), 1)
            if (labels[box] == i).sum() > least]


def main(video, prop):
    import numpy as np
    from PIL import Image
    art = np.array(Image.open(prop).convert("RGBA"))
    colour = np.median(art[art[..., 3] > 200][:, :3], axis=0)
    stream = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                                 "stream=width,height", "-of", "json", video]))["streams"][0]
    w, h = stream["width"] // 2, stream["height"] // 2  # half size is enough to measure, and four times faster
    pipe = subprocess.Popen(["ffmpeg", "-v", "error", "-i", video, "-vf", f"scale={w}:{h}", "-f", "rawvideo", "-pix_fmt", "rgb24", "-"],
                            stdout=subprocess.PIPE)
    frames = []
    while len(raw := pipe.stdout.read(w * h * 3)) == w * h * 3:
        frames.append(copies(np.frombuffer(raw, np.uint8).reshape(h, w, 3), colour))
    if pipe.wait() or not frames:
        print("Could not read the video.")
        return 2
    found = problems(frames)
    for what, where in found.items():
        print(f"{what}: {len(where)} of {len(frames)} frames, first at frame {where[0]}")
    print("FAIL" if found else f"OK: one copy, one size, in all {len(frames)} frames")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
