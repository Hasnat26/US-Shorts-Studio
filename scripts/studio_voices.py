"""Load the owner's voice mapping without committing private cast data."""
import json
import os
from pathlib import Path

from voices_example import RATE, synth_voice, synth_voice_timed

VOICES = json.loads(Path(os.environ["STUDIO_VOICES_FILE"]).read_text(encoding="utf-8"))


def synth(speaker: str, text: str):
    v = VOICES[speaker]
    return synth_voice(v["voice"], text, float(v.get("speed", 1)), float(v.get("pitch", 0)))


def synth_timed(speaker: str, text: str, speed: float = 1.0):
    """speed is the line's own, on top of the speaker's."""
    v = VOICES[speaker]
    return synth_voice_timed(v["voice"], text, float(v.get("speed", 1)) * speed, float(v.get("pitch", 0)))
