"""Sound effects and a soft music bed, generated in code from sine tones, plucked strings and seeded
noise: no recordings are used, so no third-party licence applies (this file is under the repository's
MIT licence). Quiet on purpose for ages 3 to 6: narration peaks near 0.7, effects stay under 0.1, and
the music stays under 0.08 and dips further while anyone speaks.

On by default. A settings file can turn either part off or change the music's level:

    "sound": {"effects": false, "music": true, "music_volume": 0.04}

Effects follow what is already on screen:
- "pop": a character changes pose (the same moment as the squash pop in src/studio/Story.tsx);
- "hop": the new pose has a "lift" in rig.json (a jump);
- "whoosh" and "land": a prop glides in ("enter" in the shot list) and lands 1.5 s later.
"""
import zlib

GLIDE = 45  # frames a gliding prop is in the air, as in src/components/Backdrop.tsx
MUSIC_MAX = 0.08
SPEECH_DIP = 0.35
DEFAULTS = {"effects": True, "music": True, "music_volume": 0.05}  # the music's level while someone speaks, as a share of its own level


def _np():
    import numpy as np
    return np


def _ramp(n, rate, attack=0.004):
    """A short fade-in, so no effect starts with a click."""
    np = _np()
    return np.minimum(1, np.arange(n) / max(1, attack * rate))


def _sweep(f0, f1, dur, rate, decay):
    """A sine that glides from f0 to f1 Hz and dies away; decay = how many times it halves per second."""
    np = _np()
    n = int(dur * rate)
    t = np.arange(n) / rate
    freq = f0 + (f1 - f0) * t / dur
    phase = 2 * np.pi * np.cumsum(freq) / rate
    return np.sin(phase) * np.exp(-decay * np.log(2) * t) * _ramp(n, rate)


def _noise(n, seed, smooth):
    np = _np()
    x = np.random.default_rng(seed).standard_normal(n)
    for k in smooth:
        x = np.convolve(x, np.ones(k) / k, mode="same")
    return x / (np.abs(x).max() + 1e-9)


def effect(kind, rate):
    """One effect as a float32 array, already at its final level."""
    np = _np()
    if kind == "pop":
        x, level = _sweep(880, 620, 0.09, rate, 40), 0.07
    elif kind == "hop":
        x, level = _sweep(330, 760, 0.22, rate, 9), 0.07
    elif kind == "land":
        x, level = _sweep(260, 170, 0.12, rate, 25), 0.06
    elif kind == "whoosh":
        n = int(0.6 * rate)
        band = _noise(n, 11, (3,)) - _noise(n, 11, (40,))  # drop the rumble and the hiss: a soft air sound
        t = np.linspace(0, 1, n)
        x, level = band * np.sin(np.pi * t) ** 2, 0.05
    else:
        raise ValueError("Unknown sound effect: " + kind)
    return (level * x / (np.abs(x).max() + 1e-9)).astype(np.float32)


def _same(a, b):
    return all(a.get(k) == b.get(k) for k in ("bg", "weather", "time", "props"))


def scene_starts(lines):
    """The frames where the painting, weather, time or props change, as scenesOf in Backdrop.tsx."""
    if not lines:
        return []
    out = [(0, lines[0])]
    for line in lines:
        if not _same(line, out[-1][1]) and line["from"] > out[-1][0]:
            out.append((line["from"], line))
    return out


def events(lines, rigs, fps=30):
    """[(frame, kind)], sorted. rigs: {speaker: {"default": pose, "lift": {pose: lift}}} for pose rigs."""
    out = []
    held = {who: r["default"] for who, r in rigs.items()}
    for line in sorted(lines, key=lambda l: l["from"]):
        who = line.get("speaker")
        if who not in rigs:
            continue
        pose = line.get("pose") or rigs[who]["default"]
        if pose != held[who]:
            out.append((line["from"], "hop" if rigs[who]["lift"].get(pose) else "pop"))
        held[who] = pose
    for start, line in scene_starts(lines):
        for prop in line.get("props") or []:
            if prop.get("enter") and prop.get("flying"):
                out += [(start, "whoosh"), (start + GLIDE, "land")]
    return sorted(out)


def effects_track(lines, rigs, length, fps, rate):
    np = _np()
    track = np.zeros(length, dtype=np.float32)
    cache = {}
    for frame, kind in events(lines, rigs, fps):
        at = int(frame / fps * rate)
        if at >= length:
            continue
        x = cache.setdefault(kind, effect(kind, rate))[: length - at]
        track[at:at + len(x)] += x
    return track


# --- music ------------------------------------------------------------------------------------------

BPM = 80
CHORDS = ((0, 4, 7), (9, 12, 16), (5, 9, 12), (7, 11, 14))  # C, A minor, F, G: one bar each
SCALE = (0, 2, 4, 7, 9)  # C major pentatonic: no note can clash with another


def _hz(semitones_from_c4):
    return 261.63 * 2 ** (semitones_from_c4 / 12)


