"""A thumbnail built from a rendered episode's own art: the main character and the story object, both
large, and at most 3 big words. Composed from the full-size pictures, so nothing is blown up from the video."""
import io
import json
from pathlib import Path

import story

ROOT = Path(__file__).resolve().parent.parent
# Output pixels. safe = the text area. hero = (centre x, feet y, tallest, widest); thing = (centre x, bottom,
# widest, tallest). zoom = how far into the painting each option goes; sizes = smallest and largest font.
FORMATS = {
    # the bottom right is left to YouTube's duration badge, so no text goes there
    "16x9": {"out": (1280, 720), "safe": (48, 24, 1232, 620), "sizes": (104, 170),
             "hero": (330, 712, 500, 500), "thing": (890, 718, 730, 430), "mirror": True},
    # the Shorts UI covers the right side and the bottom (src/components/SafeZone.tsx)
    "9x16": {"out": (1080, 1920), "safe": (60, 200, 918, 1440), "sizes": (64, 220),
             "hero": (489, 1120, 680, 820), "thing": (489, 1440, 840, 500), "mirror": False},
}
# happiest and most energetic first (the first is the default); sad or sleepy only when there is nothing else
EMOTIONS = ("jumping", "cheering", "waving", "surprised", "pointing", "standing")
FONTS = ("ariblk.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf")
WHITE, OUTLINE = "#FFFFFF", "#4A2314"


def words_for(meta, words=None):
    """--words, else the planned thumbnail text, else the first three words of the title."""
    text = words or (meta.get("thumbnail") or {}).get("text")
    out = text.split() if text else meta.get("title", "").split("|")[0].split()[:3]
    if not 1 <= len(out) <= 3:
        raise ValueError("The thumbnail needs 1 to 3 words.")
    return [w.upper() for w in out]


def plan(props, meta, words, count):
    """Who, what and where for each option: the character with the most lines, the prop the words (else the
    title) name, shown as late in the story as possible, and a different pose each time, happiest first."""
    lines, cast = props["timeline"]["lines"], props["cast"]
    speakers = [line["speaker"] for line in lines if "poses" in cast[line["speaker"]]["rig"]]
    if not speakers:
        raise ValueError("A thumbnail needs a character with a pose rig.")
    hero = max(dict.fromkeys(speakers), key=speakers.count)
    shown = [(line, prop["src"]) for line in lines for prop in line.get("props") or []]
    named = lambda text: [s for s in shown
                          if set(story.tokens(text)) & set(story.tokens(Path(s[1]).stem.replace("-", " ")))]
    matches = named(" ".join(words)) or named(meta.get("title", "").split("|")[0])
    thing = matches[-1][1] if matches else None
    with_thing = [line for line, src in shown if src == thing] or lines
    day = [line for line in with_thing if line.get("time", "day") == "day" and line.get("weather", "clear") == "clear"]
    scenes = day or with_thing
    poses = cast[hero]["rig"]["poses"]
    rank = lambda p: (EMOTIONS.index(p) if p in EMOTIONS else len(EMOTIONS))
    order = sorted((p for p in poses if rank(p) < len(EMOTIONS)), key=rank)
    order = order or list(poses)
    # a pose that already holds the story object shows it in the paws: use that, and draw no second one
    if thing:
        named_thing = set(story.tokens(Path(thing).stem.replace("-", " ")))
        held = [p for p in poses if not p.startswith("sad") and story.tokens(poses[p].get("holds", ""))
                and set(story.tokens(poses[p]["holds"])) <= named_thing]
        if held:
            order, thing = held, None
    bg = scenes[-1].get("bg") or props["background"]
    return [{"hero": hero, "pose": order[n % len(order)], "thing": thing, "bg": bg} for n in range(count)]


def font(size):
    from PIL import ImageFont
    for name in FONTS:
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            pass
    return ImageFont.load_default(size)


