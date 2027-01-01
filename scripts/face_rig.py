"""Pose-swap face rig: mouth and blink patches, per-pose face anchors, a calibration sheet.

Starts from a folder of cut PNGs (see scripts/sheet_cut.py):
  <pose>.png             one full-body PNG per pose (standing.png, waving.png, ...)
  head-rest.png          the resting head from the face sheet (the reference head)
  head-ah.png ... head-m.png   the same head with each mouth shape
  head-blink.png         the head with both eyes closed (cut with --match-height head-rest.png)

  python scripts/face_rig.py build CUT_DIR --poses standing,waving,sad [--default standing]
      writes mouth-<shape>.png, eyes-closed.png, rig.json and calibration.png
  python scripts/face_rig.py preview CUT_DIR
      redraws calibration.png from rig.json after you edit an anchor by hand

rig.json, per pose: "face": [x, y, scale] is where the reference head's face centre sits in
that pose's PNG, and how big that head is there compared with head-rest.png. "rot" tilts the
patches (degrees), "mouth_offset" / "eyes_offset" nudge one patch in pose pixels, and
"manual": true keeps build from overwriting that pose's numbers. "faces": "left" or "right" says which
way the painted pose looks (leave it out for front). "lift" raises the pose off
the ground (fraction of its height), for a jump. "shake": true shakes the camera on that pose.
"body": [top, bottom] is where the body starts and ends in the PNG (top of head to soles). It sets the
pose's size, so the character is equally tall in every pose. build fills it from the painted outline;
correct it by hand where something else sticks out (raised wings, a bird's dangling legs), then run
build again so the face and the flap frames are searched at that size.
"flap": ["flap-up", "flap-down"] makes a pose loop through other poses' PNGs (wing frames) for as
long as the character holds it, "flap_fps" frames a second (default 6, three wing beats). build
pins the head: every frame gets its face anchor (place, size and tilt) by matching the flapping
pose's own head, and the renderer lines each frame up on it, so the head stays put. Frames loop only
while the character is not speaking; on its own lines it shows the still pose and talks.

Patch placement (the renderer uses the same formula):
  centre = face_xy + R(rot) * (patch_centre - ref) * scale + offset;  size = patch_size * scale

Image work needs numpy, Pillow and scipy. The validation and lip-sync helpers need neither.
"""
import argparse
import json
import math
from pathlib import Path
import re
import sys

SHAPES = ("rest", "ah", "ee", "oh", "oo", "m")
NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}\Z")
FILE = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\.png\Z")


# ---------------------------------------------------------------- validation (no image libraries)

def prop_objects():
    lib = json.loads((Path(__file__).resolve().parent.parent / "assets/library.json").read_text(encoding="utf-8"))
    return [o for p in lib.get("props", []) for o in p.get("objects", [])]


def png_size(path):
    """(width, height) from a PNG's header, so rig checks need no image library; None if it is not a PNG."""
    try:
        head = Path(path).read_bytes()[:24]
    except OSError:
        return None
    if head[:8] != b"\x89PNG\r\n\x1a\n" or len(head) < 24:
        return None
    return int.from_bytes(head[16:20], "big"), int.from_bytes(head[20:24], "big")


