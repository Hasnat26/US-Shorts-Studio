"""Story first: each line's shot list ("shows"), the asset library, and what still has to be made.

A script may carry "shows": {line id: {"setting", "weather", "time", "objects": [...], "absent": [...]}}.
assets/library.json lists the art: "backgrounds" (name, file, setting, weather, time, objects) and
"props" (name, file, objects, cx, bottom, width, float). See docs/STORY-FIRST.md.
"""
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parent.parent
LIBRARY = "assets/library.json"
MAX_SETTINGS = 3
MAX_ON_SCREEN = 4
WEATHER = ("clear", "cloudy", "rain", "storm")  # all but clear can be graded from a clear painting
TIMES = ("day", "night")
MOTIONS = ("glide-right",)  # how a prop may come in: from the upper right, moving left
WEATHER_WORDS = {  # word in a line -> (shot key, values that show it)
    **dict.fromkeys(("storm", "stormy", "thunder", "lightning"), ("weather", ("storm",))),
    **dict.fromkeys(("rain", "rainy", "raining", "raindrop"), ("weather", ("rain", "storm"))),
    **dict.fromkeys(("cloud", "cloudy"), ("weather", ("cloudy", "rain", "storm"))),
    "sunny": ("weather", ("clear",)),
    **dict.fromkeys(("night", "moon", "star"), ("time", ("night",))),
}
# Said by a shot's time and weather fields, never an object: judged by the last word, so "night lamp" is fine.
SKY_WORDS = {"sky", "day", "daytime", "night", "nighttime", "morning", "afternoon", "evening"}
# The cast's own body parts are on screen with them and are never separate art. An ID not listed has them all.
PARTS = {"hand", "finger", "paw", "wing", "feet", "foot", "tooth", "teeth"}
PAWED, WINGED = PARTS - {"wing"}, {"wing", "feet", "foot"}
CAST_PARTS = {**dict.fromkeys(("pip", "bruno", "tito"), PAWED),
              **dict.fromkeys(("mimi", "ducky", "owl", "grandma-owl"), WINGED)}
# A general word is shown by any such thing listed in the shot.
GENERAL = {"food", "snack", "treat"}
FOODS = {"apple", "berry", "strawberry", "carrot", "cabbage", "vegetable", "fruit", "bread", "banana"}
NOT_EDIBLE = {"flower", "seed", "bag", "leaf"}
# Things a line is likely to name; every library tag is added to these.
THINGS = ("apple", "ball", "balloon", "bee", "bird", "blanket", "boat", "bridge", "butterfly", "duck", "fish",
          "flower", "frog", "kite", "lantern", "leaf", "nest", "puddle", "rainbow", "tree", "umbrella")


# Things that belong in a room. A library setting marked "place": "outdoor" may not hold them.
INDOOR = {"bed", "crib", "pillow", "blanket", "mattress", "sofa", "couch", "lamp", "nightlight", "rug", "carpet",
          "curtain", "television", "bathtub", "sink", "toilet", "fridge", "stove", "wardrobe", "bookshelf", "stuffed",
          "teddy"}
OUTDOOR_BEDS = ({"flower", "bed"}, {"garden", "bed"}, {"river", "bed"})


def load_library(root=None):
    path = (root or ROOT) / LIBRARY
    lib = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return {"backgrounds": lib.get("backgrounds", []), "props": one_size(lib.get("props", []))}


def one_size(props):
    """A picture's size is written once: a second place for the same picture leaves "width" out."""
    widths = {}
    for p in props:
        if "width" in p and widths.setdefault(p["file"], p["width"]) != p["width"]:
            raise ValueError(f"{p['name']}: {p['file']} already has width {widths[p['file']]}; write it once.")
    return [p if "width" in p else {**p, "width": widths[p["file"]]} for p in props]