def _pluck(freq, dur, rate, seed):
    """A soft plucked string (Karplus-Strong): a burst of noise fed back through a gentle low-pass."""
    np = _np()
    n, period = int(dur * rate), max(2, int(rate / freq))
    y = np.zeros(n + period + 1)
    y[:period] = np.random.default_rng(seed).uniform(-1, 1, period)
    for start in range(period, n, period):
        stop = min(start + period, n)
        k = stop - start
        y[start:stop] = 0.996 * 0.5 * (y[start - period:start - period + k] + y[start - period + 1:start - period + 1 + k])
    return y[:n] * np.exp(-1.6 * np.arange(n) / rate)


def _pad(notes, dur, rate):
    """Soft sustained sines for one bar, faded in and out so the bars join smoothly."""
    np = _np()
    n = int(dur * rate)
    t = np.arange(n) / rate
    x = sum(np.sin(2 * np.pi * _hz(s - 12) * t) + 0.5 * np.sin(2 * np.pi * _hz(s - 12) * 1.003 * t) for s in notes)
    edge = np.minimum(1, np.minimum(t / 0.6, (dur - t) / 0.6))
    return x * edge / len(notes)


def music_loop(seed, rate):
    """Four bars (12 s at 80 beats a minute) of pad plus a pentatonic melody, the same for the same seed."""
    np = _np()
    beat = 60 / BPM
    bar = 4 * beat
    n = int(4 * bar * rate)
    out = np.zeros(n + int(2 * rate))
    rng = np.random.default_rng(seed)
    step = int(rng.integers(0, len(SCALE)))
    for b, chord in enumerate(CHORDS):
        at = int(b * bar * rate)
        pad = _pad(chord, bar, rate)
        out[at:at + len(pad)] += 0.35 * pad
        for k in range(4):
            if k in (1, 3) and rng.random() < 0.45:
                continue  # leave room: not every beat has a note
            if k == 0:  # each bar starts on a note of its chord
                target = chord[int(rng.integers(0, 3))] % 12
                step = min(range(len(SCALE)), key=lambda i: abs(SCALE[i] - target))
            else:
                step = int(np.clip(step + rng.integers(-1, 2), 0, len(SCALE) - 1))
            note = _pluck(_hz(12 + SCALE[step]), 1.6, rate, seed * 31 + b * 4 + k)
            pos = at + int(k * beat * rate)
            out[pos:pos + len(note)] += 0.5 * note
    loop = out[:n].copy()
    loop[: len(out) - n] += out[n:]  # the last notes ring over into the next loop
    return loop / (np.abs(loop).max() + 1e-9)


def _smooth(x, k):
    """Moving average over k samples, in linear time."""
    np = _np()
    c = np.cumsum(np.concatenate([np.full(k, x[0]), x, np.full(k, x[-1])]))
    return ((c[k:] - c[:-k]) / k)[k // 2: k // 2 + len(x)]


def speech_dip(lines, length, fps, rate):
    """1 between lines, SPEECH_DIP while someone speaks, with 0.3 s ramps."""
    np = _np()
    level = np.ones(length)
    for line in lines:
        if str(line.get("speaker", "")).startswith("sfx:"):
            continue
        a, b = int(line["from"] / fps * rate), int(line["to"] / fps * rate)
        level[max(0, a):max(0, min(length, b))] = SPEECH_DIP
    return _smooth(level, max(2, int(0.3 * rate)))


def music_track(lines, length, fps, rate, seed, volume=0.05):
    np = _np()
    volume = min(float(volume), MUSIC_MAX)
    loop = music_loop(seed, rate)
    x = np.tile(loop, length // len(loop) + 1)[:length]
    t = np.arange(length) / rate
    fade = np.minimum(1, np.minimum(t / 1.0, (length / rate - t) / 2.0))
    return (volume * x * fade * speech_dip(lines, length, fps, rate)).astype(np.float32)


def mix_sound(wav, lines, fps, settings, rigs, name):
    """Add the effects and the music to the narration file. Both are on unless the settings turn them off;
    nothing happens when both are off."""
    settings = {**DEFAULTS, **(settings or {})}
    if not (settings.get("effects") or settings.get("music")):
        return
    np = _np()
    import soundfile as sf
    voice, rate = sf.read(wav, dtype="float32")
    if voice.ndim > 1:
        raise ValueError("The narration is expected to be mono.")
    extra = np.zeros(len(voice), dtype=np.float32)
    if settings.get("effects"):
        extra += effects_track(lines, rigs, len(voice), fps, rate)
    if settings.get("music"):
        extra += music_track(lines, len(voice), fps, rate, zlib.crc32(name.encode()), settings.get("music_volume", 0.05))
    sf.write(wav, np.clip(voice + extra, -1, 1), rate)


def rig_info(loaded):
    """{speaker: rig.json dict} -> what events() needs."""
    return {who: {"default": r["default_pose"], "lift": {p: v.get("lift", 0) for p, v in r["poses"].items()}}
            for who, r in loaded.items()}