def rig_errors(rig, base=None):
    """Every problem in a rig.json, worded for a person. Empty list means valid."""
    if not isinstance(rig, dict):
        return ["rig.json must be a JSON object."]
    errors = []

    def num(v):
        return type(v) in (int, float) and math.isfinite(v)

    def box(b, key):
        if not isinstance(b, dict) or not all(num(b.get(k)) for k in ("cx", "cy", "w", "h")):
            errors.append(f"{key} needs numbers cx, cy, w, h.")
            return None
        if b["w"] <= 0 or b["h"] <= 0:
            errors.append(f"{key}.w and {key}.h must be above 0.")
        return b

    def file_ok(f, where):
        if not isinstance(f, str) or not FILE.fullmatch(f):
            errors.append(f"{where}: file must be a plain .png file name in the rig folder.")
        elif base is not None and not (Path(base) / f).is_file():
            errors.append(f"{where}: {f} is missing from {base}.")

    ref = rig.get("ref")
    if not (isinstance(ref, list) and len(ref) == 2 and all(num(v) for v in ref)):
        errors.append("ref must be [x, y].")
    def mouth_set(b, where):
        files = b.get("files")
        if not isinstance(files, dict) or set(files) != set(SHAPES):
            errors.append(f"{where}.files must name one PNG for each of: " + ", ".join(SHAPES) + ".")
        else:
            for k, f in files.items():
                file_ok(f, f"{where}.files.{k}")

    mouth = box(rig.get("mouth"), "mouth")
    if mouth is not None:
        mouth_set(mouth, "mouth")
    moods = rig.get("mouths", {})
    if not isinstance(moods, dict):
        errors.append("mouths must be an object of mood name to mouth set.")
        moods = {}
    for mood, b in moods.items():
        if box(b, f"mouths.{mood}") is not None:
            mouth_set(b, f"mouths.{mood}")
    if "perch" in rig and box(rig["perch"], "perch") is not None:
        file_ok(rig["perch"].get("file"), "perch.file")
    eyes = box(rig.get("eyes"), "eyes")
    if eyes is not None:
        file_ok(eyes.get("file"), "eyes.file")
    poses = rig.get("poses")
    if not isinstance(poses, dict) or not 1 <= len(poses) <= 24:
        return errors + ["poses must be an object with 1 to 24 poses."]
    for name, p in poses.items():
        where = f"pose {name}"
        if not NAME.fullmatch(name):
            errors.append(f"{where}: name must be lowercase letters, digits, - or _.")
        if not isinstance(p, dict):
            errors.append(f"{where} must be an object.")
            continue
        file_ok(p.get("file"), where)
        if "mouth" in p and p["mouth"] not in (rig.get("mouths") or {}):
            errors.append(f"{where}: mouth set {p['mouth']} is not in mouths.")
        if not (num(p.get("w")) and num(p.get("h")) and p["w"] > 0 and p["h"] > 0):
            errors.append(f"{where}: w and h must be the PNG's size in pixels.")
        face = p.get("face")
        if not (isinstance(face, list) and len(face) == 3 and all(num(v) for v in face) and face[2] > 0):
            errors.append(f"{where}: face must be [x, y, scale] with scale above 0.")
        for key in ("mouth_offset", "eyes_offset"):
            v = p.get(key, [0, 0])
            if not (isinstance(v, list) and len(v) == 2 and all(num(x) for x in v)):
                errors.append(f"{where}: {key} must be [dx, dy].")
        if not num(p.get("rot", 0)) or abs(p.get("rot", 0)) > 45:
            errors.append(f"{where}: rot must be a number of degrees from -45 to 45.")
        if not num(p.get("lift", 0)) or not 0 <= p.get("lift", 0) <= 1:
            errors.append(f"{where}: lift must be 0 to 1.")
        if "body" in p:
            b = p["body"]
            if not (isinstance(b, list) and len(b) == 2 and all(num(v) for v in b) and 0 <= b[0] < b[1]
                    and (not num(p.get("h")) or b[1] <= p["h"])):
                errors.append(f"{where}: body must be [top, bottom] inside the PNG.")
        for key in ("manual", "shake", "blink"):
            if key in p and not isinstance(p[key], bool):
                errors.append(f"{where}: {key} must be true or false.")
        if "holds" in p and p["holds"] not in prop_objects():
            errors.append(f"{where}: holds must be an object name of a prop in assets/library.json.")
        parts = p.get("parts", [])
        if not isinstance(parts, list) or len(parts) > 4 or not all(isinstance(x, dict) for x in parts):
            errors.append(f"{where}: parts must be a list of up to 4 objects.")
            parts = []
        for part in parts:
            file_ok(part.get("file"), f"{where} part")
            for key in ("at", "pivot", "swing"):
                v = part.get(key)
                if not (isinstance(v, list) and len(v) == 2 and all(num(x) for x in v)):
                    errors.append(f"{where}: part {key} must be two numbers.")
            pivot, swing = part.get("pivot"), part.get("swing")
            if base is not None and isinstance(part.get("file"), str) and FILE.fullmatch(part["file"]) \
                    and (Path(base) / part["file"]).is_file():
                size = png_size(Path(base) / part["file"])
                if not size:
                    errors.append(f"{where}: part {part['file']} is not a PNG.")
                elif isinstance(pivot, list) and len(pivot) == 2 and all(num(x) for x in pivot) \
                        and not (0 <= pivot[0] <= size[0] and 0 <= pivot[1] <= size[1]):
                    errors.append(f"{where}: part pivot must lie inside the part.")
            if isinstance(swing, list) and len(swing) == 2 and all(num(x) for x in swing) \
                    and not -45 <= swing[0] <= swing[1] <= 45:
                errors.append(f"{where}: part swing must be [smallest, largest] from -45 to 45 degrees.")
            if part.get("when") != "speaking":
                errors.append(f"{where}: part when must be speaking.")
        if "faces" in p and p["faces"] not in ("left", "right"):
            errors.append(f"{where}: faces must be left or right (leave it out for front).")
        if "flap" in p:
            fl = p["flap"]
            if not (isinstance(fl, list) and 2 <= len(fl) <= 8 and all(isinstance(x, str) for x in fl)):
                errors.append(f"{where}: flap must be a list of 2 to 8 pose names.")
            else:
                for x in fl:
                    if x not in poses:
                        errors.append(f"{where}: flap frame {x} is not one of the poses.")
                    elif isinstance(poses[x], dict) and "flap" in poses[x]:
                        errors.append(f"{where}: flap frame {x} must not flap itself.")
        if not num(p.get("flap_fps", 10)) or not 1 <= p.get("flap_fps", 10) <= 30:
            errors.append(f"{where}: flap_fps must be 1 to 30.")
    if rig.get("default_pose") not in poses:
        errors.append("default_pose must be one of the poses: " + ", ".join(poses) + ".")
    return errors


def load_rig(path):
    path = Path(path)
    rig = json.loads(path.read_text(encoding="utf-8-sig"))
    errors = rig_errors(rig, path.parent)
    if errors:
        raise ValueError(f"{path}: " + " ".join(errors))
    for pose in rig["poses"].values():
        add_feet(pose, path.parent / pose["file"])
        add_parts(pose, path.parent)
    return rig


def add_parts(pose, folder):
    """Give each cutout part its size, and widen the pose's painted "span" to the parts at rest,
    so a flipped pose mirrors about the same line as it would with the part painted on."""
    for part in pose.get("parts", []):
        part["w"], part["h"] = png_size(folder / part["file"])
        if "span" in pose:
            x0, x1 = pose["span"]
            pose["span"] = [min(x0, part["at"][0]), max(x1, part["at"][0] + part["w"])]


