"""The keyword bank (data/keyword-bank.json): which topic to plan next, and which are used up."""
import json
from pathlib import Path

import story

BANK = Path(__file__).resolve().parent.parent / "data/keyword-bank.json"


def load():
    return json.loads(BANK.read_text(encoding="utf-8-sig"))


def missing_art(entry, library):
    """What the entry "needs" and the library lacks. A prop may also be painted in one of its settings."""
    needs = entry["needs"]
    painted = [b for b in library["backgrounds"] if b.get("file")]
    gone = [f"setting {s}" for s in needs["settings"] if all(b.get("setting") != s for b in painted)]
    here = [story.words(o) for b in painted if b.get("setting") in needs["settings"] for o in b.get("objects", [])]
    return gone + [f"prop {p}" for p in needs["props"]
                   if not story.prop_for(p, library) and story.words(p) not in here]


def pick(bank, library):
    """(entry, skipped): the highest-scoring unused keyword with all its art, ties in bank order, and the
    higher or lower ones that lack art as (entry, missing)."""
    ranked = sorted((e for e in bank if e["status"] == "unused"), key=lambda e: -e["overall"])
    checked = [(e, missing_art(e, library)) for e in ranked]
    skipped = [(e, gone) for e, gone in checked if gone]
    ready = [e for e, gone in checked if not gone]
    if not ready:
        raise ValueError("No unused keyword has all its art in assets/library.json. " + " ".join(
            f"{e['keyword']}: {', '.join(gone)}." for e, gone in skipped))
    return ready[0], skipped


def lesson_errors(lines, must):
    """The entry's must_include words that no spoken line says (plurals count, other word forms do not)."""
    spoken = [story.tokens(line[2]) for line in lines or [] if isinstance(line, list) and len(line) > 2]
    gone = [m for m in must if not any(t[i:i + len(story.tokens(m))] == story.tokens(m)
                                       for t in spoken for i in range(len(t)))]
    return [f"The spoken lines never say: {', '.join(gone)}. Teach each in a line, using that exact word."] if gone else []


FILLER = {"for", "kid", "a", "an", "the", "to", "of", "song"}


def stems(text):
    """Words without filler, cut to a stem so washing matches wash and sharing matches shares."""
    out = set()
    for word in story.tokens(text):
        if word in FILLER:
            continue
        if word.endswith("ing") and len(word) > 5:
            word = word[:-3]
        word = word.rstrip("e") or word
        out.add(word[:-1] if len(word) > 3 and word[-1] == word[-2] else word)
    return out


def matching(bank, topic):
    """Entries whose keyword a typed topic is about: every word of the keyword is in it."""
    have = stems(topic)
    return [e for e in bank if stems(e["keyword"]) <= have]


def check_art(entries, library):
    gone = [f"{e['keyword']}: missing {', '.join(m)}." for e in entries if (m := missing_art(e, library))]
    if gone:
        raise ValueError("This topic needs art that is not in assets/library.json yet. " + " ".join(gone))


def find(bank, keyword):
    for e in bank:
        if e["keyword"] == keyword and e["status"] == "unused":
            return e
    raise ValueError(f"No unused keyword {keyword!r} in the bank.")


def topic(entry):
    return f"{entry['keyword']}: {entry['story_idea']}. Set it in {entry['setting']}."


def mark_used(keyword, episode):
    bank = load()
    if any(e["keyword"] == keyword and e["episode"] == episode for e in bank):
        return  # approved before
    find(bank, keyword).update(status="used", episode=episode)
    temp = BANK.with_suffix(".tmp")  # replaced in one step, so a crash cannot leave half a bank
    temp.write_text(json.dumps(bank, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    temp.replace(BANK)
