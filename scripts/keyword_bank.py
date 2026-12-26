"""The keyword bank (data/keyword-bank.json): which topic to plan next, and which are used up."""
import json
from pathlib import Path

BANK = Path(__file__).resolve().parent.parent / "data/keyword-bank.json"


def load():
    return json.loads(BANK.read_text(encoding="utf-8-sig"))


def pick(bank, library):
    """The highest-scoring unused keyword whose setting has a painting; ties keep the bank's order."""
    settings = {b.get("setting") for b in library["backgrounds"] if b.get("file")}
    ready = [e for e in bank if e["status"] == "unused" and e["setting"] in settings]
    if not ready:
        raise ValueError("No unused keyword has a setting in assets/library.json.")
    return max(ready, key=lambda e: e["overall"])


def find(bank, keyword):
    for e in bank:
        if e["keyword"] == keyword and e["status"] == "unused":
            return e
    raise ValueError(f"No unused keyword {keyword!r} in the bank.")


def topic(entry):
    return f"{entry['keyword']}: {entry['story_idea']}. Set it in {entry['setting']}."


def mark_used(keyword, episode):
    bank = load()
    find(bank, keyword).update(status="used", episode=episode)
    temp = BANK.with_suffix(".tmp")  # replaced in one step, so a crash cannot leave half a bank
    temp.write_text(json.dumps(bank, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(BANK)