def add_feet(pose, png):
    """Note where a pose stands: "feet" = the row just under the soles, "foot" = the columns its feet span, "span" = the columns the painted body spans.
    PNGs keep empty rows under the soles, so the image edge is not where the character touches the ground."""
    try:
        from PIL import Image
        with Image.open(png) as im:
            solid = im.convert("RGBA").getchannel("A").point(lambda a: 255 if a >= 128 else 0)
    except (ImportError, OSError):  # planning needs no image libraries; stage_rig warns when rendering
        return
    box = solid.getbbox()
    if not box:
        return
    feet = box[3]
    band = solid.crop((0, feet - max(1, round((feet - box[1]) * 0.08)), solid.width, feet)).getbbox()
    pose["feet"], pose["foot"], pose["span"] = feet, [band[0], band[2]], [box[0], box[2]]


def patch_place(pose, patch, ref, kind):
    """Centre (x, y), size (w, h) and rotation of a patch on a pose PNG, in pose pixels."""
    fx, fy, s = pose["face"]
    rot = math.radians(pose.get("rot", 0))
    dx, dy = (patch["cx"] - ref[0]) * s, (patch["cy"] - ref[1]) * s
    ox, oy = pose.get(f"{kind}_offset", [0, 0])
    x = fx + dx * math.cos(rot) - dy * math.sin(rot) + ox
    y = fy + dx * math.sin(rot) + dy * math.cos(rot) + oy
    return x, y, patch["w"] * s, patch["h"] * s, pose.get("rot", 0)


# ---------------------------------------------------------------- lip sync (no image libraries)

def _letter_shape(ch):
    if ch in "mbp":
        return "m"
    if ch == "a":
        return "ah"
    if ch in "eiy":
        return "ee"
    if ch == "o":
        return "oh"
    if ch in "uwq":
        return "oo"
    return None


def visemes(text, env, quiet=0.1, hold=2):
    """One mouth shape per frame of a voiced line: rest, ah, ee, oh, oo or m.

    Loudness (env, 0..1 per frame) decides open or closed; the letters of the text, spread
    evenly over the loud frames, decide which open shape. Shapes are held for `hold` frames
    so the mouth does not flicker.
    """
    letters = [c for c in text.lower() if c.isalpha()]
    loud = [i for i, v in enumerate(env) if v >= quiet]
    out = ["rest"] * len(env)
    for k, i in enumerate(loud):
        if not letters:
            out[i] = "ah" if env[i] > 0.5 else "ee"
            continue
        j = min(len(letters) - 1, int(k * len(letters) / len(loud)))
        shape = None
        for d in (0, 1, -1, 2, -2):  # nearest letter that has a shape of its own
            if 0 <= j + d < len(letters):
                shape = _letter_shape(letters[j + d])
                if shape:
                    break
        if shape is None or (shape == "m" and env[i] > 0.6):
            shape = "ah" if env[i] > 0.6 else "ee"
        if letters[j] == "o" and j + 1 < len(letters) and letters[j + 1] == "o":
            shape = "oo"
        out[i] = shape
    i = 0
    while i < len(out):  # hold each open shape at least `hold` frames so the mouth does not flicker
        j = i
        while j < len(out) and out[j] == out[i]:
            j += 1
        if out[i] != "rest" and j - i < hold:
            for k in range(j, min(i + hold, len(out))):
                out[k] = out[i]
            j = min(i + hold, len(out))
        i = j
    return out


# Kokoro's phonemes (misaki's American set) to our six mouths. Capital letters are misaki's diphthongs:
# A = ay as in "day", I = eye, W = ow as in "cow", Y = oy, O = oh. Consonants other than m, b, p
# take the nearest vowel of their word, so the mouth does not snap shut inside a word.
PHONE_SHAPES = {
    **dict.fromkeys("mbp", "m"),
    **dict.fromkeys("aɑæʌɐIWə", "ah"),
    **dict.fromkeys("iɪeɛAyᵻ", "ee"),
    **dict.fromkeys("oɔɒOYɜɚ", "oh"),
    **dict.fromkeys("uʊwQ", "oo"),
}


def _word_shapes(phonemes):
    """The mouth for each sound of one word, in order; consonants borrow the nearest vowel."""
    marks = [PHONE_SHAPES.get(c) for c in phonemes if c not in "ˈˌːˑ"]
    if not marks:
        return []
    vowels = [i for i, m in enumerate(marks) if m and m != "m"]
    out = []
    for i, m in enumerate(marks):
        if m:
            out.append(m)
        elif vowels:
            out.append(marks[min(vowels, key=lambda v: abs(v - i))])
        else:
            out.append("ee")
    return out


def visemes_from_phones(phones, env, fps=30, quiet=0.1, hold=2):
    """One mouth per frame from Kokoro's word timing (plan item 3.1): each word's sounds are spread over
    its own time, so an m closes the mouth when the m is heard. Frames between words, or quieter than
    `quiet`, rest. Falls back to visemes() when there is no timing."""
    out = ["rest"] * len(env)
    for start, end, phonemes in phones:
        shapes = _word_shapes(phonemes)
        a, b = int(start * fps), min(len(env), max(int(start * fps) + 1, int(round(end * fps))))
        for f in range(max(0, a), b):
            k = min(len(shapes) - 1, int((f - a) * len(shapes) / max(1, b - a))) if shapes else -1
            if k >= 0 and env[f] >= quiet:
                out[f] = shapes[k]
    i = 0
    while i < len(out):  # hold each open shape at least `hold` frames so the mouth does not flicker
        j = i
        while j < len(out) and out[j] == out[i]:
            j += 1
        if out[i] != "rest" and j - i < hold:
            for k in range(j, min(i + hold, len(out))):
                out[k] = out[i]
            j = min(i + hold, len(out))
        i = j
    return out


# ---------------------------------------------------------------- image work

