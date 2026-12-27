"""A thumbnail from a rendered episode: a quiet frame, at most 3 big words, no text on a face."""
import io
import json
from pathlib import Path
import subprocess

# safe = (left, top, right, bottom) in output pixels; sizes = smallest and largest font
FORMATS = {
    # the Shorts UI covers the right side and the bottom (src/components/SafeZone.tsx)
    "9x16": {"frame": (1080, 1920), "out": (1080, 1920), "safe": (60, 200, 918, 1440), "sizes": (96, 220),
             "pivot_x": (500, 700), "pivot_y": 1440},
    # the bottom is left free for YouTube's duration badge
    "16x9": {"frame": (1920, 1080), "out": (1280, 720), "safe": (64, 36, 1216, 620), "sizes": (80, 160),
             "pivot_x": (800, 1120), "pivot_y": 900},
}
ZOOMS = (1.0, 1.05, 1.025)  # lineCamera in src/lib/layout.ts
FONTS = ("ariblk.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf")
WHITE, RED, OUTLINE = "#FFFFFF", "#E8262B", "#4A2314"


def words_for(meta, words=None):
    """--words, else the planned thumbnail text, else the first three words of the title."""
    text = words or (meta.get("thumbnail") or {}).get("text")
    out = text.split() if text else meta.get("title", "").split("|")[0].split()[:3]
    if not 1 <= len(out) <= 3:
        raise ValueError("The thumbnail needs 1 to 3 words.")
    return [w.upper() for w in out]


def candidates(props):
    """One moment per line, in the pause after it (no caption, mouths closed), with every face's box on screen."""
    import studio  # for _box, the same placement the renderer uses
    fmt = FORMATS[props["format"]]
    width, height = fmt["frame"]
    timeline, cast = props["timeline"], props["cast"]
    lines, fps = timeline["lines"], timeline.get("fps", 30)
    held, out = {}, []
    for i, line in enumerate(lines):
        who = line["speaker"]
        held[who] = line.get("pose") or cast[who]["rig"].get("default_pose")
        end = lines[i + 1]["from"] if i + 1 < len(lines) else timeline["durationInFrames"]
        if end - line["to"] < 16:
            continue
        # the camera holds this line's framing until the next line (lineCamera and cameraAt in src/lib)
        base = cast[who]["rig"]["poses"][cast[who]["rig"]["default_pose"]]
        face_x = cast[who]["cx"] + (base["face"][0] - base["w"] / 2) * cast[who]["width"] / base["w"]
        zoom = ZOOMS[i % len(ZOOMS)]
        px = min(fmt["pivot_x"][1], max(fmt["pivot_x"][0], face_x))
        fx = min(width - width / 2 / zoom, max(width / 2 / zoom, px + (width / 2 - px) / zoom))
        fy = min(height - height / 2 / zoom, max(height / 2 / zoom, fmt["pivot_y"] + (height / 2 - fmt["pivot_y"]) / zoom))
        scale = fmt["out"][0] / width
        faces, expressive = [], 0
        on = line.get("on") or list(cast)
        for name in on:
            c = cast[name]
            rig = c["rig"]
            pose = rig["default_pose"] if c.get("idle_default") else held.get(name, rig["default_pose"])
            p = rig["poses"].get(pose) or rig["poses"][rig["default_pose"]]
            expressive += pose != rig["default_pose"]
            left, top, right, _ = studio._box(rig, pose, c)
            k = (right - left) / p["w"]
            s = p["face"][2]
            x = left + (p["face"][0] - rig["ref"][0] * s) * k
            y = top + (p["face"][1] - rig["ref"][1] * s) * k
            box = (x, y, x + rig["head"]["w"] * s * k, y + rig["head"]["h"] * s * k)
            faces.append(tuple(((v - (fx, fy)[n % 2]) * zoom + (width, height)[n % 2] / 2) * scale
                               for n, v in enumerate(box)))
        out.append({"frame": line["to"] + 12, "seconds": (line["to"] + 12) / fps, "faces": faces,
                    "score": (len(on), len(line.get("props") or []), expressive)})
    return out


