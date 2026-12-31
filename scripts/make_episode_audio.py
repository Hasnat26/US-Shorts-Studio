"""Voice a scene with Kokoro-82M (local, CPU) and write its timeline.

Reads  <scene_dir>/script.json   {"lines": [[id, speaker, text, caption, pause_s], ...]}
         shows[id].say = {"speed", "stress"} directs one line's voice (docs/STORY-FIRST.md).
         speaker = a key of voices.VOICES, or "sfx:thunder" (procedural, no caption).
         caption only marks key words in *stars* and may be ""; the video shows the spoken text.
Writes public/<name>/narration.wav and <scene_dir>/timeline.json  (<name> = the folder name of scene_dir)
Voices: scripts/private/voices.py if it exists (your own cast), otherwise scripts/voices_example.py.

Run: .venv-voice\\Scripts\\python scripts\\make_episode_audio.py src/demo
"""
import hashlib
import json
import os
import sys
from pathlib import Path

import numpy as np
import soundfile as sf

import story

ROOT = Path(__file__).resolve().parent.parent
synth_timed = None  # a voice table may also give Kokoro's word timing (plan item 3.1)
if os.environ.get("STUDIO_VOICES_FILE"):
    sys.path.insert(0, str(ROOT / "scripts"))
    from studio_voices import RATE, synth, synth_timed  # noqa: E402
elif (ROOT / "scripts" / "private" / "voices.py").exists():
    sys.path.insert(0, str(ROOT / "scripts" / "private"))
    from voices import RATE, synth  # noqa: E402
else:
    sys.path.insert(0, str(ROOT / "scripts"))
    from voices_example import RATE, synth  # noqa: E402

FPS = 30
START_S = 0.12   # hook: first word inside the first 2 s
TAIL_S = 1.3


def envelope(audio: np.ndarray) -> list:
    """Mouth-opening value per video frame, 0..1."""
    hop = RATE // FPS
    n = int(np.ceil(len(audio) / hop))
    rms = np.array([np.sqrt(np.mean(audio[i * hop:(i + 1) * hop] ** 2) + 1e-12) for i in range(n)])
    v = np.clip((rms - 0.015) / (np.percentile(rms, 95) - 0.015 + 1e-9), 0, 1)
    v = np.convolve(v, [0.25, 0.5, 0.25], mode="same")
    return [round(float(x), 2) for x in v]


def thunder(seconds: float = 2.2, seed: int = 3) -> np.ndarray:
    """Soft, low, original rumble: brown noise, low-passed, swelling then fading. Quiet on purpose."""
    rng = np.random.default_rng(seed)
    n = int(seconds * RATE)
    x = np.cumsum(rng.standard_normal(n)).astype(np.float64)
    x -= np.convolve(x, np.ones(4000) / 4000, mode="same")          # remove drift
    for k in (60, 30):                                                # low-pass (moving averages)
        x = np.convolve(x, np.ones(k) / k, mode="same")
    t = np.linspace(0, 1, n)
    env = np.minimum(1, t / 0.12) * np.exp(-3.2 * t) * (1 + 0.35 * np.sin(t * 2 * np.pi * 3.1))
    x = x * env
    return (x / (np.abs(x).max() + 1e-9) * 0.45).astype(np.float32)


def render(text: str, who: str, say=None):
    """(audio, phones): phones are [[start_s, end_s, phonemes], ...] from the clip's start, or []."""
    if who == "sfx:thunder":
        return thunder(), []
    if say:  # shows[<id>]["say"]: this line's own speed and stressed words
        if synth_timed is None:
            raise SystemExit("A line has \"say\": voice it through scripts/studio.py.")
        a, phones = synth_timed(who, story.mark_stress(text, say.get("stress", [])), say.get("speed", 1.0))
    elif synth_timed is not None:
        a, phones = synth_timed(who, text)
    else:
        a, phones = synth(who, text), []
    start, end = trim_bounds(a)
    return a[start:end], clip_phones(phones, start / RATE, (end - start) / RATE)