def stroke(size):
    return max(5, size // 9)


def layout(words, faces, fmt_name):
    """(font size, [(row text, box)]): one line, else two balanced lines, inside the safe area and off faces."""
    fmt = FORMATS[fmt_name]
    left, top, right, bottom = fmt["safe"]
    low, high = fmt["sizes"]
    splits = [[" ".join(words)]]
    if len(words) > 1:
        halves = [[" ".join(words[:n]), " ".join(words[n:])] for n in range(1, len(words))]
        splits.append(min(halves, key=lambda rows: max(font(high).getlength(r) for r in rows)))
    for rows in splits:
        for size in range(high, low - 1, -2):
            boxes = [font(size).getbbox(r, stroke_width=stroke(size)) for r in rows]
            widths, tall = [b[2] - b[0] for b in boxes], int(size * 1.05) + 2 * stroke(size)
            if max(widths) > right - left:
                continue
            for y in range(top, bottom - tall * len(rows) + 1, 12):
                placed = [(r, (int((left + right - w) / 2), y + n * tall, int((left + right + w) / 2),
                               y + (n + 1) * tall)) for n, (r, w) in enumerate(zip(rows, widths))]
                if not any(b[0] < q[2] and q[0] < b[2] and b[1] < q[3] and q[1] < b[3]
                           for _, b in placed for q in faces):
                    return size, placed
    return None


def art(public):
    from PIL import Image
    path = ROOT / "public" / public
    if not path.is_file():
        raise ValueError(f"public/{public} is missing; render the episode again.")
    with Image.open(path) as img:
        return img.convert("RGBA")


def background(public, size, option):
    """A window into the painting, further left or right for each option, high enough to leave only a strip
    of ground in front."""
    from PIL import Image
    img = art(public)
    scale = max(size[0] / img.width, size[1] / img.height)  # fill the frame
    scale = max(scale, min(1.0, scale * 1.5))  # then go closer, but never past the painting's own pixels
    w, h = size[0] / scale, size[1] / scale
    # shortcut: fixed windows; 0.8 leaves out the garden's watering can. Store "avoid" boxes per painting
    # in the library if another painting gets something cut off at an edge.
    x, y = (img.width - w) * (0.8, 0.15, 0.85)[option % 3], (img.height - h) * 0.3
    return img.resize(size, Image.LANCZOS, box=(x, y, x + w, y + h))


def place(canvas, sprite, cx, bottom, k):
    """Draw a sprite scaled by k with a soft shadow under it; returns its top left corner."""
    from PIL import Image, ImageDraw, ImageFilter
    w, h = round(sprite.width * k), round(sprite.height * k)
    x, y = round(cx - w / 2), round(bottom - h)
    shade = Image.new("RGBA", canvas.size)
    ImageDraw.Draw(shade).ellipse((cx - w * 0.38, bottom - w * 0.05, cx + w * 0.38, bottom + w * 0.05),
                                  fill=(70, 40, 20, 90))
    canvas.alpha_composite(shade.filter(ImageFilter.GaussianBlur(10)))
    layer = Image.new("RGBA", canvas.size)
    layer.paste(sprite.resize((w, h), Image.LANCZOS), (x, y))
    canvas.alpha_composite(layer)
    return x, y


def compose(props, shot, words, option=0):
    """One option as an image. Every second option of a wide picture puts the character on the right."""
    from PIL import ImageDraw
    fmt = FORMATS[props["format"]]
    width = fmt["out"][0]
    canvas = background(shot["bg"], fmt["out"], option)
    flip = fmt["mirror"] and option % 2 == 1
    side = lambda x: width - x if flip else x
    if shot["thing"]:
        thing = art(shot["thing"])
        thing = thing.crop(thing.getbbox())
        cx, bottom, widest, tallest = fmt["thing"]
        place(canvas, thing, side(cx), bottom, min(widest / thing.width, tallest / thing.height))
    rig = props["cast"][shot["hero"]]["rig"]
    pose = rig["poses"][shot["pose"]]
    sprite = art(pose["file"])
    box = sprite.getbbox()
    sprite = sprite.crop(box)
    cx, feet, tallest, widest = fmt["hero"]
    if not shot["thing"]:
        cx, tallest, widest = width / 2, tallest * 1.1, width * 0.9
    k = min(tallest / sprite.height, widest / sprite.width)
    s = pose["face"][2]
    for _ in range(6):  # long words need two lines: shrink the character a little until its head is clear
        x, y = round(side(cx) - round(sprite.width * k) / 2), round(feet - round(sprite.height * k))
        # the head's box, placed as PosePuppet places the face (src/lib/poseRig.ts)
        fx = x + (pose["face"][0] - rig["ref"][0] * s - box[0]) * k
        fy = y + (pose["face"][1] - rig["ref"][1] * s - box[1]) * k
        head = (fx, fy, fx + rig["head"]["w"] * s * k, fy + rig["head"]["h"] * s * k)
        found = layout(words, [head], props["format"])
        if found:
            break
        k *= 0.92
    else:
        raise ValueError("No room for the words off the face; use fewer or shorter --words.")
    place(canvas, sprite, side(cx), feet, k)
    size, rows = found
    d, f, edge = ImageDraw.Draw(canvas), font(size), stroke(size)
    for text, b in rows:
        d.text(((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), text, font=f, anchor="mm", fill=WHITE,
               stroke_width=edge, stroke_fill=OUTLINE)
    return canvas.convert("RGB")


def jpeg(img):
    for quality in (94, 88, 80, 70, 55):
        data = io.BytesIO()
        img.save(data, "JPEG", quality=quality, subsampling=0)
        if data.tell() < 2_000_000:
            return data.getvalue()
    raise ValueError("Could not make the thumbnail smaller than 2 MB.")


def make(folder, out_dir, name, words=None, options=1):
    """Write out_dir/studio-<name>-thumbnail.jpg, or several options and <name>-thumbnail-options.jpg with
    them side by side. Never writes over an existing file. Returns the paths."""
    from PIL import Image
    if not 1 <= options <= 3:
        raise ValueError("--options must be 1 to 3.")
    if not (folder / "props.json").is_file():
        raise ValueError("Render the episode first: props.json is needed.")
    if options == 1:
        outs = [out_dir / f"studio-{name}-thumbnail.jpg"]
    else:
        outs = [out_dir / f"studio-{name}-thumbnail-option-{n}.jpg" for n in range(1, options + 1)]
    sheet = [out_dir / f"{name}-thumbnail-options.jpg"] if options > 1 else []
    taken = [str(p) for p in outs + sheet if p.exists()]
    if taken:
        raise ValueError("Already exists; move it first: " + ", ".join(taken))
    read = lambda file: json.loads((folder / file).read_text(encoding="utf-8-sig"))
    props, meta = read("props.json"), read("metadata.json")
    text = words_for(meta, words)
    images = [compose(props, shot, text, n) for n, shot in enumerate(plan(props, meta, text, options))]
    out_dir.mkdir(parents=True, exist_ok=True)
    for path, img in zip(outs, images):
        path.write_bytes(jpeg(img))
    if sheet:
        w, h = images[0].size
        row = Image.new("RGB", (w * options + 24 * (options - 1), h), "#222222")
        for n, img in enumerate(images):
            row.paste(img, (n * (w + 24), 0))
        row.save(sheet[0], "JPEG", quality=90)  # a preview, not for upload: no size limit
    return outs + sheet
