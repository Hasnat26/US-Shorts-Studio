"""One story object in a rendered video: exactly one copy in every frame, one size (held or set down), no teleport.

  python scripts/check_prop.py VIDEO.mp4 assets/props/THING.png

The object is found by its colour, so this suits a prop with a strong colour of its own that the painting
does not share. A copy more than half hidden reads as a wrong size: look at the frames it names.
Needs numpy, Pillow, scipy and ffmpeg.
"""
import colorsys
import json
import math
import subprocess
import sys

TOLERANCE = 0.10


JUMP = 0.5  # a move of more than half the object in one frame is a teleport, not motion


def problems(frames, expected=None):
    """frames = one list of copies (size, x, y) per video frame; expected = how many the story puts in
    each frame (default 1; None = the object is still coming in, so the frame is left to the eye)
    -> {problem: [frame numbers]}."""
    expected = expected or [1] * len(frames)
    singles = sorted(f[0][0] for f in frames if len(f) == 1)
    usual = singles[len(singles) // 2] if singles else 0
    pairs = list(zip(frames, expected))
    found = {"no copy": [i for i, (f, n) in enumerate(pairs) if n is not None and len(f) < n],
             "too many copies": [i for i, (f, n) in enumerate(pairs) if n is not None and len(f) > n],
             f"size more than {TOLERANCE:.0%} off the usual {usual} px (half size)":
                 [i for i, (f, n) in enumerate(pairs)
                  if n is not None and len(f) == 1 and abs(f[0][0] - usual) > TOLERANCE * usual],
             "jumped": [i for i in range(1, len(frames)) if None not in (expected[i - 1], expected[i])
                        and len(frames[i - 1]) == len(frames[i]) == 1
                        and math.dist(frames[i - 1][0][1:], frames[i][0][1:]) > JUMP * usual]}
    return {k: v for k, v in found.items() if v}


def copies(rgb, colour):
    """(longest side, centre x, centre y) of every patch of `colour` (r, g, b) in an HxWx3 array."""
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
    return [(max(s.stop - s.start for s in box), (box[1].start + box[1].stop) / 2, (box[0].start + box[0].stop) / 2)
            for i, box in enumerate(ndimage.find_objects(labels), 1) if (labels[box] == i).sum() > least]


def colour_of(prop):
    """The prop art's own colour, or None when it is too pale to tell apart from a painting."""
    import numpy as np
    from PIL import Image
    art = np.array(Image.open(prop).convert("RGBA"))
    colour = np.median(art[art[..., 3] > 200][:, :3], axis=0)
    return colour if colorsys.rgb_to_hsv(*(c / 255 for c in colour))[1] > 0.6 else None


def find(video, colour):
    """copies() for every frame of a video, read at half size (enough to measure, four times faster)."""
    import numpy as np
    stream = json.loads(subprocess.check_output(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
                                                 "stream=width,height", "-of", "json", str(video)]))["streams"][0]
    w, h = stream["width"] // 2, stream["height"] // 2
    pipe = subprocess.Popen(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"scale={w}:{h}", "-f", "rawvideo",
                             "-pix_fmt", "rgb24", "-"], stdout=subprocess.PIPE)
    frames = []
    while len(raw := pipe.stdout.read(w * h * 3)) == w * h * 3:
        frames.append(copies(np.frombuffer(raw, np.uint8).reshape(h, w, 3), colour))
    if pipe.wait() or not frames:
        raise ValueError(f"Could not read the video: {video}")
    return frames


def main(video, prop):
    colour = colour_of(prop)
    if colour is None:
        print("MANUAL: this prop is too pale to find by colour.")
        return 2
    frames = find(video, colour)
    found = problems(frames)
    for what, where in found.items():
        print(f"{what}: {len(where)} of {len(frames)} frames, first at frame {where[0]}")
    print("FAIL" if found else f"OK: one copy, one size, no jump, in all {len(frames)} frames")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main(*sys.argv[1:3]))