def for_frame(library, frame):
    """The library as one frame size sees it. For 16x9 a painting draws its "wide" file and a prop takes its
    "wide" position; a painting or prop without one counts as new art."""
    if frame != "16x9":
        return library
    backgrounds = [{**{k: v for k, v in b.items() if k != "file"}, **({"file": b["wide"]} if "wide" in b else {})}
                   for b in library["backgrounds"]]  # kept without a file: its painted objects are still known
    props = [{**p, **p["wide"]} for p in library["props"] if "wide" in p]
    for p in props:
        if "flying_width" in p and "flying_width" not in p["wide"]:  # keep it in proportion to the new width
            was = next(x for x in library["props"] if x["name"] == p["name"])
            p["flying_width"] = round(p["flying_width"] * p["width"] / was["width"])
    return {"backgrounds": backgrounds, "props": props}


def singular(word):
    if len(word) > 4 and word.endswith("ies"):
        return word[:-3] + "y"
    if len(word) > 3 and word.endswith("ie"):  # so cookie matches cookies
        return word[:-2] + "y"
    if len(word) > 4 and word.endswith(("ches", "shes", "sses", "xes")):
        return word[:-2]
    return word[:-1] if len(word) > 3 and word.endswith("s") and not word.endswith("ss") else word


def tokens(text):
    """Lowercase words in order, plurals made singular."""
    return [singular(w) for w in re.findall(r"[a-z]+", str(text).lower().replace("leaves", "leaf"))]


def words(text):
    return set(tokens(text))


def body_part(name):
    """The body part a name ends in ("tiny paws" -> "paw"), or None."""
    last = tokens(name)[-1:]
    return last[0] if last and last[0] in PARTS else None


def has_part(part, shot, cast):
    return any(part in CAST_PARTS.get(who, PARTS) for who in shot.get("on") or cast)


def general_food(name, shot):
    """A word such as "food" in a shot that already lists something to eat."""
    return tokens(name)[-1:] != [] and tokens(name)[-1] in GENERAL and any(
        words(o) & FOODS and not words(o) & NOT_EDIBLE for o in shot.get("objects", []))


def outdoor_settings(library):
    return {b.get("setting") for b in library["backgrounds"] if b.get("place") == "outdoor"}


def _whole_word(word):
    """The word on its own, not inside another word ("see" is not in "seed", "bee" is not in "bee's")."""
    return re.compile(rf"(?<![\w'’]){re.escape(word)}(?![\w'’])", re.I)


def mark_stress(text, stress):
    """misaki's stress markup, [word](+2). It lifts a weak word; a word already stressed sounds the same."""
    for word in dict.fromkeys(w.lower() for w in stress):
        text = _whole_word(word).sub(lambda m: f"[{m[0]}](+2)", text)
    return text


def say_errors(say, text):
    """Voice direction for one line: {"speed": 0.8 to 1.2, "stress": [words of the line]}."""
    if not isinstance(say, dict) or set(say) - {"speed", "stress"}:
        return ['say is {"speed": number, "stress": [words]}.']
    errors = []
    speed, stress = say.get("speed", 1.0), say.get("stress", [])
    if type(speed) not in (int, float) or not 0.8 <= speed <= 1.2:
        errors.append("say speed is a number from 0.8 to 1.2.")
    if not isinstance(stress, list) or not all(
            isinstance(w, str) and re.fullmatch(r"\w+(?:['’]\w+)*", w) and _whole_word(w).search(str(text))
            for w in stress):
        errors.append("say stress is a list of single words from the line's spoken text.")
    return errors