def _libs():
    global np, Image, ndimage, fftconvolve
    import numpy as np  # noqa: F811
    from PIL import Image  # noqa: F811
    from scipy import ndimage  # noqa: F811
    from scipy.signal import fftconvolve  # noqa: F811


BG = (250, 244, 231)
CLEARLY = 0.1  # how much better a match of an unexpected size must score


def _gray(img, bg=BG):
    """Luminance of an RGBA image laid on a plain background, as float32."""
    flat = Image.new("RGBA", img.size, bg + (255,))
    flat.alpha_composite(img)
    return np.asarray(flat.convert("L"), dtype=np.float32)


def ncc(image, tpl):
    """Normalised cross-correlation of tpl at every position inside image (valid positions)."""
    t = tpl - tpl.mean()
    tn = np.sqrt((t ** 2).sum()) + 1e-6
    num = fftconvolve(image, t[::-1, ::-1], mode="valid")
    k = np.ones(tpl.shape, np.float32)
    s1 = fftconvolve(image, k, mode="valid")
    s2 = fftconvolve(image ** 2, k, mode="valid")
    var = s2 - s1 ** 2 / tpl.size
    flat = var < tpl.size * 4.0  # (almost) one flat colour under the template: no match there
    out = num / (np.sqrt(np.maximum(var, 1e-6)) * tn)
    out[flat] = -1
    return out


def _resize(arr, k):
    im = Image.fromarray(arr.astype(np.float32), "F")
    return np.asarray(im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.BILINEAR))


def _rotate(arr, deg, fill):
    im = Image.fromarray(arr.astype(np.float32), "F")
    return np.asarray(im.rotate(deg, resample=Image.BILINEAR, fillcolor=fill))


def match(image, tpl, scales, rots=(0,), fill=None):
    """Best (score, scale, rot, cx, cy) of tpl inside image; cx, cy is the template centre."""
    fill = float(np.median(image)) if fill is None else fill
    best = (-2, 1, 0, 0, 0)
    for s in scales:
        base = _resize(tpl, s)
        if base.shape[0] >= image.shape[0] or base.shape[1] >= image.shape[1] or min(base.shape) < 8:
            continue
        for r in rots:
            t = _rotate(base, r, fill) if r else base
            m = ncc(image, t)
            y, x = np.unravel_index(int(np.argmax(m)), m.shape)
            if m[y, x] > best[0]:
                best = (float(m[y, x]), s, r, x + t.shape[1] / 2, y + t.shape[0] / 2)
    return best


def find_face(pose_gray, face_tpl, rots=(-12, -6, 0, 6, 12), around=None):
    """Where (and how big, how tilted) the reference face sits in a pose. Coarse, then fine.

    around: the head size the pose's body height predicts. A look-alike patch of another size (a
    foot, a shell) must then match clearly better than the best one near that size to win.
    """
    k = min(1.0, 64 / face_tpl.shape[0])
    small_img, small_tpl = _resize(pose_gray, k), _resize(face_tpl, k)
    s0 = match(small_img, small_tpl, np.geomspace(0.45, 2.4, 30))[1]
    fine = match(pose_gray, face_tpl, s0 * np.linspace(0.92, 1.08, 9), rots)
    if around is not None:
        near = match(pose_gray, face_tpl, around * np.linspace(0.92, 1.08, 9), rots)
        if near[0] >= fine[0] - CLEARLY:
            fine = near
    score, s, r, cx, cy = fine
    # PIL rotates counter-clockwise for positive degrees; screen rotation (CSS) is clockwise
    return {"score": float(score), "x": float(cx), "y": float(cy), "scale": float(s), "rot": -float(r)}


def _shift_to(img_rgba, ref_gray, search_scales=(1.0,), use_alpha=False):
    """Scale and shift img so it lines up with the reference head; returns an RGBA array in ref coords."""
    h, w = ref_gray.shape
    if use_alpha:
        target = ref_gray
        source = np.asarray(img_rgba.getchannel("A"), np.float32)
    else:
        target, source = ref_gray, _gray(img_rgba)
    cy0, cx0 = int(h * 0.15), int(w * 0.15)
    tpl = target[cy0:h - cy0, cx0:w - cx0]
    pad = int(max(h, w) * 0.25)
    fill = 0.0 if use_alpha else float(np.median(source))
    best = (-2, 1, 0, 0)
    for s in search_scales:
        src = np.pad(_resize(source, s), pad, constant_values=fill)
        m = ncc(src, tpl)
        y, x = np.unravel_index(int(np.argmax(m)), m.shape)
        if m[y, x] > best[0]:
            best = (float(m[y, x]), s, x - pad - cx0, y - pad - cy0)
    _, s, ox, oy = best
    im = img_rgba.resize((max(1, round(img_rgba.width * s)), max(1, round(img_rgba.height * s))), Image.LANCZOS)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.paste(im, (int(round(-ox)), int(round(-oy))), im)
    return canvas


def _box_from(mask, pad_x, pad_y, w, h):
    ys, xs = np.nonzero(mask)
    if len(ys) == 0:
        return None
    x0, x1, y0, y1 = xs.min(), xs.max() + 1, ys.min(), ys.max() + 1
    bw, bh = (x1 - x0) * (1 + pad_x), (y1 - y0) * (1 + pad_y)
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    return {"cx": round(float(cx), 1), "cy": round(float(cy), 1),
            "w": round(float(min(bw, w)), 1), "h": round(float(min(bh, h)), 1)}