def font(size):
    from PIL import ImageFont
    for name in FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def stroke(size):
    return max(4, size // 10)


def layout(words, faces, fmt_name):
    """(font size, [(row text, box)]) at the largest size that stays in the safe area and off every face."""
    fmt = FORMATS[fmt_name]
    left, top, right, bottom = fmt["safe"]
    low, high = fmt["sizes"]
    pad = 8
    splits = [[words]] + [[words[:n], words[n:]] for n in range(1, len(words))]
    if len(words) == 3:
        splits.append([[w] for w in words])
    for size in range(high, low - 1, -4):
        f = font(size)
        for split in splits:
            rows = [" ".join(r) for r in split]
            boxes = [f.getbbox(r, stroke_width=stroke(size)) for r in rows]
            widths, tall = [b[2] - b[0] for b in boxes], int(size * 1.15) + 2 * stroke(size)
            if max(widths) > right - left or tall * len(rows) > bottom - top:
                continue
            for y in range(top, int(bottom - tall * len(rows)) + 1, 12):
                for align in (0.5, 0, 1):  # centred first, then to a side
                    x = left + (right - left - max(widths)) * align
                    placed = [(r, (int(x + (max(widths) - w) / 2), y + n * tall,
                                   int(x + (max(widths) - w) / 2 + w), y + (n + 1) * tall))
                              for n, (r, w) in enumerate(zip(rows, widths))]
                    if not any(b[0] < q[2] + pad and q[0] - pad < b[2] and b[1] < q[3] + pad and q[1] - pad < b[3]
                               for _, b in placed for q in faces):
                        return size, placed
    return None


def grab(video, seconds):
    """One frame of the video as an image."""
    from PIL import Image
    png = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{seconds:.3f}", "-i", str(video), "-frames:v", "1",
                          "-f", "image2pipe", "-c:v", "png", "-"], capture_output=True, check=True).stdout
    return Image.open(io.BytesIO(png)).convert("RGB")


def draw(img, size, rows, last_word):
    from PIL import ImageDraw
    d, f, edge = ImageDraw.Draw(img), font(size), stroke(size)
    for text, box in rows:
        ink = f.getbbox(text, stroke_width=edge)
        x, y = box[0] - ink[0], box[1] + (box[3] - box[1] - (ink[3] - ink[1])) / 2 - ink[1]
        d.text((x, y), text, font=f, fill=WHITE, stroke_width=edge, stroke_fill=OUTLINE)
        if text.endswith(last_word):  # the last word in red
            head = text[: -len(last_word)]
            d.text((x + f.getlength(head), y), last_word, font=f, fill=RED, stroke_width=edge, stroke_fill=OUTLINE)


def make(folder, video, out, words=None):
    """Write the thumbnail of the episode in `folder` to `out` (never over an existing file)."""
    from PIL import Image
    if out.exists():
        raise ValueError(f"{out} exists; move it first.")
    if not video.is_file() or not (folder / "props.json").is_file():
        raise ValueError(f"Render the episode first: {video.name} and props.json are needed.")
    read = lambda name: json.loads((folder / name).read_text(encoding="utf-8-sig"))
    props = read("props.json")
    text = words_for(read("metadata.json"), words)
    best = None
    for c in candidates(props):
        found = layout(text, c["faces"], props["format"])
        if found and (best is None or (c["score"], found[0]) > best[0]):
            best = ((c["score"], found[0]), c, found)
    if not best:
        raise ValueError("No frame has room for the words off every face; try fewer or shorter --words.")
    _, chosen, (size, rows) = best
    img = grab(video, chosen["seconds"]).resize(FORMATS[props["format"]]["out"], Image.LANCZOS)
    draw(img, size, rows, text[-1])
    for quality in (92, 85, 75, 60, 45):
        data = io.BytesIO()
        img.save(data, "JPEG", quality=quality)
        if data.tell() < 2_000_000:
            break
    else:
        raise ValueError("Could not make the thumbnail smaller than 2 MB.")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(data.getvalue())
    return out