def shows_errors(data, cast, library=None):
    """Every problem with the shot list itself. Missing art is not an error here: see missing()."""
    library = library or load_library()
    shows = data.get("shows")
    if not isinstance(shows, dict):
        return ['shows must be an object: {line id: {"setting", "weather", "time", "objects"}}.']
    vocabulary, phrases = set(THINGS), {}  # phrases: {words in order: a library name of several words}
    for entry in library["backgrounds"] + library["props"]:
        for tag in entry.get("objects", []):
            parts = tokens(tag)
            if len(parts) == 1:
                vocabulary.add(parts[0])
            elif parts:
                phrases[tuple(parts)] = tag
    vocabulary -= words(" ".join(cast))
    outdoor = outdoor_settings(library)
    errors, settings = [], []
    for n, line in enumerate(data.get("lines") or [], 1):
        if not isinstance(line, list) or len(line) < 3:
            continue  # reported by the script validator
        where, shot = f"line {n}", shows.get(line[0])
        if not isinstance(shot, dict):
            errors.append(f"{where}: no shot in shows for id {line[0]!r}.")
            continue
        if "say" in shot:
            errors += [f"{where}: {e}" for e in say_errors(shot["say"], line[2])]
        if "listen" in shot and shot["listen"] != "still":
            errors.append(f'{where}: listen is "still" (no nods on this line), or left out.')
        if "move" in shot and shot["move"] != "plain":
            errors.append(f'{where}: move is "plain" (no wind-up or settle on this line), or left out.')
        setting, objects, absent = shot.get("setting"), shot.get("objects", []), shot.get("absent", [])
        if not isinstance(setting, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,47}", setting):
            errors.append(f"{where}: setting must be a lowercase name such as riverbank.")
            continue
        if setting not in settings:
            settings.append(setting)
        if shot.get("weather") not in WEATHER or shot.get("time") not in TIMES:
            errors.append(f"{where}: weather is one of {', '.join(WEATHER)} and time one of {', '.join(TIMES)}.")
            continue
        if not all(isinstance(x, list) and all(isinstance(o, str) and o.strip() for o in x) for x in (objects, absent)):
            errors.append(f"{where}: objects and absent are lists of names.")
            continue
        enter = shot.get("enter", {})
        if not isinstance(enter, dict) or any(k not in objects or v not in MOTIONS for k, v in enter.items()):
            errors.append(f"{where}: enter is {{one of the shot's objects: {' or '.join(MOTIONS)}}}.")
        rest = shot.get("rest", {})
        if not isinstance(rest, dict) or any(k not in cast or not isinstance(v, str) for k, v in rest.items()):
            errors.append(f"{where}: rest is {{cast member: pose it shows while another speaks}}.")
        start = shot.get("from", {})
        if not isinstance(start, dict) or any(
                k not in objects or not (isinstance(v, list) and len(v) == 2 and all(type(n) in (int, float) for n in v))
                for k, v in start.items()):
            errors.append(f"{where}: from is {{one of the shot's objects: [cx, bottom] it is handed over from}}.")
        on = shot.get("on")
        if on is not None:
            if not isinstance(on, list) or not 1 <= len(on) <= MAX_ON_SCREEN or any(o not in cast for o in on):
                errors.append(f"{where}: on is a list of 1 to {MAX_ON_SCREEN} of: {', '.join(cast)}.")
            elif line[1] not in on:
                errors.append(f"{where}: {line[1]} speaks but is not in on.")
        named = {s.get("setting") for s in shows.values() if isinstance(s, dict)} | {
            b.get("setting") for b in library["backgrounds"]}
        for thing in objects:
            if tokens(thing)[-1:] and (tokens(thing)[-1] in SKY_WORDS
                                       or tokens(thing) in [tokens(s) for s in named if isinstance(s, str)]):
                errors.append(f"{where}: take {thing!r} out of objects; the setting, time and weather fields say it.")
        for thing in objects:
            part = body_part(thing)
            if part and not prop_for(thing, library) and not has_part(part, shot, cast):
                errors.append(f"{where}: {thing!r} is a body part nobody on screen has; take it out of objects.")
        if setting in outdoor:
            for thing in objects:
                if words(thing) & INDOOR and words(thing) not in OUTDOOR_BEDS and "picnic" not in words(thing):
                    errors.append(f"{where}: {thing!r} is an indoor thing and {setting} is outdoor; "
                                  "use an indoor setting or change the story.")
        said = words(line[2]) - words(" ".join(absent))
        for word in sorted(said & set(WEATHER_WORDS)):
            key, ok = WEATHER_WORDS[word]
            if shot[key] not in ok:
                errors.append(f"{where}: the text says {word!r} but its shot has {key} {shot[key]!r}; "
                              f"use {' or '.join(ok)} (change the shot, not the line).")
        for word in sorted((said & vocabulary) - words(" ".join(objects)) - set(WEATHER_WORDS)):
            errors.append(f"{where}: the text says {word!r} but its shot does not list it in objects.")
        spoken = tokens(line[2])
        for parts, tag in phrases.items():
            in_text = any(tuple(spoken[i:i + len(parts)]) == parts for i in range(len(spoken)))
            if in_text and set(parts) <= said and not any(set(parts) <= words(o) for o in objects):
                errors.append(f"{where}: the text says {tag!r} but its shot does not list it in objects.")
        errors += mention_errors(where, line, shot, cast, words(" ".join(absent)))
    if len(settings) > MAX_SETTINGS:
        errors.append(f"Use at most {MAX_SETTINGS} settings in one Short, not {len(settings)}: {', '.join(settings)}.")
    return errors


