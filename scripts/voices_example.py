"""Example voice table for scripts/make_episode_audio.py (used when scripts/private/voices.py is absent): Kokoro-82M, local and free.

    from voices_example import synth;  audio = synth("blob", "Look! A star!")   # float32 mono, 24 kHz

Pitch is raised by resampling (no extra dependencies): Kokoro renders at speed/pitch_factor,
then the audio is played back pitch_factor times faster, so the final speaking rate == `speed`.
Replace the table with your own characters; voice names are listed on the Kokoro-82M model card.
"""
from __future__ import annotations

import numpy as np

RATE = 24000
# speaker: (kokoro voice, final speed, pitch shift in semitones) -- example values only
VOICES = {
    "blob": ("af_heart", 1.05, 1.0),
    "bean": ("am_adam", 0.95, 0.0),
}

_pipe = None


def _pipeline():
    global _pipe
    if _pipe is None:
        from kokoro import KPipeline
        _pipe = KPipeline(lang_code="a")
    return _pipe


def synth(speaker: str, text: str) -> np.ndarray:
    voice, speed, semis = VOICES[speaker]
    return synth_voice(voice, text, speed, semis)


def synth_voice(voice: str, text: str, speed: float = 1.0, semis: float = 0.0) -> np.ndarray:
    p = 2 ** (semis / 12)
    chunks = [a for _, _, a in _pipeline()(text, voice=voice, speed=speed / p)]
    audio = np.concatenate([np.asarray(c, dtype=np.float32) for c in chunks])
    if semis:
        n = int(len(audio) / p)
        audio = np.interp(np.arange(n) * p, np.arange(len(audio)), audio).astype(np.float32)
    peak = float(np.abs(audio).max()) or 1.0
    return (audio / peak * 0.89).astype(np.float32)
