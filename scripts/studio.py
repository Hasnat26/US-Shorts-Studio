"""Standalone episode planner and local renderer. No Claude account required."""
import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "studio.local.json"
EPISODES = ROOT / "src/private/episodes"
SLUG = re.compile(r"[a-z0-9][a-z0-9-]{0,47}\Z")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def safe_slug(slug):
    if not SLUG.fullmatch(slug):
        raise ValueError("Name must be 1–48 lowercase letters, digits or hyphens.")
    return "studio-" + slug


def load_config():
    cfg = read_json(CONFIG)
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
    return cfg


def validate_episode(data, cast):
    if not isinstance(data, dict):
        raise ValueError("Expected an episode object.")
    title, desc, lines = data.get("title"), data.get("description"), data.get("lines")
    if not isinstance(title, str) or not 1 <= len(title.strip()) <= 100:
        raise ValueError("Title must be 1–100 characters.")
    if not isinstance(desc, str) or len(desc) > 5000:
        raise ValueError("Description must be a string up to 5000 characters.")
    if not isinstance(lines, list) or not 1 <= len(lines) <= 16:
        raise ValueError("Expected 1–16 lines.")
    seen = set()
    for line in lines:
        if not isinstance(line, list) or len(line) != 5:
            raise ValueError("Each line must be [id, speaker, text, caption, pause_seconds].")
        ident, speaker, text, caption, pause = line
        if not isinstance(ident, str) or not SLUG.fullmatch(ident) or ident in seen:
            raise ValueError("Line IDs must be unique slugs.")
        seen.add(ident)
        if speaker not in cast:
            raise ValueError("Unknown speaker.")
        if not isinstance(text, str) or not 1 <= len(text.strip()) <= 180:
            raise ValueError("Spoken lines must be 1–180 characters.")
        if not isinstance(caption, str) or not 1 <= len(caption.strip()) <= 45:
            raise ValueError("Captions must be 1–45 characters.")
        if type(pause) not in (int, float) or not 0 <= pause <= 3:
            raise ValueError("Pause must be 0–3 seconds.")
    return data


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


def plan(cfg, topic):
    llm = cfg["llm"]
    url = endpoint(llm)
    model = llm.get("model", "")
    if not model or model == "REPLACE_WITH_LOCAL_MODEL":
        raise ValueError("Set your model name in studio.local.json.")
    prompt = (
        "Create an original gentle educational English story for ages 3–6. "
        "Teach one accurate concept, with a clear beginning and end. "
        "Do not copy existing stories, brands or songs. Return only JSON with keys "
        "title, description, lines. lines is an array of [id, speaker, spoken text, caption, pause_seconds]. "
        "Use 3–8 short lines, unique lowercase slug IDs, captions under 45 characters, "
        "pauses 0–2 seconds. Allowed speaker IDs: " + ", ".join(cfg["cast"]) + "."
    )
    body = json.dumps({"model": model, "messages": [
        {"role": "system", "content": prompt}, {"role": "user", "content": topic}
    ], "temperature": 0.7, "max_tokens": 1400}).encode()
    headers = {"Content-Type": "application/json"}
    if os.environ.get("STUDIO_LLM_API_KEY"):
        headers["Authorization"] = "Bearer " + os.environ["STUDIO_LLM_API_KEY"]
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    with urllib.request.build_opener(NoRedirect).open(req, timeout=90) as response:
        raw = response.read(1_000_001)
    if len(raw) > 1_000_000:
        raise ValueError("LLM response too large.")
    content = json.loads(raw)["choices"][0]["message"]["content"].strip()
    if content.startswith("```") and content.endswith("```"):
        content = "\n".join(content.splitlines()[1:-1])
    return validate_episode(json.loads(content), cfg["cast"])


def save_episode(name, data):
    folder = EPISODES / safe_slug(name)
    folder.mkdir(parents=True, exist_ok=False)
    write_json(folder / "script.json", {"lines": data["lines"]})
    write_json(folder / "metadata.json", {"title": data["title"], "description": data["description"]})
    return folder


def run(args, env=None):
    subprocess.run(args, cwd=ROOT, env=env, check=True)


def render(cfg, name):
    slug = safe_slug(name)
    folder = EPISODES / slug
    data = read_json(folder / "script.json")
    meta = read_json(folder / "metadata.json")
    validate_episode({**meta, **data}, cfg["cast"])
    out = ROOT / "out" / (slug + ".mp4")
    if out.exists():
        raise ValueError("Output already exists; choose a new episode name or move the old output.")
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise ValueError("npm not found.")
    if cfg["background"] == "demo/bg.png" and not (ROOT / "public/demo/bg.png").exists():
        run([npm, "run", "art"])
    assets = [cfg["background"]] + [v["rig"]["file"] for v in cfg["cast"].values()]
    for asset in assets:
        p = (ROOT / "public" / asset).resolve()
        if not p.is_relative_to((ROOT / "public").resolve()) or not p.is_file():
            raise ValueError("Missing or invalid public asset: " + str(asset))
    voices = folder / "voices.json"
    write_json(voices, {k: {x: v[x] for x in ("voice", "speed", "pitch") if x in v}
                        for k, v in cfg["cast"].items()})
    env = {**os.environ, "STUDIO_VOICES_FILE": str(voices)}
    run([sys.executable, "scripts/make_episode_audio.py", str(folder)], env)
    timeline = read_json(folder / "timeline.json")
    props = {"timeline": timeline, "background": cfg["background"], "cast": {
        k: {x: v[x] for x in ("rig", "cx", "bottom", "width")} for k, v in cfg["cast"].items()
    }}
    props_path = folder / "props.json"
    write_json(props_path, props)
    out.parent.mkdir(exist_ok=True)
    run([npm, "run", "render:story", "--", str(out), "--props=" + str(props_path)])
    print("Rendered:", out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    p = sub.add_parser("plan")
    p.add_argument("name")
    p.add_argument("topic")
    p = sub.add_parser("render")
    p.add_argument("name")
    args = parser.parse_args()
    try:
        cfg = load_config()
        if args.command == "plan":
            if (EPISODES / safe_slug(args.name)).exists():
                raise ValueError("Episode already exists.")
            folder = save_episode(args.name, plan(cfg, args.topic))
            print("Review script and metadata before rendering:", folder)
        else:
            render(cfg, args.name)
    except (ValueError, KeyError, TypeError, OSError, urllib.error.URLError, subprocess.CalledProcessError) as e:
        print("Studio stopped:", e, file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