def mention_errors(where, line, shot, cast, absent):
    """Every visible thing the planner says the line names must be said by the line and be in its shot."""
    mentions = shot.get("mentions", [])
    if not isinstance(mentions, list) or not all(isinstance(m, str) and m.strip() for m in mentions):
        return [f"{where}: mentions is a list of names."]
    errors, spoken = [], words(line[2])
    on_screen = words(" ".join(shot.get("on") or cast))
    for mention in mentions:
        want = words(mention)
        if not want <= spoken:
            errors.append(f"{where}: mentions has {mention!r} but the line does not say it.")
            continue
        part = body_part(mention)
        if (part and has_part(part, shot, cast)) or general_food(mention, shot):
            continue
        want -= absent | set(WEATHER_WORDS) | SKY_WORDS  # the shot's weather and time fields say these
        # a shorter name shows it only if it names the same thing: "apple" for "red apple", not "flower" for "flower pot"
        head = [w for w in tokens(mention) if w in want][-1:]
        shown = any(want <= words(o) or (words(o) <= want and tokens(o)[-1:] == head)
                    for o in shot.get("objects", []))
        if want and not shown and not want <= on_screen and not want <= words(shot["setting"]):
            errors.append(f"{where}: the line mentions {mention!r} but its shot does not show it; "
                          "add it to objects (change the shot, not the line).")
    return errors


def background_for(shot, library):
    """(entry, status): the painting a shot uses and whether it is an exact match, a graded one, or missing."""
    here = [b for b in library["backgrounds"] if b.get("setting") == shot["setting"]]
    for b in here:
        if (b.get("weather"), b.get("time")) == (shot["weather"], shot["time"]):
            return b, "reuse" if "file" in b else "new"
    here = [b for b in here if "file" in b] or here
    for when in (shot["time"], "day"):
        for b in here:
            if (b.get("weather"), b.get("time")) == ("clear", when):
                return b, "variant" if "file" in b else "new"
    return None, "new"


def prop_for(name, library):
    want = words(name)
    return next((p for p in library["props"] if any(words(t) == want for t in p.get("objects", []))), None)


def object_kind(name, shot, cast, library):
    """(kind, status) for one thing a shot names."""
    if name.lower() in cast:
        return "cast", "reuse"
    if body_part(name) and not prop_for(name, library):
        return "body part", "reuse"  # never new art; shows_errors rejects one nobody on screen has
    if general_food(name, shot):
        return "general word", "reuse"
    base = background_for(shot, library)[0]
    if base and any(words(t) == words(name) for t in base.get("objects", [])):
        return "background object", "reuse"
    return "prop", "reuse" if prop_for(name, library) else "new"


