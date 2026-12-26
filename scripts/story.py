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
WEATHER = ("clear", "cloudy", "rain", "storm")  # all but clear can be graded from a clear painting
TIMES = ("day", "night")
WEATHER_WORDS = {  # word in a line -> (shot key, values that show it)
    **dict.fromkeys(("storm", "stormy", "thunder", "lightning"), ("weather", ("storm",))),
    **dict.fromkeys(("rain", "rainy", "raining", "raindrop"), ("weather", ("rain", "storm"))),
    **dict.fromkeys(("cloud", "cloudy"), ("weather", ("cloudy", "rain", "storm"))),
    "sunny": ("weather", ("clear",)),
    **dict.fromkeys(("night", "moon", "star"), ("time", ("night",))),
}
# Things a line is likely to name; every library tag is added to these.
THINGS = ("apple", "ball", "balloon", "bee", "bird", "blanket", "boat", "bridge", "butterfly", "duck", "fish",
          "flower", "frog", "kite", "lantern", "leaf", "nest", "puddle", "rainbow", "tree", "umbrella")


def load_library(root=None):
    path = (root or ROOT) / LIBRARY
    lib = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    return {"backgrounds": lib.get("backgrounds", []), "props": lib.get("props", [])}


def words(text):
    """Lowercase words with a plural "s" dropped."""
    return {w[:-1] if len(w) > 3 and w.endswith("s") and not w.endswith("ss") else w
            for w in re.findall(r"[a-z]+", str(text).lower().replace("leaves", "leaf"))}


def shows_errors(data, cast, library=None):
    """Every problem with the shot list itself. Missing art is not an error here: see missing()."""
    library = library or load_library()
    shows = data.get("shows")
    if not isinstance(shows, dict):
        return ['shows must be an object: {line id: {"setting", "weather", "time", "objects"}}.']
    vocabulary = set(THINGS)
    for entry in library["backgrounds"] + library["props"]:
        vocabulary |= {w for tag in entry.get("objects", []) if " " not in tag for w in words(tag)}
    vocabulary -= words(" ".join(cast))
    errors, settings = [], []
    for n, line in enumerate(data.get("lines") or [], 1):
        if not isinstance(line, list) or len(line) < 3:
            continue  # reported by the script validator
        where, shot = f"line {n}", shows.get(line[0])
        if not isinstance(shot, dict):
            errors.append(f"{where}: no shot in shows for id {line[0]!r}.")
            continue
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
        said = words(line[2]) - words(" ".join(absent))
        for word in sorted(said & set(WEATHER_WORDS)):
            key, ok = WEATHER_WORDS[word]
            if shot[key] not in ok:
                errors.append(f"{where}: the text says {word!r} but its shot has {key} {shot[key]!r}; "
                              f"use {' or '.join(ok)} (change the shot, not the line).")
        for word in sorted((said & vocabulary) - words(" ".join(objects)) - set(WEATHER_WORDS)):
            errors.append(f"{where}: the text says {word!r} but its shot does not list it in objects.")
    if len(settings) > MAX_SETTINGS:
        errors.append(f"Use at most {MAX_SETTINGS} settings in one Short, not {len(settings)}: {', '.join(settings)}.")
    return errors


def background_for(shot, library):
    """(entry, status): the painting a shot uses and whether it is an exact match, a graded one, or missing."""
    here = [b for b in library["backgrounds"] if b.get("setting") == shot["setting"]]
    for b in here:
        if (b.get("weather"), b.get("time")) == (shot["weather"], shot["time"]):
            return b, "reuse"
    for when in (shot["time"], "day"):
        for b in here:
            if (b.get("weather"), b.get("time")) == ("clear", when):
                return b, "variant"
    return None, "new"


def prop_for(name, library):
    want = words(name)
    return next((p for p in library["props"] if any(words(t) == want for t in p.get("objects", []))), None)


def object_kind(name, shot, cast, library):
    """(kind, status) for one thing a shot names."""
    if name.lower() in cast:
        return "cast", "reuse"
    base = background_for(shot, library)[0]
    if base and any(words(t) == words(name) for t in base.get("objects", [])):
        return "background object", "reuse"
    return "prop", "reuse" if prop_for(name, library) else "new"


def asset_table(data, cast, library=None):
    """One row per thing to show: kind, item, status (reuse, variant or new) and the lines that need it."""
    library = library or load_library()
    rows = {}
    for n, line in enumerate(data["lines"], 1):
        shot = data["shows"][line[0]]
        name = f"{shot['setting']} {shot['weather']} {shot['time']}"
        found = [("background", name, background_for(shot, library)[1])]
        for thing in shot.get("objects", []):
            kind, status = object_kind(thing, shot, cast, library)
            found.append((kind, thing, status))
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
        props += [prop_for(o, library)["name"] for o in shot.get("objects", [])
                  if object_kind(o, shot, cast, library)[0] == "prop"]
    return list(dict.fromkeys(backgrounds)), list(dict.fromkeys(props))


def add_shots(timeline, shows, cast, library, staged):
    """Give every timeline line its painting, weather, time and props. staged = {library name: public path}."""
    for item in timeline["lines"]:
        shot = shows[item["id"]]
        item["bg"] = staged[background_for(shot, library)[0]["name"]]
        item["weather"], item["time"] = shot["weather"], shot["time"]
        item["props"], drawn = [], set()
        for thing in shot.get("objects", []):
            if object_kind(thing, shot, cast, library)[0] == "prop":
                p = prop_for(thing, library)
                if p["name"] in drawn:
                    continue
                drawn.add(p["name"])
                item["props"].append({"src": staged[p["name"]], "cx": p["cx"], "bottom": p["bottom"],
                                      "width": p["width"], "float": bool(p.get("float"))})
    return timeline