def feather_patch(img, box, inner=0.55):
    """Cut box out of img with an oval alpha that fades from `inner` to the box edge."""
    x0, y0 = box["cx"] - box["w"] / 2, box["cy"] - box["h"] / 2
    crop = img.crop((round(x0), round(y0), round(x0 + box["w"]), round(y0 + box["h"])))
    a = np.asarray(crop, np.float32).copy()
    hh, ww = a.shape[:2]
    yy, xx = np.mgrid[0:hh, 0:ww]
    r = np.sqrt(((xx + 0.5 - ww / 2) / (ww / 2)) ** 2 + ((yy + 0.5 - hh / 2) / (hh / 2)) ** 2)
    fade = np.clip((1 - r) / (1 - inner), 0, 1)
    fade = fade * fade * (3 - 2 * fade)
    a[..., 3] = a[..., 3] * fade
    return Image.fromarray(a.round().astype(np.uint8), "RGBA")


def _keep_off(patch, box, other, other_box):
    """Fade `patch` out wherever `other` paints, so a blink never covers the talking mouth."""
    hole = Image.new("L", patch.size, 0)
    hole.paste(other.getchannel("A"), (round((other_box["cx"] - other_box["w"] / 2) - (box["cx"] - box["w"] / 2)),
                                       round((other_box["cy"] - other_box["h"] / 2) - (box["cy"] - box["h"] / 2))))
    a = np.asarray(patch, np.float32).copy()
    a[..., 3] *= 1 - np.asarray(hole, np.float32) / 255
    return Image.fromarray(a.round().astype(np.uint8), "RGBA")


def face_parts(cut, old=None):
    """Mouth and eye patch boxes and images from the face-sheet heads. Returns (parts, images)."""
    _libs()
    cut = Path(cut)
    rest = Image.open(cut / "head-rest.png").convert("RGBA")
    ref_gray = _gray(rest)
    h, w = ref_gray.shape
    heads = {"rest": rest}
    for s in SHAPES[1:]:
        heads[s] = _shift_to(Image.open(cut / f"head-{s}.png").convert("RGBA"), ref_gray)
    mouth = _by_hand(old) or _mouth_box(heads, w, h, "the mouth heads and head-rest.png")
    # eyes: the two darkest blobs above the mouth
    inside = ndimage.binary_erosion(np.asarray(rest.getchannel("A")) > 128, iterations=max(2, int(w * 0.05)))
    dark = (ref_gray < 95) & inside  # away from the head's own outline
    dark[int(mouth["cy"] - mouth["h"] * 0.3):] = False
    dark[:, :int(w * 0.18)] = False
    dark[:, int(w * 0.82):] = False
    lab, n = ndimage.label(dark)
    if n < 2:
        raise ValueError("Could not find two dark eyes on head-rest.png.")
    areas = ndimage.sum(dark, lab, np.arange(1, n + 1))
    two = np.argsort(areas)[-2:] + 1
    eyes = _box_from(np.isin(lab, two), 0.55, 2.2, w, h)
    blink_src = Image.open(cut / "head-blink.png").convert("RGBA")
    blink = _shift_to(blink_src, np.asarray(rest.getchannel("A"), np.float32),
                      np.linspace(0.9, 1.1, 11), use_alpha=True)
    images = {f"mouth-{s}.png": feather_patch(heads[s], mouth, inner=0.62) for s in SHAPES}
    images["eyes-closed.png"] = _keep_off(feather_patch(blink, eyes, inner=0.6), eyes,
                                          images["mouth-rest.png"], mouth)
    # face centre: between the eyes and the mouth; the template used to find the face in a pose
    top = eyes["cy"] - eyes["h"] * 0.5
    bottom = mouth["cy"] + mouth["h"] * 0.5
    fx0 = eyes["cx"] - eyes["w"] * 0.62
    fx1 = eyes["cx"] + eyes["w"] * 0.62
    ref = [round(float((fx0 + fx1) / 2), 1), round(float((top + bottom) / 2), 1)]
    mouth["files"] = {s: f"mouth-{s}.png" for s in SHAPES}
    eyes["file"] = "eyes-closed.png"
    parts = {"head": {"w": int(w), "h": int(h)}, "ref": ref, "face_box": [round(float(fx0)), round(float(top)),
             round(float(fx1)), round(float(bottom))], "mouth": mouth, "eyes": eyes}
    return parts, images, ref_gray


def _by_hand(box):
    """A mouth box marked "manual" in rig.json is used as it is."""
    return {k: box[k] for k in ("cx", "cy", "w", "h", "manual")} if box and box.get("manual") else None


def mood_mouth(cut, mood, ref_gray, old=None):
    """The mouth set cut from head-<mood>-<shape>.png, in the resting head's coordinates."""
    cut = Path(cut)
    h, w = ref_gray.shape
    heads = {s: _shift_to(Image.open(cut / f"head-{mood}-{s}.png").convert("RGBA"), ref_gray,
                          np.linspace(0.9, 1.1, 11)) for s in SHAPES}
    box = _by_hand(old) or _mouth_box(heads, w, h, f"head-{mood}-*.png")
    images = {f"mouth-{mood}-{s}.png": feather_patch(heads[s], box, inner=0.62) for s in SHAPES}
    box["files"] = {s: f"mouth-{mood}-{s}.png" for s in SHAPES}
    return box, images