def held_by_line(data, cast):
    """{line id: objects painted into the pose of someone on screen}. The pose rules are Story.tsx's."""
    rigs = {}
    for name, c in cast.items():
        rig = c.get("rig") if isinstance(c, dict) else None
        if isinstance(rig, dict) and "pose_rig" in rig:
            try:
                rigs[name] = json.loads((ROOT / rig["pose_rig"]).read_text(encoding="utf-8-sig"))
            except (OSError, ValueError):  # render and validate report a broken rig
                pass
    out, last = {}, {}
    for line in data["lines"]:
        speaker = line[1]
        last[speaker] = line[5] if len(line) > 5 and line[5] else None
        held = out[line[0]] = set()
        for who in data["shows"][line[0]].get("on") or list(cast):
            if who not in rigs:
                continue
            rest = None if who == speaker else data["shows"][line[0]].get("rest", {}).get(who)
            idle = who != speaker and cast[who].get("idle_default")
            pose = rest or (None if idle else last.get(who)) or rigs[who]["default_pose"]
            held.add(rigs[who]["poses"].get(pose, {}).get("holds"))
        held.discard(None)
    return out


def asset_table(data, cast, library=None):
    """One row per thing to show: kind, item, status (reuse, variant or new) and the lines that need it."""
    library = library or load_library()
    rows = {}
    held = held_by_line(data, cast)
    for n, line in enumerate(data["lines"], 1):
        shot = data["shows"][line[0]]
        name = f"{shot['setting']} {shot['weather']} {shot['time']}"
        found = [("background", name, background_for(shot, library)[1])]
        for thing in shot.get("objects", []):
            kind, status = object_kind(thing, shot, cast, library)
            if thing in held[line[0]]:
                kind, status = "held in paw", "reuse"
            found.append((kind, thing, status))
            if thing in shot.get("enter", {}):
                p = prop_for(thing, library)
                found.append(("prop", f"{thing} flying", "reuse" if p and p.get("flying") else "new"))
        for kind, item, status in found:
            row = rows.setdefault((kind, item, status), {"kind": kind, "item": item, "status": status, "lines": []})
            if n not in row["lines"]:
                row["lines"].append(n)
    return list(rows.values())


def missing(data, cast, library=None):
    return [f"{r['kind']} {r['item']!r} (line {', '.join(map(str, r['lines']))})"
            for r in asset_table(data, cast, library) if r["status"] == "new"]


def art_names(shows, cast, library):
    """The library entries this episode draws: background names, then prop names."""
    backgrounds, props = [], []
    for shot in shows.values():
        backgrounds.append(background_for(shot, library)[0]["name"])
        found = [prop_for(o, library) for o in shot.get("objects", [])
                 if object_kind(o, shot, cast, library)[0] == "prop"]
        props += [p["name"] for p in found if p]  # none: a held thing with no art of its own in this frame
    return list(dict.fromkeys(backgrounds)), list(dict.fromkeys(props))


def add_shots(timeline, shows, cast, library, staged):
    """Give every timeline line its painting, weather, time and props. staged = {library name: public path}."""
    for item in timeline["lines"]:
        shot = shows[item["id"]]
        item["bg"] = staged[background_for(shot, library)[0]["name"]]
        item["weather"], item["time"] = shot["weather"], shot["time"]
        if "on" in shot:
            item["on"] = shot["on"]
        if "listen" in shot:
            item["listen"] = shot["listen"]
        if "move" in shot:
            item["move"] = shot["move"]
        if "rest" in shot:
            item["rest"] = shot["rest"]
        item["props"], drawn = [], set()
        for thing in shot.get("objects", []):
            if object_kind(thing, shot, cast, library)[0] == "prop":
                p = prop_for(thing, library)
                if not p or p["name"] in drawn:
                    continue
                drawn.add(p["name"])
                prop = {"src": staged[p["name"]], "cx": p["cx"], "bottom": p["bottom"],
                        "width": p["width"], "float": bool(p.get("float")), "objects": p["objects"]}
                if p.get("shadow") is False:  # a thing in the sky, such as a rainbow, casts none
                    prop["shadow"] = False
                if thing in shot.get("from", {}):
                    prop["from"] = dict(zip(("cx", "bottom"), shot["from"][thing]))
                    if p.get("bend"):  # pixels the hand-over swings sideways, negative is left
                        prop["bend"] = p["bend"]
                if thing in shot.get("enter", {}):
                    prop.update(enter=shot["enter"][thing], flying=staged[p["name"] + ":flying"],
                                flyingWidth=p.get("flying_width", p["width"]))
                item["props"].append(prop)
    return timeline