def kept(folder, text: str, who: str, say=None):
    """render(), once per line: Kokoro does not give the same clip twice, and a new clip would move every
    frame after it. The clip is kept while the words, the direction and the voice stay the same.
    Delete the folder to voice everything again (for example after changing the voice code)."""
    settings = os.environ.get("STUDIO_VOICES_FILE")
    voice = json.loads(Path(settings).read_text(encoding="utf-8")).get(who) if settings else None
    key = hashlib.sha1(json.dumps([text, who, say, voice], sort_keys=True).encode()).hexdigest()
    clip = Path(folder) / f"{key}.npz"
    if clip.is_file():
        with np.load(clip) as saved:
            return saved["audio"], json.loads(str(saved["phones"]))
    a, phones = render(text, who, say)
    clip.parent.mkdir(parents=True, exist_ok=True)
    np.savez(clip, audio=a, phones=json.dumps(phones))
    return a, phones


def trim_bounds(a: np.ndarray, margin_s: float = 0.06):
    """Where the line's sound starts and ends, keeping a short margin: the silence Kokoro leaves is cut."""
    loud = np.flatnonzero(np.abs(a) > 0.03)
    if loud.size == 0:
        return 0, len(a)
    m = int(margin_s * RATE)
    return max(0, loud[0] - m), min(len(a), loud[-1] + m)


def trim(a: np.ndarray, margin_s: float = 0.06) -> np.ndarray:
    """Cut the silence Kokoro leaves before and after a line."""
    start, end = trim_bounds(a, margin_s)
    return a[start:end]


def clip_phones(phones, cut_s, length_s):
    """Move word times to the trimmed clip: subtract what was cut at the start, keep what is left inside."""
    out = []
    for start, end, ph in phones:
        start, end = max(0.0, start - cut_s), min(length_s, end - cut_s)
        if end > start:
            out.append([round(start, 3), round(end, 3), ph])
    return out


def main(scene: str):
    scene_dir = (ROOT / scene).resolve()
    ep = scene_dir.name
    script = json.loads((scene_dir / "script.json").read_text(encoding="utf-8"))
    clips, t, items = [], START_S, []
    for lid, who, text, caption, pause, *_ in script["lines"]:  # optional 6th item: pose, 7th: background
        a, phones = kept(scene_dir / "voice", text, who, script.get("shows", {}).get(lid, {}).get("say"))
        start_f = round(t * FPS)
        dur_f = int(np.ceil(len(a) / RATE * FPS))
        item = {"id": lid, "speaker": who, "text": text, "caption": caption,
                "from": start_f, "to": start_f + dur_f,
                "env": [] if who.startswith("sfx:") else envelope(a)}
        if phones:
            item["phones"] = phones
        items.append(item)
        clips.append((t, a))
        print(f"{lid:8s} {who:12s} {start_f / FPS:5.2f}s +{len(a) / RATE:4.2f}s")
        # a sound effect may overlap the next line (negative pause = overlap)
        t += len(a) / RATE + pause
    total_s = max(st + len(a) / RATE for st, a in clips) + TAIL_S
    track = np.zeros(int(total_s * RATE) + 1, dtype=np.float32)
    for st, a in clips:
        i = int(st * RATE)
        track[i:i + len(a)] += a
    peak = float(np.abs(track).max())
    if peak > 0.98:
        track *= 0.98 / peak
    out = ROOT / "public" / ep
    out.mkdir(parents=True, exist_ok=True)
    sf.write(out / "narration.wav", track, RATE)
    tl = {"fps": FPS, "durationInFrames": int(np.ceil(total_s * FPS)), "audio": f"{ep}/narration.wav",
          "voices": "Kokoro-82M", "lines": items}
    (scene_dir / "timeline.json").write_text(json.dumps(tl), encoding="utf-8")
    print(f"total {total_s:.1f}s = {tl['durationInFrames']} frames")


if __name__ == "__main__":
    main(sys.argv[1])
