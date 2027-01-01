"""Standalone episode planner and local renderer. No Claude account required."""
import argparse
from datetime import datetime
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import time
import unicodedata
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import face_rig  # noqa: E402  (validation and lip-sync helpers; image libraries load only when needed)
import keyword_bank
import qc
import sound
import story
import thumbnail

CONFIG = ROOT / "studio.local.json"
EPISODES = ROOT / "src/private/episodes"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,47}\Z")


def read_json(path):
    # utf-8-sig: files saved by Windows PowerShell 5 start with a byte-order mark
    return json.loads(path.read_text(encoding="utf-8-sig"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def safe_slug(slug):
    if not SLUG.fullmatch(slug):
        raise ValueError("Name must be 1–48 lowercase letters, digits or hyphens.")
    return "studio-" + slug


def load_config(path=None):
    cfg = read_json(Path(path) if path else CONFIG)
    cast = cfg.get("cast", {})
    if not isinstance(cast, dict) or not 1 <= len(cast) <= 6:
        raise ValueError("Configure 1–6 characters in studio.local.json.")
    for name, c in cast.items():
        if not re.fullmatch(r"[a-z][a-z0-9_-]{0,31}", name):
            raise ValueError("Invalid cast ID.")
        if not isinstance(c, dict) or not re.fullmatch(r"[a-z][a-z0-9_]{1,40}", c.get("voice", "")):
            raise ValueError("Each character needs a Kokoro voice ID.")
        if not all(k in c for k in ("rig", "cx", "bottom", "width")):
            raise ValueError("Each character needs a rig and position.")
        if isinstance(c["rig"], dict) and "pose_rig" in c["rig"]:
            pose_rig_path(c["rig"]["pose_rig"])
        if "idle_default" in c and not isinstance(c["idle_default"], bool):
            raise ValueError(f"cast.{name}.idle_default must be true or false.")
        if "flap_fps" in c and not (type(c["flap_fps"]) in (int, float) and 1 <= c["flap_fps"] <= 30):
            raise ValueError(f"cast.{name}.flap_fps must be a number from 1 to 30.")
    snd = cfg.get("sound")
    if snd is not None:
        if not isinstance(snd, dict) or set(snd) - {"effects", "music", "music_volume"}:
            raise ValueError('"sound" takes only "effects", "music" and "music_volume".')
        if any(k in snd and not isinstance(snd[k], bool) for k in ("effects", "music")):
            raise ValueError("sound.effects and sound.music must be true or false.")
        v = snd.get("music_volume", 0.05)
        if not (type(v) in (int, float) and 0 < v <= sound.MUSIC_MAX):
            raise ValueError(f"sound.music_volume must be above 0 and at most {sound.MUSIC_MAX}.")
    return cfg


def pose_rig_path(rel):
    """A pose rig.json must sit in an art folder inside the repository (public characters/ or private assets/, src/private/)."""
    if not isinstance(rel, str):
        raise ValueError("pose_rig must be a path such as assets/characters/poses/NAME/cut/rig.json.")
    path = (ROOT / rel).resolve()
    allowed = [(ROOT / d).resolve() for d in ("characters", "assets", "src/private")]
    if path.name != "rig.json" or not any(path.is_relative_to(a) for a in allowed):
        raise ValueError("pose_rig must be a rig.json under characters/, assets/ or src/private/.")
    return path


def cast_poses(cast):
    """Pose names of every pose-swap character: {speaker: [pose, ...]}. Classic rigs are left out."""
    out = {}
    for name, c in cast.items():
        rig = c.get("rig") if isinstance(c, dict) else None
        if isinstance(rig, dict) and "pose_rig" in rig:
            loaded = face_rig.load_rig(pose_rig_path(rig["pose_rig"]))
            frames = face_rig.flap_frames(loaded)
            out[name] = [p for p in loaded["poses"] if p not in frames]  # flap frames are not poses to pick
    return out


BG_DIR = "assets/backgrounds"
BG_EXTS = (".png", ".jpg", ".jpeg", ".webp")


def list_backgrounds(cfg, root=None):
    """Names of the background library: config "backgrounds" (a list of names) or every image in assets/backgrounds/."""
    names = cfg.get("backgrounds")
    if names is None:
        folder = (root or ROOT) / BG_DIR
        names = sorted(f.stem for f in folder.iterdir()
                       if f.is_file() and f.suffix.lower() in BG_EXTS) if folder.is_dir() else []
        names = [n for n in names if SLUG.fullmatch(n)]
    if not isinstance(names, list) or not all(isinstance(n, str) and SLUG.fullmatch(n) for n in names) \
            or len(set(names)) != len(names):
        raise ValueError("backgrounds must be a list of unique lowercase names such as forest-clearing.")
    return names


def background_file(name, root=None):
    """The image for a library background: assets/backgrounds/<name>.png (or .jpg, .jpeg, .webp)."""
    if not isinstance(name, str) or not SLUG.fullmatch(name):
        raise ValueError("Invalid background name.")
    folder = (root or ROOT) / BG_DIR
    found = sorted(f for f in folder.iterdir() if f.stem == name and f.suffix.lower() in BG_EXTS
                   and f.is_file()) if folder.is_dir() else []
    if found:
        return found[0]
    raise ValueError(f"Background {name!r} has no image; put {BG_DIR}/{name}.png in place.")


def line_pose(line):
    """The pose of a script line (sixth item), or None."""
    return line[5] if len(line) > 5 and line[5] else None


def line_background(line):
    """The background a script line switches to (seventh item), or None."""
    return line[6] if len(line) > 6 and line[6] else None


# Hard limits the renderer and voice script accept. A channel profile can only be stricter.
HARD = {"min_lines": 1, "max_lines": 48, "max_line_chars": 180, "max_caption_chars": 45, "max_pause": 3}

# Used when studio.local.json names no channel_profile. Matches the original kids-only behaviour.
DEFAULT_PROFILE = {
    "id": "default",
    "audience": "children aged 3 to 6",
    "language": "English",
    "made_for_kids": True,
    "category_id": "27",
    "format": {"min_lines": 3, "max_lines": 8, "max_line_chars": 180, "max_caption_chars": 45, "max_pause": 2},
    "story_rules": [
        "Create an original, gentle, educational story.",
        "Teach one accurate concept, with a clear beginning and end.",
        "Do not copy existing stories, brands or songs.",
    ],
}


FRAMES = {"9x16": (1080, 1920), "16x9": (1920, 1080)}
GROUND_16X9 = 900  # where standing characters' feet go in a 16x9 frame
# the 16x9 camera zooms up to 1.05 about a point on the ground (src/lib/layout.ts), cutting this much off
CAMERA_MARGIN_X, CAMERA_MARGIN_TOP, CAMERA_MARGIN_BOTTOM = 54, 43, 9
SHORT_MAX_LINES = 16
LONG_MIN_LINES = 8


def _box(rig, pose, c, flap=None):
    """(left, top, right, bottom) of a pose, or of one of its flap frames, in the frame; the same placement
    as posePlace and framePlace in src/lib/poseRig.ts."""
    base = rig["poses"][rig["default_pose"]]
    p = rig["poses"].get(pose, base)
    height = lambda e: e["body"][1] - e["body"][0]
    ratio = lambda a, b: height(a) / height(b) if a.get("body") and b.get("body") else a["face"][2] / b["face"][2]
    k_base = c["width"] / base["w"]
    k = k_base * ratio(base, p)
    left = c["cx"] + (base["face"][0] - base["w"] / 2) * k_base - p["face"][0] * k
    soles = p["h"] if rig.get("perch") else p.get("feet", p["h"])  # a perched one sits on its branch
    top = c["bottom"] - k * (soles + p.get("lift", 0) * p["h"])
    if flap:  # scaled and moved so its face lands on the pose's face, then turned about that face
        fr = rig["poses"][flap]
        face_x, face_y = left + p["face"][0] * k, top + p["face"][1] * k
        spin = math.radians((p.get("rot") or 0) - (fr.get("rot") or 0))  # degrees clockwise, as framePlace
        k *= ratio(p, fr)
        p, left, top = fr, face_x - fr["face"][0] * k, face_y - fr["face"][1] * k
        if spin:
            corners = [(x, y) for x in (left, left + p["w"] * k) for y in (top, top + p["h"] * k)]
            turned = [(face_x + (x - face_x) * math.cos(spin) - (y - face_y) * math.sin(spin),
                       face_y + (x - face_x) * math.sin(spin) + (y - face_y) * math.cos(spin)) for x, y in corners]
            xs, ys = zip(*turned)
            return min(xs), min(ys), max(xs), max(ys)
    return left, top, left + p["w"] * k, top + p["h"] * k


def _perch_box(rig, c):
    """The branch a perched character sits on, placed as PosePuppet.tsx draws it, or None."""
    perch = rig.get("perch")
    if not perch:
        return None
    base = rig["poses"][rig["default_pose"]]
    left, top, _, _ = _box(rig, rig["default_pose"], c)
    k = c["width"] / base["w"]
    x0, y0 = left + (perch["cx"] - perch["w"] / 2) * k, top + (perch["cy"] - perch["h"] / 2) * k
    return x0, y0, x0 + perch["w"] * k, y0 + perch["h"] * k


def _shown_box(rig, c, held, speaking):
    """Everything one character covers during a line, as one box (src/studio/Story.tsx picks the pictures).
    The speaker talks in its held pose and then, in the pause, listens like everyone else: an idle_default
    character goes back to its default pose, and any pose with flap frames flaps."""
    rest = rig["default_pose"] if c.get("idle_default") else held
    boxes = [_box(rig, held, c)] if speaking else []
    boxes += [_box(rig, rest, c, f) for f in rig["poses"].get(rest, {}).get("flap") or [None]]
    boxes += [b for b in [_perch_box(rig, c)] if b]
    left, top, right, bottom = zip(*boxes)
    return min(left), min(top), max(right), max(bottom)


def frame_errors(data, cast, rigs, frame):
    """16x9 only: who would be cut off, overlap a neighbour or miss the ground line, following the pictures
    each line really shows. rigs = {character: its loaded pose rig}."""
    if frame != "16x9":
        return []
    width, height = FRAMES[frame]
    shown = {line[0]: data["shows"][line[0]].get("on") or list(cast) for line in data["lines"]}
    seen = [name for name in cast if any(name in on for on in shown.values())]
    errors = [f"{name} has no pose rig; a 16x9 episode needs one for every character on screen."
              for name in seen if name not in rigs]
    # shortcut: a flying or perched character is known only by its default pose; add a rig field if one walks too
    errors += [f"{name} stands at bottom {cast[name]['bottom']}, not on the ground line {GROUND_16X9}."
               for name, rig in rigs.items()
               if name in seen and not rig.get("perch") and rig["default_pose"] != "flying" and cast[name]["bottom"] != GROUND_16X9]
    held = {}
    for n, line in enumerate(data["lines"], 1):
        speaker = line[1]
        held[speaker] = line_pose(line) or (rigs.get(speaker) or {}).get("default_pose")
        boxes = []
        for name in shown[line[0]]:
            rig = rigs.get(name)
            if not rig:
                continue
            box = _shown_box(rig, cast[name], held.get(name) or rig["default_pose"], name == speaker)
            if box[0] < CAMERA_MARGIN_X or box[1] < CAMERA_MARGIN_TOP or box[2] > width - CAMERA_MARGIN_X \
                    or box[3] > height - CAMERA_MARGIN_BOTTOM:
                errors.append(f"line {n}: {name} is partly outside the frame once the camera pushes in.")
            for other, o in boxes:
                if min(box[2], o[2]) - max(box[0], o[0]) > 20 and min(box[3], o[3]) - max(box[1], o[1]) > 20:
                    errors.append(f"line {n}: {other} and {name} overlap.")
            boxes.append((name, box))
    return errors


def load_profile(cfg):
    """The channel profile named by studio.local.json, or the built-in default."""
    rel = cfg.get("channel_profile")
    if not rel:
        prof = json.loads(json.dumps(DEFAULT_PROFILE))
        prof["dir"], prof["frame"] = None, "9x16"
        return prof
    path = (ROOT / rel).resolve()
    if not path.is_relative_to(ROOT.resolve()) or not path.is_file():
        raise ValueError("channel_profile must be a profile.json file inside the repository.")
    prof = read_json(path)
    if not isinstance(prof, dict) or not isinstance(prof.get("id"), str):
        raise ValueError("Channel profile needs an id.")
    if not isinstance(prof.get("made_for_kids"), bool):
        raise ValueError("Channel profile must set made_for_kids to true or false.")
    if not re.fullmatch(r"[0-9]{1,3}", str(prof.get("category_id", ""))):
        raise ValueError("Channel profile needs a YouTube category_id such as \"27\".")
    fmt = {**DEFAULT_PROFILE["format"], **prof.get("format", {})}
    if prof.get("frame") == "16x9" and "min_lines" not in prof.get("format", {}):
        fmt["min_lines"] = LONG_MIN_LINES
    for key, value in fmt.items():
        if key not in HARD or type(value) not in (int, float):
            raise ValueError("Unknown or invalid format setting: " + key)
        if key != "min_lines" and value > HARD[key]:
            raise ValueError(f"format.{key} may be at most {HARD[key]}.")
    frame = prof.get("frame", "9x16")
    if frame == "9x16" and fmt["max_lines"] > SHORT_MAX_LINES:
        raise ValueError(f"format.max_lines may be at most {SHORT_MAX_LINES} for a 9x16 Short.")
    if not 1 <= fmt["min_lines"] <= fmt["max_lines"]:
        raise ValueError("format.min_lines must be between 1 and max_lines.")
    rules = prof.get("story_rules", [])
    if not isinstance(rules, list) or not all(isinstance(r, str) for r in rules):
        raise ValueError("story_rules must be a list of sentences.")
    prof["format"] = fmt
    prof.setdefault("audience", "a general audience")
    prof.setdefault("language", "English")
    if prof.setdefault("frame", "9x16") not in FRAMES:
        raise ValueError("Channel profile frame must be one of: " + ", ".join(FRAMES) + ".")
    prof["dir"] = path.parent
    return prof


def episode_errors(data, cast, fmt=None, poses=None, backgrounds=None):
    """Every problem in a draft, worded so a model can fix it. Empty list means valid.

    A line may carry a sixth item, the speaker's pose, when the speaker has a pose rig
    (poses = {speaker: [pose names]}), and a seventh, the background it switches to (one of
    backgrounds). The sixth item may be null when a line changes the background but not the pose.
    """
    poses = poses or {}
    backgrounds = backgrounds or []
    fmt = fmt or HARD
    if not isinstance(data, dict):
        return ["The top level must be a JSON object with title, description and lines."]
    errors = []
    title, desc, lines = data.get("title"), data.get("description"), data.get("lines")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
        errors.append("title must be a string of 1 to 100 characters.")
    if not isinstance(desc, str) or len(desc) > 5000:
        errors.append("description must be a string of at most 5000 characters.")
    lo, hi = max(fmt["min_lines"], HARD["min_lines"]), min(fmt["max_lines"], HARD["max_lines"])
    if not isinstance(lines, list) or not lo <= len(lines) <= hi:
        short = (f" There are {len(lines)}; the minimum is {lo}. Add real story steps that teach or move the "
                 "story on; do not pad or repeat lines.") if isinstance(lines, list) and len(lines) < lo else ""
        errors.append(f"lines must be a list of {lo} to {hi} items." + short)
        return errors
    seen = set()
    for n, line in enumerate(lines, 1):
        where = f"line {n}"
        if not isinstance(line, list) or len(line) not in (5, 6, 7):
            errors.append(f"{where} must be [id, speaker, spoken text, caption, pause_seconds] "
                          "with an optional sixth item, the pose, and seventh, the background.")
            continue
        ident, speaker, text, caption, pause = line[:5]
        if len(line) >= 6 and line[5] not in (None, ""):
            allowed = poses.get(speaker)
            if not allowed and line[5] in backgrounds and len(line) == 6:
                errors.append(f"{where}: {json.dumps(line[5])} is a place, not a pose; put it as the seventh "
                              "item and use null as the sixth.")
            elif not allowed:
                errors.append(f"{where}: {json.dumps(speaker)} has no poses; "
                              + ("use null as the sixth item." if len(line) == 7 else "drop the sixth item."))
            elif line[5] in backgrounds and line[5] not in allowed:
                errors.append(f"{where}: {json.dumps(line[5])} is a place, not a pose; put it as the seventh "
                              "item and use null as the sixth.")
            elif line[5] not in allowed:
                errors.append(f"{where}: pose {json.dumps(line[5])} is not one of: " + ", ".join(allowed) + ".")
        if len(line) == 7 and line[6] not in (None, ""):
            if not backgrounds:
                errors.append(f"{where}: no backgrounds are set up; drop the seventh item.")
            elif line[6] not in backgrounds:
                errors.append(f"{where}: background {json.dumps(line[6])} is not one of: " + ", ".join(backgrounds) + ".")
        if not isinstance(ident, str) or not SLUG.fullmatch(ident) or ident in seen:
            errors.append(f"{where}: id must be a unique lowercase slug such as \"hook\" or \"end\".")
        seen.add(ident)
        if speaker not in cast:
            errors.append(f"{where}: speaker {json.dumps(speaker)} is not allowed; use one of: " + ", ".join(cast) + ".")
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= fmt["max_line_chars"]:
            size = len(text) if isinstance(text, str) else 0
            errors.append(f"{where}: spoken text is {size} characters; it must be 1 to {fmt['max_line_chars']}.")
        if not isinstance(caption, str) or len(caption.strip()) > fmt["max_caption_chars"]:
            size = len(caption) if isinstance(caption, str) else 0
            errors.append(f"{where}: caption is {size} characters; it must be text of 0 to "
                          f"{fmt['max_caption_chars']}. It only marks key words.")
        if type(pause) not in (int, float) or not 0 <= pause <= fmt["max_pause"]:
            errors.append(f"{where}: pause must be a number from 0 to {fmt['max_pause']}.")
    if "shows" in data:
        errors += story.shows_errors(data, cast)
    return errors


def rest_errors(data, poses):
    return [f"shot {i}: rest names {who}'s pose {pose!r}, which its rig does not have."
            for i, shot in (data.get("shows") or {}).items() if isinstance(shot, dict)
            for who, pose in (shot.get("rest") if isinstance(shot.get("rest"), dict) else {}).items()
            if poses is not None and pose not in poses.get(who, [])]


def validate_episode(data, cast, fmt=None, poses=None, backgrounds=None):
    errors = episode_errors(data, cast, fmt, poses, backgrounds) + rest_errors(data, poses)
    if errors:
        raise ValueError(" ".join(errors))
    return data


def metadata_errors(meta):
    """Checks the optional packaging fields written after /yt-package and /yt-seo."""
    if not isinstance(meta, dict):
        return ["Metadata must be a JSON object."]
    errors = []
    allowed = {"title", "description", "tags", "thumbnail", "model"}
    extra = sorted(set(meta) - allowed)
    if extra:
        errors.append("Unknown metadata keys: " + ", ".join(extra) + ". Allowed: " + ", ".join(sorted(allowed)) + ".")
    if "title" in meta and (not isinstance(meta["title"], str) or not 1 <= len(meta["title"].strip()) <= 100):
        errors.append("title must be 1 to 100 characters.")
    if "description" in meta and (not isinstance(meta["description"], str) or len(meta["description"]) > 5000):
        errors.append("description must be at most 5000 characters.")
    if "description" in meta and isinstance(meta["description"], str) and re.search(r"[<>]", meta["description"]):
        errors.append("description must not contain < or > characters (YouTube rejects them).")
    tags = meta.get("tags", [])
    if not isinstance(tags, list) or not all(isinstance(t, str) and 1 <= len(t.strip()) <= 30 for t in tags):
        errors.append("tags must be a list of strings of 1 to 30 characters.")
    elif len(tags) > 15 or sum(len(t) + (2 if " " in t else 0) for t in tags) + max(len(tags) - 1, 0) > 500:
        errors.append("Use at most 15 tags and 500 characters of tags in total.")
    if "model" in meta and not isinstance(meta["model"], str):
        errors.append("model must be a string.")
    thumb = meta.get("thumbnail")
    if thumb is not None:
        if not isinstance(thumb, dict) or set(thumb) - {"text", "idea"}:
            errors.append("thumbnail must be an object with text and idea.")
        else:
            text, idea = thumb.get("text", ""), thumb.get("idea", "")
            if not isinstance(text, str) or len(text.split()) > 3:
                errors.append("thumbnail.text must be at most 3 words.")
            if not isinstance(idea, str) or len(idea) > 300:
                errors.append("thumbnail.idea must be at most 300 characters.")
    return errors


def extract_json(content):
    """Pull one JSON object out of a model reply.

    Drops reasoning blocks, prefers a ```json fence, then takes the first {...} that parses, so a
    line of prose before or after the object does no harm. A reply that opens an object but never
    closes it was cut off, usually because the model ran out of reply tokens.
    """
    text = re.sub(r"<think>.*?(</think>|\Z)", "", content or "", flags=re.S | re.I).strip()
    if not text:
        raise ValueError("The reply was empty (the model may have used its whole token budget thinking).")
    fenced = re.findall(r"```(?:json)?\s*(\{.*?\})\s*```", text, flags=re.S | re.I)
    decoder = json.JSONDecoder()
    first_error = None
    for chunk in fenced + [text]:
        for m in re.finditer(r"\{", chunk):
            try:
                obj, _ = decoder.raw_decode(chunk, m.start())
            except ValueError as e:
                first_error = first_error or e
                continue
            if isinstance(obj, dict):
                return obj
    if "{" not in text:
        raise ValueError("The reply has no JSON object.")
    if text.count("{") > text.count("}") or text.count("[") > text.count("]"):
        raise ValueError("The reply was cut off before the JSON object ended (too long for the reply tokens).")
    raise ValueError("The JSON object does not parse: " + str(first_error))


def save_raw_reply(attempt, content):
    """Keep a failed reply for reading: src/private/plan-debug/attempt-N.txt (git-ignored)."""
    folder = ROOT / "src/private/plan-debug"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"attempt-{attempt}.txt"
    path.write_text(content or "", encoding="utf-8")
    return path


def reply_preview(content, size=160):
    text = (content or "").replace("\n", " ")
    if len(text) <= 2 * size:
        return text
    return text[:size] + " ... " + text[-size:]


def endpoint(llm):
    base = llm["base_url"].rstrip("/")
    u = urllib.parse.urlsplit(base)
    if u.username or u.password or u.query or u.fragment or not u.hostname:
        raise ValueError("Invalid LLM base URL.")
    local = u.hostname in ("localhost", "127.0.0.1", "::1")
    if not (local and u.scheme == "http") and not (llm.get("allow_remote") is True and u.scheme == "https"):
        raise ValueError("Use loopback HTTP or explicitly enable allow_remote for HTTPS.")
    return base + "/chat/completions"


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("LLM endpoint redirects are refused.")


def chat(llm, messages, max_tokens=1400):
    """Ask the preferred llm.models in order, then llm.model (the router's own choice, such as auto)."""
    preferred, model = llm.get("models", []), llm.get("model", "")
    if not isinstance(preferred, list) or not all(isinstance(m, str) and m for m in preferred):
        raise ValueError("llm.models must be a list of model names.")
    if not model or model == "REPLACE_WITH_LOCAL_MODEL":
        raise ValueError("Set your model name in studio.local.json.")
    for name in preferred:
        try:
            return chat_model(llm, name, messages, max_tokens)
        except (OSError, ValueError, KeyError, IndexError, TypeError) as e:
            print(f"Model {name} failed ({e}); trying the next one.", file=sys.stderr)
    for wait in (5, 15):  # the router sometimes fails to reach its provider
        try:
            return chat_model(llm, model, messages, max_tokens)
        except urllib.error.HTTPError as e:
            if e.code not in (502, 503, 504):
                raise
            print(f"The model server answered {e.code}; trying again in {wait} seconds.", file=sys.stderr)
            time.sleep(wait)
    return chat_model(llm, model, messages, max_tokens)


def chat_model(llm, model, messages, max_tokens):
    url = endpoint(llm)
    body = json.dumps({"model": model, "messages": messages,
                       "temperature": 0.7, "max_tokens": max_tokens}).encode()
    headers = {"Content-Type": "application/json"}
    if os.environ.get("STUDIO_LLM_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["STUDIO_LLM_API_KEY"]
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    timeout = float(llm.get("timeout_seconds", 120))
    with urllib.request.build_opener(NoRedirect).open(req, timeout=timeout) as response:
        raw = response.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError("LLM response too large.")
    reply = json.loads(raw)
    return reply["choices"][0]["message"]["content"] or "", reply.get("model", model)


def library_note(frame, backgrounds, limit=20):
    """Where a shot should happen and what it should hold, from the art that exists. Without library
    settings, the background names stand in for them."""
    library = story.for_frame(story.load_library(), frame)
    settings = list(dict.fromkeys(b["setting"] for b in library["backgrounds"] if b.get("file") and b.get("setting")))
    settings = settings or list(backgrounds or [])
    props = list(dict.fromkeys(p["objects"][0] for p in library["props"] if p.get("objects")))
    places = {b.get("setting"): b["place"] for b in library["backgrounds"] if b.get("place")}
    named = [f"{s} ({places[s]})" if s in places else s for s in settings[:limit]]
    note = f" Prefer these settings: {', '.join(named)}." if settings else ""
    if places:
        note += " No indoor things (bed, pillow, blanket) outdoors."
    return note + (f" Prefer these objects: {', '.join(props[:limit])}." if props else "")


def shot_list_errors(data):
    """A planned episode needs a shot list; a hand-written draft is only held to it at render time."""
    if not isinstance(data, dict):
        return []  # reported by the script validator
    if "shows" in data:
        shows = data["shows"] if isinstance(data["shows"], dict) else {}
        bare = [str(k) for k, shot in shows.items() if isinstance(shot, dict) and "mentions" not in shot]
        return [f'Add "mentions" to the shot of: {", ".join(bare)}.'] if bare else []
    ids = ", ".join(str(line[0]) for line in data.get("lines") or [] if isinstance(line, list) and line)
    return ['There is no "shows" key. Add "shows": one shot per line id (' + ids + '), each '
            '{"setting", "weather", "time", "objects"}.']


def tag_errors(data):
    """Tags are wanted but optional: the planner asks again, then keeps the story without them."""
    tags = data.get("tags") if isinstance(data, dict) else None
    if isinstance(tags, list) and 3 <= len(tags) <= 5 and all(plain_tag(t) for t in tags):
        return []
    return ["tags must be a list of 3 to 5 plain words or short phrases, no # or punctuation, "
            "each under 30 characters."]


def plain_tag(tag):
    """Letters, digits and combining marks of any language, with spaces, hyphens and apostrophes."""
    return (isinstance(tag, str) and bool(tag.strip()) and len(tag) < 30
            and all(c in " -'\u2019\u200c\u200d" or unicodedata.category(c)[0] in "LMN" for c in tag))


def plan_prompt(cfg, profile, poses=None, backgrounds=None, must=()):
    fmt = profile["format"]
    pose_note = "".join(
        f" {who} can also take a pose: add it as a sixth item, one of: {', '.join(names)}."
        for who, names in (poses or {}).items())
    wide = profile["frame"] == "16x9"
    kind = "landscape YouTube episode" if wide else "vertical YouTube Short"
    on_note = (' Each shot also has "on": the 1 to 4 speakers drawn during that line, the line\'s speaker '
               "among them.") if wide else ""
    return (
        f"Write an original script for one {kind} for {profile['audience']}, "
        f"in {profile['language']}. " + " ".join(profile.get("story_rules", [])) + " "
        "Return ONLY one JSON object, no other text, with keys title, description, tags, lines. "
        "tags: 3 to 5 plain words or short phrases, no #, each under 30 characters. "
        "lines is a list; each item is [id, speaker, spoken text, caption, pause_seconds]. "
        f"Use {fmt['min_lines']} to {fmt['max_lines']} lines, each adding something; never pad. "
        f"Spoken text at most {fmt['max_line_chars']} characters, caption at most "
        f"{fmt['max_caption_chars']} characters, pause 0 to {fmt['max_pause']} seconds. "
        "The screen shows the spoken text; the caption only marks its key word, in *stars* and spelled as spoken. "
        "ids are unique lowercase words such as hook, middle, end. "
        "Allowed speakers: " + ", ".join(cfg["cast"]) + ". "
        'Example item: ["hook", "' + next(iter(cfg["cast"])) + '", "Look up!", "Look *up*!", 0.5]'
        + pose_note
        + '\nAlso return "shows": one shot per line id, {"setting", "weather", "time", "objects", "mentions"}. '
          "setting: a place name; at most 3 settings." + library_note(profile["frame"], backgrounds)
        + f" weather: {'/'.join(story.WEATHER)}; time: {'/'.join(story.TIMES)}; change them only with the story, "
          "storms stay gentle, never scary. objects: every object or creature the line says is there. "
          "mentions: every visible thing the text names (objects, creatures, weather, body parts like roots), "
          "in the text's words; each must be in objects."
        + " The characters' own hands, fingers, paws, wings, feet and teeth need no object."
        + " Never put the setting, sky, day, night or a time such as morning in objects; the setting, time and weather fields say those."
        + on_note
        + f" The first line is the hook: at most {story.HOOK_WORDS} words, a question or an exclamation, and"
          " something the child can see happens or appears in it (an object, a creature or a pose)."
        + (f" The spoken lines must teach these facts, using each word exactly: {', '.join(must)}." if must else "")
    )


def plan(cfg, topic, profile=None, retries=2, must=()):
    """Ask the model, check the answer, and send the exact problems back until it passes."""
    profile = profile or load_profile(cfg)
    if keyword_bank.BANK.is_file():
        keyword_bank.check_art(keyword_bank.matching(keyword_bank.load(), topic),
                               story.for_frame(story.load_library(), profile["frame"]))
    poses = cast_poses(cfg["cast"])
    backgrounds = list_backgrounds(cfg)
    messages = [{"role": "system", "content": plan_prompt(cfg, profile, poses, backgrounds, must)},
                {"role": "user", "content": topic}]
    problems, untagged = [], None  # untagged: the latest good story whose tags were not
    for attempt in range(retries + 1):
        # room for reasoning models, whose thinking counts against max_tokens and can cut the JSON short
        room = max(4096, 250 * profile["format"]["max_lines"])  # a long script with its shot list
        try:
            content, model = chat(cfg["llm"], messages, max_tokens=int(cfg["llm"].get("max_tokens", room)))
        except (ValueError, OSError) as e:
            if untagged is None:
                raise
            print(f"Attempt {attempt + 1}: {e}", file=sys.stderr)
            break
        try:
            data = extract_json(content)
            problems = (episode_errors(data, cfg["cast"], profile["format"], poses, backgrounds)
                        + shot_list_errors(data)
                        + keyword_bank.lesson_errors(data.get("lines") if isinstance(data, dict) else [], must))
            bad_tags = tag_errors(data)
            if not problems and bad_tags:
                untagged = {**data, "model": model}
            problems += bad_tags
        except ValueError as e:  # json.JSONDecodeError is a ValueError
            problems = ["Your reply was not one valid JSON object: " + str(e)]
            saved = save_raw_reply(attempt + 1, content)
            print(f"Attempt {attempt + 1}: reply of {len(content or '')} characters, saved to "
                  f"{saved.relative_to(ROOT)}: {reply_preview(content)}", file=sys.stderr)
        if not problems:
            return {**data, "model": model}
        last = attempt == retries
        print(f"Attempt {attempt + 1}: {len(problems)} problem(s)"
              + ("." if last else "; asking the model to fix them."), file=sys.stderr)
        for problem in problems:
            print("  - " + problem, file=sys.stderr)
        if last:
            break
        messages += [{"role": "assistant", "content": content},
                     {"role": "user", "content": "Fix these problems and return the whole corrected JSON object only:\n- "
                      + "\n- ".join(problems)}]
    if untagged is not None:
        print("Warning: no tags saved; the model did not give usable ones. The story is kept.", file=sys.stderr)
        return {k: v for k, v in untagged.items() if k != "tags"}
    raise ValueError("The model's script still fails validation: " + " ".join(problems))


def save_episode(name, data):
    folder = EPISODES / safe_slug(name)
    folder.mkdir(parents=True, exist_ok=False)
    write_json(folder / "script.json", {k: data[k] for k in ("lines", "shows") if k in data})
    write_json(folder / "metadata.json", {k: data[k] for k in ("title", "description", "tags", "model") if k in data})
    return folder


def script_digest(folder):
    """script.json holds the lines and the shot list; title, description and tags may change after approval."""
    return hashlib.sha256((folder / "script.json").read_bytes()).hexdigest()


def record_approval(folder):
    write_json(folder / "review.json",
               {"sha256": script_digest(folder), "approved_at": datetime.now().isoformat(timespec="seconds")})


def approved(folder):
    try:
        return read_json(folder / "review.json")["sha256"] == script_digest(folder)
    except (OSError, ValueError, KeyError, TypeError):
        return False


def run(args, env=None):
    subprocess.run(args, cwd=ROOT, env=env, check=True)


def prepare(cfg, name):
    """Check the episode, stage its art, voice it and write props.json. Returns that file."""
    slug = safe_slug(name)
    folder = EPISODES / slug
    read_script = qc.script_sha(folder)  # the script this render is made from, for the QC gate
    data = read_json(folder / "script.json")
    meta = read_json(folder / "metadata.json")
    poses = cast_poses(cfg["cast"])
    library = list_backgrounds(cfg)
    profile = load_profile(cfg)
    frame = profile["frame"]
    # a Short keeps its own cap: only a 16x9 episode may use the long-form line count
    fmt = {**HARD, "max_lines": SHORT_MAX_LINES if frame == "9x16" else profile["format"]["max_lines"]}
    validate_episode({**meta, **data}, cfg["cast"], fmt, poses=poses, backgrounds=library)
    if "shows" not in data:
        raise ValueError("No shot list: add \"shows\" to script.json before rendering (docs/STORY-FIRST.md).")
    assets_lib = story.for_frame(story.load_library(), frame)
    absent = story.missing(data, cfg["cast"], assets_lib)
    if absent:
        raise ValueError("Missing art, so nothing was rendered: " + "; ".join(absent) + ".")
    loaded = {k: face_rig.load_rig(pose_rig_path(cfg["cast"][k]["rig"]["pose_rig"])) for k in poses}
    bad = frame_errors(data, cfg["cast"], loaded, frame)
    if bad:
        raise ValueError(" ".join(bad))
    if not approved(folder):
        raise ValueError(f"Not approved, or the script or shot list changed since: nothing was rendered. "
                         f"Read \"studio.py shots {name}\", then run \"studio.py approve {name}\".")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise ValueError("npm not found.")
    if cfg["background"] == "demo/bg.png" and not (ROOT / "public/demo/bg.png").exists():
        run([npm, "run", "art"])
    rigs = {k: stage_rig(k, v["rig"]) if k in poses else v["rig"] for k, v in cfg["cast"].items()}
    staged = stage_art(data["shows"], cfg["cast"], assets_lib)
    default_bg = staged[story.background_for(data["shows"][data["lines"][0][0]], assets_lib)[0]["name"]]
    assets = [default_bg] + [r["file"] for k, r in rigs.items() if k not in poses]
    for asset in assets:
        p = (ROOT / "public" / asset).resolve()
        if not p.is_relative_to((ROOT / "public").resolve()) or not p.is_file():
            raise ValueError("Missing or invalid public asset: " + str(asset))
    voices = folder / "voices.json"
    write_json(voices, {k: {x: v[x] for x in ("voice", "speed", "pitch") if x in v}
                        for k, v in cfg["cast"].items()})
    env = {**os.environ, "STUDIO_VOICES_FILE": str(voices)}
    run([sys.executable, "scripts/make_episode_audio.py", str(folder)], env)
    timeline = add_poses_and_mouths(read_json(folder / "timeline.json"), data["lines"], poses)
    timeline = story.add_shots(timeline, data["shows"], cfg["cast"], assets_lib, staged)
    story.mix_weather(ROOT / "public" / slug / "narration.wav", timeline["lines"], timeline.get("fps", 30))
    sound.mix_sound(ROOT / "public" / slug / "narration.wav", timeline["lines"], timeline.get("fps", 30),
                    cfg.get("sound"), sound.rig_info(loaded), slug)
    props = {"timeline": timeline, "format": frame, "background": default_bg, "cast": {
        k: {"rig": rigs[k], **{x: v[x] for x in ("cx", "bottom", "width", "idle_default", "flap_fps") if x in v}}
        for k, v in cfg["cast"].items()
    }}
    props_path = folder / "props.json"
    write_json(props_path, {**props, "script_sha256": read_script})
    return props_path


def render(cfg, name):
    slug = safe_slug(name)
    out = ROOT / "out" / (slug + ".mp4")
    if out.exists():
        raise ValueError("Output already exists; choose a new episode name or move the old output.")
    report = run_qc(slug, prepare(cfg, name))
    shutil.copyfile(report["video"], out)
    print("Rendered:", out)


def run_qc(slug, props_path):
    """Render the episode as one QC run and say what is still open."""
    report = qc.build(EPISODES / slug, props_path, ROOT / "out" / "qc" / slug)
    print("QC run", report["run"], "video:", report["video"])
    for seg in report["segments"]:
        print(f"  {seg['id']}: {seg['status']} ({seg['why']})")
    items = qc.open_items(report)
    print("QC gate:", "PASS" if not items else "FAIL\n  " + "\n  ".join(items))
    print("Report:", EPISODES / slug / "qc" / "report.md")
    return report


def stage_part(src, dest, body, part):
    """Copy a cutout part, losing only the paper rim that body and part have together at rest: its cut
    edges lie inside the figure, where trimming them would open a gap."""
    try:
        import sheet_cut
        from PIL import Image, ImageChops
        with Image.open(src / body) as b, Image.open(src / part["file"]) as p:
            whole, piece = b.convert("RGBA"), p.convert("RGBA")
            x, y = part["at"]
            whole.alpha_composite(piece, (x, y))
            rim = sheet_cut.defringe(whole).getchannel("A").crop((x, y, x + piece.width, y + piece.height))
            piece.putalpha(ImageChops.darker(piece.getchannel("A"), rim))
            piece.save(dest / part["file"])
    except (ImportError, OSError):
        shutil.copyfile(src / part["file"], dest / part["file"])


def stage_rig(name, rig_cfg):
    """Copy a pose rig's PNGs to public/cast/<name>/ and return the rig with public paths."""
    src = pose_rig_path(rig_cfg["pose_rig"])
    rig = face_rig.load_rig(src)
    dest = ROOT / "public" / "cast" / name
    dest.mkdir(parents=True, exist_ok=True)
    pub = f"cast/{name}/"
    sets = [rig["mouth"], *rig.get("mouths", {}).values()]
    extra = [rig["eyes"]["file"]] + ([rig["perch"]["file"]] if "perch" in rig else [])
    for f in [f for m in sets for f in m["files"].values()] + extra:
        shutil.copyfile(src.parent / f, dest / f)
    for p in rig["poses"].values():  # the art stays as cut; only the staged copy loses its paper rim
        try:
            import sheet_cut
            from PIL import Image
            with Image.open(src.parent / p["file"]) as img:
                sheet_cut.defringe(img).save(dest / p["file"])
        except (ImportError, OSError):  # no image libraries, or not an image they read
            shutil.copyfile(src.parent / p["file"], dest / p["file"])
        face_rig.add_feet(p, dest / p["file"])  # measured on the art that is drawn, not on the source
        for part in p.get("parts", []):
            stage_part(src.parent, dest, p["file"], part)
        face_rig.add_parts(p, dest)
        if "feet" not in p:
            print(f"Warning: could not find the feet in {p['file']} (is Pillow installed?); "
                  "the image edge is placed on the ground instead.")
    out = json.loads(json.dumps(rig))
    out["kind"] = "poses"
    for p in out["poses"].values():
        p["file"] = pub + p["file"]
        for part in p.get("parts", []):
            part["file"] = pub + part["file"]
    for m in [out["mouth"], *out.get("mouths", {}).values()]:
        m["files"] = {k: pub + f for k, f in m["files"].items()}
    if "perch" in out:
        out["perch"]["file"] = pub + out["perch"]["file"]
    out["eyes"]["file"] = pub + out["eyes"]["file"]
    return out


def add_poses_and_mouths(timeline, script_lines, poses):
    """Copy each line's pose from the script and add one mouth shape per frame for pose rigs."""
    by_id = {line[0]: line for line in script_lines}
    for item in timeline["lines"]:
        line = by_id.get(item["id"])
        if item["speaker"] in poses:
            if line and line_pose(line):
                item["pose"] = line_pose(line)
            item["vis"] = (face_rig.visemes_from_phones(item["phones"], item["env"], timeline.get("fps", 30))
                           if item.get("phones") else face_rig.visemes(item["text"], item["env"]))
    return timeline


def stage_art(shows, cast, library):
    """Copy the paintings and props a shot list uses to public/ and return {library name: public path}."""
    out = {}
    assets = (ROOT / "assets").resolve()
    for folder, entries, names in zip(("bg", "props"), (library["backgrounds"], library["props"]),
                                      story.art_names(shows, cast, library)):
        for entry in entries:
            if entry["name"] not in names:
                continue
            for key, file in ((entry["name"], entry["file"]), (entry["name"] + ":flying", entry.get("flying"))):
                if not file:
                    continue
                src = (assets / file).resolve()
                if not src.is_relative_to(assets) or not src.is_file():
                    raise ValueError(f"The library lists {entry['name']!r} but assets/{file} is not there.")
                dest = ROOT / "public" / folder
                dest.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dest / src.name)
                out[key] = f"{folder}/{src.name}"
    return out


def used_backgrounds(cfg, script_lines, library):
    """Library backgrounds this episode needs: every line's seventh item, plus config "background" if it is a library name."""
    names = [line_background(line) for line in script_lines if line_background(line)]
    if cfg.get("background") in library:
        names.insert(0, cfg["background"])
    return list(dict.fromkeys(names))


def stage_backgrounds(names):
    """Copy library backgrounds to public/bg/ and return {name: public path}."""
    dest = ROOT / "public" / "bg"
    out = {}
    for name in names:
        src = background_file(name)
        dest.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, dest / src.name)
        out[name] = "bg/" + src.name
    return out


def add_backgrounds(timeline, script_lines, default, staged):
    """Give every timeline line the public path of its background: its own seventh item, else the line before's."""
    by_id = {line[0]: line for line in script_lines}
    current = default
    for item in timeline["lines"]:
        name = line_background(by_id.get(item["id"], []))
        if name:
            current = staged[name]
        item["bg"] = current
    return timeline


def recast(cfg, src, name, speaker, cycle_poses=False):
    """Copy an episode and give every line to one character (optionally stepping through its poses)."""
    if speaker not in cfg["cast"]:
        raise ValueError("Speaker must be one of the configured cast: " + ", ".join(cfg["cast"]) + ".")
    source = EPISODES / safe_slug(src)
    target = EPISODES / safe_slug(name)
    if target.exists():
        raise ValueError("Episode already exists; choose a new name.")
    data = read_json(source / "script.json")
    meta = read_json(source / "metadata.json")
    names = cast_poses(cfg["cast"]).get(speaker, [])
    if cycle_poses and not names:
        raise ValueError(f"{speaker} has no pose rig, so there are no poses to step through.")
    lines = []
    for i, line in enumerate(data["lines"]):
        new = [line[0], speaker, *line[2:5]]
        if cycle_poses:
            new.append(names[i % len(names)])
        if line_background(line):
            new += [None] * (6 - len(new)) + [line_background(line)]
        lines.append(new)
    target.mkdir(parents=True)
    out = {**data, "lines": lines}
    if "shows" in data:
        spoke = {line[1] for line in data["lines"]}
        out["shows"] = {k: {**shot, "on": list(dict.fromkeys(speaker if o in spoke else o for o in shot["on"]))}
                        if "on" in shot else shot for k, shot in data["shows"].items()}
    write_json(target / "script.json", out)
    write_json(target / "metadata.json", meta)
    return report([], "saved " + str(target.relative_to(ROOT)))


def report(errors, ok_message):
    """Plain output that an agent or a person can act on."""
    if errors:
        print("INVALID")
        for e in errors:
            print("- " + e)
        return 2
    print("OK " + ok_message)
    return 0


def import_draft(cfg, profile, name, draft_path, must=()):
    data = read_json(Path(draft_path))
    errors = episode_errors(data, cfg["cast"], profile["format"], cast_poses(cfg["cast"]), list_backgrounds(cfg))
    if isinstance(data, dict) and "tags" in data:
        errors += metadata_errors({"tags": data["tags"]})
    if isinstance(data, dict) and isinstance(data.get("lines"), list):
        errors += keyword_bank.lesson_errors(data["lines"], must)
    if errors:
        return report(errors, "")
    if (EPISODES / safe_slug(name)).exists():
        raise ValueError("Episode already exists; choose a new name.")
    folder = save_episode(name, data)
    return report([], "saved " + str(folder.relative_to(ROOT)))


def validate_saved(cfg, profile, name):
    folder = EPISODES / safe_slug(name)
    data = {**read_json(folder / "metadata.json"), **read_json(folder / "script.json")}
    meta = read_json(folder / "metadata.json")
    errors = episode_errors(data, cfg["cast"], profile["format"], cast_poses(cfg["cast"]),
                            list_backgrounds(cfg)) + metadata_errors(meta)
    code = report(errors, str(folder.relative_to(ROOT)))
    print_hook_notes(data, cfg)
    return code


def default_poses(cast):
    """{speaker: default pose} of every pose-swap character."""
    out = {}
    for who, c in cast.items():
        if isinstance(c.get("rig"), dict) and "pose_rig" in c["rig"]:
            out[who] = face_rig.load_rig(pose_rig_path(c["rig"]["pose_rig"]))["default_pose"]
    return out


def print_hook_notes(data, cfg):
    """The hook advice (docs/STORY-FIRST.md step 1). It changes no result: OK stays OK."""
    try:
        defaults = default_poses(cfg["cast"])
    except (OSError, ValueError, KeyError):
        defaults = {}
    for note in story.hook_notes(data, defaults):
        print("NOTE " + note)


def merge_metadata(name, meta_path):
    folder = EPISODES / safe_slug(name)
    target = folder / "metadata.json"
    current = read_json(target)
    update = read_json(Path(meta_path))
    errors = metadata_errors(update)
    if errors:
        return report(errors, "")
    merged = {**current, **update}
    errors = metadata_errors(merged)
    if errors:
        return report(errors, "")
    write_json(target, merged)
    return report([], "updated " + str(target.relative_to(ROOT)))


def shots(cfg, name):
    """Print the story, its shot list and the asset table, for approval before any art is made."""
    folder = EPISODES / safe_slug(name)
    meta, data = read_json(folder / "metadata.json"), read_json(folder / "script.json")
    if "shows" not in data:
        raise ValueError("No shot list in this episode yet (docs/STORY-FIRST.md).")
    errors = story.shows_errors(data, cfg["cast"])
    if errors:
        return report(errors, "")
    print(meta["title"])
    for n, line in enumerate(data["lines"], 1):
        shot = data["shows"][line[0]]
        print(f"{n}. {line[1]}: {line[2]}")
        print(f"   {shot['setting']}, {shot['weather']}, {shot['time']}; "
              + (", ".join(shot.get("objects", [])) or "no objects"))
    print("\nstatus   kind               item (lines)")
    library = story.for_frame(story.load_library(), load_profile(cfg)["frame"])
    for r in story.asset_table(data, cfg["cast"], library):
        print(f"{r['status']:8} {r['kind']:18} {r['item']} ({', '.join(map(str, r['lines']))})")
    print_hook_notes(data, cfg)
    return 0


def note_keyword(name, keyword):
    """Which bank entry an episode is for; it counts as used once the shots are approved."""
    write_json(EPISODES / safe_slug(name) / "keyword.json", {"keyword": keyword})


def approve(cfg, name):
    """The user's yes to the story and shot list: check them once more, then use up the bank keyword."""
    folder = EPISODES / safe_slug(name)
    data = read_json(folder / "script.json")
    if "shows" not in data:
        raise ValueError("No shot list in this episode yet (docs/STORY-FIRST.md).")
    note = folder / "keyword.json"
    keyword = read_json(note)["keyword"] if note.is_file() else None
    bank = keyword_bank.load() if keyword else []
    must = next((e["must_include"] for e in bank if e["keyword"] == keyword), [])
    errors = story.shows_errors(data, cfg["cast"]) + keyword_bank.lesson_errors(data["lines"], must)
    if errors:
        return report(errors, "")
    if keyword:
        keyword_bank.mark_used(keyword, name)
    record_approval(folder)
    return report([], "approved " + name + (f"; keyword {keyword!r} is now used" if keyword else ""))


def next_keyword(profile):
    library = story.for_frame(story.load_library(), profile["frame"])
    entry, skipped = keyword_bank.pick(keyword_bank.load(), library)
    for other, gone in skipped:
        print(f"skipped {other['keyword']} ({other['overall']}), missing: {', '.join(gone)}", file=sys.stderr)
    return entry


def ping(cfg):
    content, model = chat(cfg["llm"], [{"role": "user", "content": "Reply with the single word OK."}], max_tokens=20)
    print("Model answered:", model)
    print("Reply:", re.sub(r"<think>.*?</think>", "", content, flags=re.S).strip()[:200])
    return 0


def channel(profile, activate):
    print("Channel profile:", profile["id"], "| made for kids:", profile["made_for_kids"],
          "| category:", profile.get("category_id", "27"))
    if not activate:
        return 0
    if not profile["dir"] or not (profile["dir"] / "voice.md").is_file():
        raise ValueError("Put a voice.md next to the channel's profile.json first.")
    target_dir = Path.home() / ".claude" / "youtube"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / "voice.md"
    source = (profile["dir"] / "voice.md").read_text(encoding="utf-8")
    if target.exists() and target.read_text(encoding="utf-8") != source:
        shutil.copyfile(target, target_dir / "voice.md.bak")
        print("Previous voice.md kept as", target_dir / "voice.md.bak")
    target.write_text(source, encoding="utf-8")
    (target_dir / "ACTIVE_CHANNEL").write_text(profile["id"] + "\n", encoding="utf-8")
    print("Active for the YouTube skills:", target)
    return 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="settings file instead of studio.local.json (e.g. studio.cast2.local.json)")
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan", help="Ask the configured LLM for a validated script")
    p.add_argument("name")
    p.add_argument("topic", nargs="?", help="leave out to take the next one from the keyword bank")
    p.add_argument("--retries", type=int, default=2)
    p.add_argument("--keyword", help="the keyword bank entry a typed topic is for")
    p = sub.add_parser("import", help="Validate a draft JSON written elsewhere and save it as an episode")
    p.add_argument("name")
    p.add_argument("draft")
    p.add_argument("--keyword", help="the keyword bank entry this draft was written for")
    sub.add_parser("topic", help="Print the next topic from the keyword bank")
    p = sub.add_parser("approve", help="Record your approval of an episode's story and shots (render needs it)")
    p.add_argument("name")
    p = sub.add_parser("validate", help="Check a saved episode's script and metadata")
    p.add_argument("name")
    p = sub.add_parser("meta", help="Validate title, description, tags and thumbnail plan and merge them")
    p.add_argument("name")
    p.add_argument("metadata")
    p = sub.add_parser("render")
    p.add_argument("name")
    p = sub.add_parser("qc", help="Voice and render the episode again, keep what did not change, run the checks")
    p.add_argument("name")
    p.add_argument("--no-prepare", action="store_true", help="use the episode's props.json as it is")
    p = sub.add_parser("qc-mark", help="Record a check made by eye")
    p.add_argument("name")
    p.add_argument("line", help="one line id (or segment id)")
    p.add_argument("check", help="one RENDER-CHECK id")
    p.add_argument("status", choices=["pass", "fail"])
    p.add_argument("--frames", required=True, help="the frames looked at, such as 431,450,498-506")
    p.add_argument("--note", required=True, help="what they show")
    p = sub.add_parser("gate", help="Say whether the checked video passed; lists what is open")
    p.add_argument("name")
    p = sub.add_parser("approve-video", help="Your approval of the finished video (needs a passing gate)")
    p.add_argument("name")
    p.add_argument("--watched", action="store_true", help="you watched all of it with sound")
    p = sub.add_parser("phone", help="Make a copy under 9.5 MB of a video that passed the gate")
    p.add_argument("name")
    p = sub.add_parser("thumbnail", help="Make out/studio-<name>-thumbnail.jpg from a rendered episode's art")
    p.add_argument("name")
    p.add_argument("--words", help="1 to 3 words; default: the planned thumbnail text, else the title")
    p.add_argument("--options", type=int, default=1, help="1 to 3 different pictures, plus one side-by-side image")
    p = sub.add_parser("recast", help="Copy an episode with every line given to one character")
    p.add_argument("source")
    p.add_argument("name")
    p.add_argument("speaker")
    p.add_argument("--cycle-poses", action="store_true", help="give line 1, 2, 3 ... the rig's poses in turn")
    p = sub.add_parser("shots", help="Show an episode's story, shot list and asset table (reuse/variant/new)")
    p.add_argument("name")
    sub.add_parser("ping", help="Send one tiny request to the configured LLM endpoint")
    p = sub.add_parser("channel", help="Show the channel profile; --activate copies its voice.md for the skills")
    p.add_argument("--activate", action="store_true")
    args = parser.parse_args()
    try:
        cfg = load_config(args.config)
        profile = load_profile(cfg)
        if args.command == "plan":
            if not 0 <= args.retries <= 5:
                raise ValueError("--retries must be 0 to 5.")
            if (EPISODES / safe_slug(args.name)).exists():
                raise ValueError("Episode already exists.")
            if args.keyword:
                entry = keyword_bank.find(keyword_bank.load(), args.keyword)
                keyword_bank.check_art([entry], story.for_frame(story.load_library(), profile["frame"]))
            else:
                entry = next_keyword(profile) if args.topic is None else None
            topic = args.topic if args.topic is not None else keyword_bank.topic(entry)
            must = entry["must_include"] if entry else []
            folder = save_episode(args.name, plan(cfg, topic, profile, args.retries, must=must))
            if entry:
                note_keyword(args.name, entry["keyword"])
            print("Review script and metadata before rendering:", folder)
        elif args.command == "import":
            must = []
            if args.keyword:  # refuse before anything is saved
                must = keyword_bank.find(keyword_bank.load(), args.keyword)["must_include"]
            code = import_draft(cfg, profile, args.name, args.draft, must)
            if args.keyword and code == 0:
                note_keyword(args.name, args.keyword)
            return code
        elif args.command == "approve":
            return approve(cfg, args.name)
        elif args.command == "topic":
            print(keyword_bank.topic(next_keyword(profile)))
        elif args.command == "validate":
            return validate_saved(cfg, profile, args.name)
        elif args.command == "meta":
            return merge_metadata(args.name, args.metadata)
        elif args.command == "thumbnail":
            slug = safe_slug(args.name)
            for path in thumbnail.make(EPISODES / slug, ROOT / "out", args.name, args.words, args.options):
                print("Thumbnail:", path)
        elif args.command == "shots":
            return shots(cfg, args.name)
        elif args.command == "ping":
            return ping(cfg)
        elif args.command == "channel":
            return channel(profile, args.activate)
        elif args.command == "recast":
            return recast(cfg, args.source, args.name, args.speaker, args.cycle_poses)
        elif args.command == "qc":
            slug = safe_slug(args.name)
            run_qc(slug, EPISODES / slug / "props.json" if args.no_prepare else prepare(cfg, args.name))
        elif args.command == "qc-mark":
            report_ = qc.mark_one(EPISODES / safe_slug(args.name), args.line, args.check, args.status, args.frames, args.note)
            print(f"Recorded. {len(qc.open_items(report_))} item(s) still open.")
        elif args.command == "gate":
            print("PASS:", qc.gate(EPISODES / safe_slug(args.name)))
        elif args.command == "approve-video":
            print("Approved:", qc.approve_video(EPISODES / safe_slug(args.name), args.watched))
        elif args.command == "phone":
            slug = safe_slug(args.name)
            print("Phone copy:", qc.phone_copy(EPISODES / slug, ROOT / "out" / "upload" / f"{slug}-phone.mp4"))
        else:
            render(cfg, args.name)
    except (ValueError, KeyError, TypeError, OSError, urllib.error.URLError, subprocess.CalledProcessError) as e:
        print("Studio stopped:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