def _mouth_box(heads, w, h, what):
    """Where the mouth is: the biggest part of the lower face that differs between the shapes."""
    spread = np.stack([_gray(heads[s]) for s in SHAPES]).std(axis=0)
    window = np.zeros_like(spread, dtype=bool)
    window[int(h * 0.45):int(h * 0.95), int(w * 0.3):int(w * 0.7)] = True
    moving = ndimage.binary_closing((spread > 28) & window, iterations=4)
    lab, n = ndimage.label(moving)
    if n:  # the mouth is the biggest moving part; whiskers and the nose move a little too
        moving = lab == (int(np.argmax(ndimage.sum(moving, lab, np.arange(1, n + 1)))) + 1)
    box = _box_from(moving, 1.0, 0.75, w, h)
    if box is None:
        raise ValueError(f"Could not find the mouth: {what} look identical.")
    return box


def eye_offset(pose_gray, ref_gray, parts, pose):
    """Fine-tune where the eyes sit: match the open eyes of head-rest.png near the expected spot."""
    e = parts["eyes"]
    x0, y0 = int(e["cx"] - e["w"] * 0.4), int(e["cy"] - e["h"] * 0.35)
    tpl = ref_gray[max(0, y0):int(e["cy"] + e["h"] * 0.35), max(0, x0):int(e["cx"] + e["w"] * 0.4)]
    x, y, w, h, rot = patch_place(pose, e, parts["ref"], "eyes")
    s = pose["face"][2]
    t = _resize(tpl, s)
    if rot:
        t = _rotate(t, -rot, float(np.median(t)))
    win = int(max(w, h) * 0.3)
    left, top = int(x - t.shape[1] / 2 - win), int(y - t.shape[0] / 2 - win)
    region = pose_gray[max(0, top):top + t.shape[0] + 2 * win, max(0, left):left + t.shape[1] + 2 * win]
    if region.shape[0] <= t.shape[0] or region.shape[1] <= t.shape[1]:
        return [0, 0]
    m = ncc(region, t)
    yy, xx = np.unravel_index(int(np.argmax(m)), m.shape)
    if m[yy, xx] < 0.3:
        return [0, 0]
    cx = max(0, left) + xx + t.shape[1] / 2
    cy = max(0, top) + yy + t.shape[0] / 2
    return [round(float(cx - x), 1), round(float(cy - y), 1)]


def body_extent(img):
    """[top, bottom] rows of the painted figure in an RGBA image."""
    box = img.getchannel("A").point(lambda v: 255 if v > 128 else 0).getbbox()
    return [box[1], box[3]] if box else [0, img.height]


def _height(pose):
    return pose["body"][1] - pose["body"][0]


def flap_frames(rig):
    """Names of poses used only as flap frames; a script cannot pick them as a pose."""
    return {x for p in rig["poses"].values() for x in p.get("flap", [])}


def match_head(cut, first, q, parts, other=1.0):
    """Find the pose `first`'s own face (eyes to mouth) in the pose `q`: (score, face, rot).

    Matching a pose's painted face is far steadier than matching the face sheet, and the inner face
    leaves out what changes between poses (wings, ears, a shell). The size is searched around what
    the two body heights predict, so art painted at another scale still matches; `other` is a second
    size to try (wings can fool the height) that must score clearly better to win.
    """
    hw, hh = parts["head"]["w"], parts["head"]["h"]
    fx, fy, s = first["face"]
    ref = _gray(Image.open(cut / first["file"]).convert("RGBA"))
    x0, x1 = max(0, round(fx - 0.33 * hw * s)), min(ref.shape[1], round(fx + 0.33 * hw * s))
    y0, y1 = max(0, round(fy - 0.21 * hh * s)), min(ref.shape[0], round(fy + 0.14 * hh * s))
    dx, dy = fx - (x0 + x1) / 2, fy - (y0 + y1) / 2  # face point relative to the template centre
    gray = _gray(Image.open(cut / q["file"]).convert("RGBA"))
    near, same = (match(gray, ref[y0:y1, x0:x1], k0 * np.linspace(0.9, 1.1, 21), range(-24, 25, 3))
                  for k0 in (_height(q) / _height(first), other))
    score, k, r, cx, cy = near if near[0] >= same[0] - CLEARLY else same
    a = math.radians(-r)  # PIL turns counter-clockwise, the screen and CSS clockwise
    face = [round(float(cx + (dx * math.cos(a) - dy * math.sin(a)) * k), 1),
            round(float(cy + (dx * math.sin(a) + dy * math.cos(a)) * k), 1), round(float(s * k), 3)]
    return score, face, round(float(first.get("rot", 0) - r), 1)


def pin_flap_frames(cut, poses, parts, report):
    """Give every flap frame the face of the flapping pose's own head, found by matching that head.

    It keeps the head still when the character switches between flapping (idle) and the still pose
    (speaking). Frames marked "manual" keep their numbers.
    """
    for name, first in poses.items():
        frames = first.get("flap") or []
        if len(frames) < 2:
            continue
        for other in frames:
            q = poses.get(other)
            if q is None or q.get("manual") or other == name:
                continue
            score, q["face"], q["rot"] = match_head(cut, first, q, parts)
            report.append(f"{other}: head pinned to {name}: tilt {q['rot'] - first.get('rot', 0):+.0f} deg, "
                          f"size x{q['face'][2] / first['face'][2]:.2f}, match {score:.2f}"
                          + ("  <- check this one" if score < 0.6 else ""))