def _noise(n, seed, smooth):
    """Seeded noise, low-passed by moving averages, scaled to a peak of 1."""
    import numpy as np
    x = np.random.default_rng(seed).standard_normal(n)
    for k in smooth:
        x = np.convolve(x, np.ones(k) / k, mode="same")
    return x / (np.abs(x).max() + 1e-9)


def weather_track(lines, length, fps, rate):
    """Rain under the wet lines and one distant rumble as each storm starts, for ages 3 to 6: quiet on
    purpose (narration peaks near 0.7). Generated here, so no recording and no third-party licence.
    lines: timeline lines with "from" (frames) and "weather"."""
    import numpy as np
    track = np.zeros(length, dtype=np.float32)
    spells = []  # [start, end] in samples of each run of wet lines, pauses included
    last = "clear"
    for line in lines:
        at, weather = min(length, int(line["from"] / fps * rate)), line.get("weather", "clear")
        wet = weather in ("rain", "storm")
        if wet and last not in ("rain", "storm"):
            spells.append([at, length])
        elif not wet and last in ("rain", "storm"):
            spells[-1][1] = at
        if weather == "storm" and last != "storm":
            n = min(int(2.8 * rate), length - at)
            t = np.linspace(0, 1, n)
            swell = np.minimum(1, t / 0.2) * np.exp(-2.5 * t) * (1 - t)
            rumble = _noise(n, 3, (60, 30)) * swell  # kept above ~100 Hz enough for a phone speaker
            track[at:at + n] += (0.14 * rumble / (np.abs(rumble).max() + 1e-9)).astype(np.float32)
        last = weather
    for start, end in spells:
        n = end - start
        fade = np.minimum(1, np.minimum(np.arange(n), np.arange(n)[::-1]) / (0.5 * rate))
        track[start:end] += (0.04 * _noise(n, 7, (6, 3)) * fade).astype(np.float32)
    return track


def mix_weather(wav, lines, fps):
    """Add the weather sounds to the narration file; a dry episode leaves it untouched."""
    if not any(line.get("weather") in ("rain", "storm") for line in lines):
        return
    import numpy as np
    import soundfile as sf
    voice, rate = sf.read(wav, dtype="float32")
    sf.write(wav, np.clip(voice + weather_track(lines, len(voice), fps, rate), -1, 1), rate)


HOOK_WORDS = 8  # about 3 seconds of Kokoro speech


def hook_notes(data, defaults=None):
    """Advice on the first line, the hook (STORY-FIRST step 1): short, a question or an exclamation, and
    something to see. Advice only: it never stops validate, approve or render.
    defaults: {speaker: default pose}, so a line that only names the default pose is no action."""
    lines = data.get("lines") or []
    if not lines:
        return []
    line = lines[0]
    lid, who, text = line[0], line[1], str(line[2])
    out = []
    n = len(re.findall(r"[A-Za-z0-9']+", text))
    if n > HOOK_WORDS:
        out.append(f"hook: the first line has {n} words; at most {HOOK_WORDS} keep it under about 3 seconds.")
    if not re.search(r"[?!][\"'\u201d\u2019)*]*\s*$", text):
        out.append("hook: the first line is neither a question nor an exclamation.")
    shot = (data.get("shows") or {}).get(lid, {})
    pose = line[5] if len(line) > 5 and line[5] else None
    acts = pose is not None and pose != (defaults or {}).get(who)
    if not (shot.get("objects") or shot.get("enter") or acts):
        out.append("hook: nothing happens or appears in the first line: no object, no glide and no pose.")
    return out