def build(cut, pose_names, default=None, lift=None, shake=(), flap=None, moods=None):
    """flap = {"flying": ["flap-up", "flap-down"]}: the frames are found like poses and looped on that pose.
    moods = {"sad": ["sad"]}: those poses talk with the mouths cut from head-sad-<shape>.png.
    """
    cut = Path(cut)
    flap = flap or {}
    pose_names = list(pose_names) + [x for frames in flap.values() for x in frames if x not in pose_names]
    rig_path = cut / "rig.json"
    old = json.loads(rig_path.read_text(encoding="utf-8-sig")) if rig_path.is_file() else {}
    parts, images, ref_gray = face_parts(cut, old.get("mouth"))
    for name, img in images.items():
        img.save(cut / name)
    x0, y0, x1, y1 = parts["face_box"]
    tpl = ref_gray[max(0, y0):y1, max(0, x0):x1]
    poses = {}
    report = []
    default = default or pose_names[0]
    for name in sorted(pose_names, key=lambda n: n != default):  # the default first: it sets the sizes
        if not NAME.fullmatch(name):
            raise ValueError(f"Invalid pose name {name!r}.")
        img = Image.open(cut / f"{name}.png").convert("RGBA")
        prev = old.get("poses", {}).get(name, {})
        body = prev.get("body") or body_extent(img)
        if prev.get("manual"):
            poses[name] = {**prev, "file": f"{name}.png", "w": img.width, "h": img.height, "body": body}
            if name in flap:
                poses[name]["flap"] = list(flap[name])
            report.append(f"{name}: kept your manual anchor")
            continue
        base = poses.get(default)
        around = base["face"][2] * (body[1] - body[0]) / _height(base) if base else None
        f = find_face(_gray(img), tpl, around=around)
        p = {"file": f"{name}.png", "w": img.width, "h": img.height, "body": body,
             "face": [round(f["x"], 1), round(f["y"], 1), round(f["scale"], 3)], "rot": round(f["rot"], 1)}
        if base:  # the default pose's own face is the better guide when it is found clearly
            score, face, rot = match_head(cut, base, p, parts, p["face"][2] / base["face"][2])
            if score >= 0.55:
                p["face"], p["rot"] = face, rot
        p["eyes_offset"] = eye_offset(_gray(img), ref_gray, parts, p)
        for key in ("mouth_offset", "eyes_offset", "lift", "shake", "blink", "flap", "flap_fps", "faces", "holds"):
            if key in prev:
                p[key] = prev[key]
        if lift and name in lift:
            p["lift"] = lift[name]
        if name in shake:
            p["shake"] = True
        if name in flap:
            p["flap"] = list(flap[name])
        poses[name] = p
        report.append(f"{name}: face at ({p['face'][0]:.0f}, {p['face'][1]:.0f}) scale {p['face'][2]:.2f} "
                      f"tilt {p['rot']:.0f} match {f['score']:.2f}" + ("  <- check this one" if f["score"] < 0.3 else ""))
    poses = {n: poses[n] for n in pose_names}
    pin_flap_frames(cut, poses, parts, report)
    for name in {x for p in poses.values() for x in p.get("flap", [])}:
        q = poses[name]
        if not q.get("manual") and "eyes_offset" not in old.get("poses", {}).get(name, {}):
            q["eyes_offset"] = eye_offset(_gray(Image.open(cut / q["file"]).convert("RGBA")), ref_gray, parts, q)
    rig = {"version": 1, "default_pose": default, "head": parts["head"], "ref": parts["ref"],
           "mouth": parts["mouth"], "eyes": parts["eyes"], "poses": poses}
    for mood, names in (moods or {}).items():
        box, mood_images = mood_mouth(cut, mood, ref_gray, old.get("mouths", {}).get(mood))
        for f, img in mood_images.items():
            img.save(cut / f)
        rig.setdefault("mouths", {})[mood] = box
        for n in names:
            poses[n]["mouth"] = mood
    if "perch" in old:  # placed by hand
        rig["perch"] = old["perch"]
    errors = rig_errors(rig, cut)
    if errors:
        raise ValueError(" ".join(errors))
    rig_path.write_text(json.dumps(rig, indent=2) + "\n", encoding="utf-8")
    calibration(cut, rig).save(cut / "calibration.png")
    return report


def _overlay(img, patch, place):
    x, y, w, h, rot = place
    p = patch.resize((max(1, round(w)), max(1, round(h))), Image.LANCZOS)
    if rot:
        p = p.rotate(-rot, resample=Image.BICUBIC, expand=True)
    img.alpha_composite(p, (int(round(x - p.width / 2)), int(round(y - p.height / 2))))


def calibration(cut, rig):
    """Each pose three ways: as drawn, talking ('ah') with eyes closed, and a crosshair on the face."""
    _libs()
    from PIL import ImageDraw
    cut = Path(cut)
    tile_h = 520
    eyes = Image.open(cut / rig["eyes"]["file"]).convert("RGBA")
    rows = []
    for name, p in rig["poses"].items():
        base = Image.open(cut / p["file"]).convert("RGBA")
        talk = base.copy()
        box = rig["mouths"][p["mouth"]] if p.get("mouth") else rig["mouth"]
        _overlay(talk, Image.open(cut / box["files"]["ah"]).convert("RGBA"), patch_place(p, box, rig["ref"], "mouth"))
        _overlay(talk, eyes, patch_place(p, rig["eyes"], rig["ref"], "eyes"))
        cross = talk.copy()
        d = ImageDraw.Draw(cross)
        fx, fy, s = p["face"]
        for kind in ("mouth", "eyes"):
            x, y, w, h, _ = patch_place(p, rig[kind], rig["ref"], kind)
            d.rectangle((x - w / 2, y - h / 2, x + w / 2, y + h / 2), outline=(220, 40, 40, 255), width=2)
        d.line((fx - 30, fy, fx + 30, fy), fill=(0, 120, 255, 255), width=2)
        d.line((fx, fy - 30, fx, fy + 30), fill=(0, 120, 255, 255), width=2)
        tiles = []
        for im in (base, talk, cross):
            t = Image.new("RGBA", im.size, (40, 70, 45, 255))
            t.alpha_composite(im)
            k = tile_h / t.height
            tiles.append(t.convert("RGB").resize((max(1, round(t.width * k)), tile_h), Image.LANCZOS))
        row = Image.new("RGB", (sum(t.width + 12 for t in tiles) + 160, tile_h + 12), (255, 255, 255))
        label = name + ("\nflaps: " + ", ".join(p["flap"]) if p.get("flap") else "")
        if name in flap_frames(rig):
            label += "\n(flap frame)"
        ImageDraw.Draw(row).text((8, 8), label, fill=(0, 0, 0))
        x = 160
        for t in tiles:
            row.paste(t, (x, 6))
            x += t.width + 12
        rows.append(row)
    for name, p in rig["poses"].items():
        if p.get("flap"):
            rows.append(_flap_check(cut, rig, name, tile_h))
    sheet = Image.new("RGB", (max(r.width for r in rows), sum(r.height for r in rows)), (255, 255, 255))
    y = 0
    for r in rows:
        sheet.paste(r, (0, y))
        y += r.height
    return sheet


def _flap_check(cut, rig, name, tile_h):
    """One row: the flap frames laid over each other as the renderer lines them up. One sharp head = pinned."""
    from PIL import ImageDraw
    first = rig["poses"][name]
    frames = [first] + [rig["poses"][f] for f in first["flap"] if f != name]
    s0, rot0 = first["face"][2], first.get("rot", 0)
    size = 1400
    canvas = Image.new("RGBA", (size, size), (255, 255, 255, 255))
    lines = []
    for q in frames:
        im = Image.open(cut / q["file"]).convert("RGBA")
        k = s0 / q["face"][2]
        im = im.resize((max(1, round(im.width * k)), max(1, round(im.height * k))), Image.LANCZOS)
        fx, fy = q["face"][0] * k, q["face"][1] * k
        spin = rot0 - q.get("rot", 0)  # the renderer turns the frame by this (clockwise) about the face
        if spin:
            im = im.rotate(-spin, resample=Image.BICUBIC, center=(fx, fy))
        faded = im.copy()
        faded.putalpha(im.getchannel("A").point(lambda a: a // 2))
        canvas.alpha_composite(faded, (round(size / 2 - fx), round(size / 2 - fy)))
        lines.append(f"{q['file']}: face ({q['face'][0] - first['face'][0]:+.0f}, {q['face'][1] - first['face'][1]:+.0f}) "
                     f"x{q['face'][2] / s0:.2f} tilt {q.get('rot', 0) - rot0:+.0f}")
    box = canvas.getbbox() or (0, 0, size, size)
    tile = canvas.crop(box).convert("RGB")
    tile = tile.resize((max(1, round(tile.width * tile_h / tile.height)), tile_h), Image.LANCZOS)
    row = Image.new("RGB", (tile.width + 420, tile_h + 12), (255, 255, 255))
    ImageDraw.Draw(row).text((8, 8), f"{name}: flap frames overlaid\n(one sharp head = pinned)\n"
                             + "\n".join(lines), fill=(0, 0, 0))
    row.paste(tile, (420, 6))
    return row


def main(argv=None):
    ap = argparse.ArgumentParser(description="Build or check a pose-swap face rig from cut PNGs.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("cut_dir")
    b.add_argument("--poses", required=True, help="comma-separated pose names (their PNGs must be in cut_dir)")
    b.add_argument("--default")
    b.add_argument("--lift", default="", help="raise poses off the ground, e.g. jumping=0.06 (fraction of height)")
    b.add_argument("--shake", default="", help="comma-separated poses that shake the camera, e.g. surprised")
    b.add_argument("--flap", action="append", default=[],
                   help="loop wing frames on a pose, e.g. flying=flap-up,flap-down (repeat for more poses)")
    b.add_argument("--mood", action="append", default=[],
                   help="poses that talk with head-<mood>-*.png mouths, e.g. sad=sad,crying (repeat for more moods)")
    pv = sub.add_parser("preview")
    pv.add_argument("cut_dir")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "build":
            names = [n.strip() for n in a.poses.split(",") if n.strip()]
            lift = {}
            for item in filter(None, (x.strip() for x in a.lift.split(","))):
                pose, _, value = item.partition("=")
                lift[pose.strip()] = float(value)
            shake = [x.strip() for x in a.shake.split(",") if x.strip()]
            flap = {}
            for item in a.flap:
                pose, _, frames = item.partition("=")
                flap[pose.strip()] = [x.strip() for x in frames.split(",") if x.strip()]
                if pose.strip() not in names:
                    raise ValueError(f"--flap {pose.strip()}: that pose is not in --poses.")
            moods = {}
            for item in a.mood:
                mood, _, poses_ = item.partition("=")
                moods[mood.strip()] = [x.strip() for x in poses_.split(",") if x.strip()]
                if not NAME.fullmatch(mood.strip()) or not set(moods[mood.strip()]) <= set(names):
                    raise ValueError(f"--mood {item}: give a mood name and poses that are in --poses.")
            for line in build(a.cut_dir, names, a.default, lift, shake, flap, moods):
                print(line)
        else:
            rig = load_rig(Path(a.cut_dir) / "rig.json")
            calibration(a.cut_dir, rig).save(Path(a.cut_dir) / "calibration.png")
        print("wrote", Path(a.cut_dir) / "rig.json", "and", Path(a.cut_dir) / "calibration.png")
    except (ValueError, OSError, KeyError) as e:
        print("face_rig stopped:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
