"""The QC gate for a finished video (docs/RENDER-CHECK.md, "The QC gate").

The video is rendered as segments, cut only in silent gaps between lines, and spliced without re-encoding.
The narration is muxed once over the whole video. Each run records PASS or FAIL per check in
<episode>/qc/report.json and report.md. A segment whose frames a re-render did not change keeps its old file
and its manual verdicts; a changed one is checked again by hand. Nothing is approved, copied for the phone or
uploaded while any check is not PASS.
"""
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess

import check_prop

ROOT = Path(__file__).resolve().parent.parent
AUTO = ("Q1", "Q2", "Q3")  # read by check_prop; every other RENDER-CHECK line is judged by eye
EVERY_RUN = AUTO + ("SPLICE", "SEAM")  # a report without one of these has not passed
NEAR = 5  # frames each side of a cut that are compared with the run before
SETTLE = 60  # frames a glide or a toss may take from the start of its line


def read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def write(path, data):
    Path(path).write_text(json.dumps(data, indent=1), encoding="utf-8")


def sha(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def script_sha(folder):
    script = Path(folder) / "script.json"
    return sha(script) if script.is_file() else ""


@contextlib.contextmanager
def only_writer(folder):
    """One QC run or mark at a time: a run that started earlier would write over a verdict recorded since."""
    lock = Path(folder) / "qc" / "lock"
    lock.parent.mkdir(parents=True, exist_ok=True)
    try:
        lock.open("x").close()
    except FileExistsError:
        raise ValueError(f"QC is busy with this episode. If nothing is running, delete {lock}") from None
    try:
        yield
    finally:
        lock.unlink()


def manual_ids(doc=None):
    text = doc if doc is not None else (ROOT / "docs/RENDER-CHECK.md").read_text(encoding="utf-8")
    return [i for i in re.findall(r"^\| ([IAPQ]\d+) \|", text, re.M) if i not in AUTO]


def state(line, cast):
    """Where every prop is during a line: (picture, x, bottom) and who holds what. A change between two
    lines ties them together."""
    held = []
    for who, c in sorted(cast.items()):
        pose = line.get("pose") if line.get("speaker") == who else (line.get("rest") or {}).get(who)
        holds = c.get("rig", {}).get("poses", {}).get(pose, {}).get("holds")
        if holds:
            held.append((who, pose, holds))
    return sorted((p["src"], p["cx"], p["bottom"]) for p in line.get("props", [])), held


def segments(timeline, cast):
    """Frame ranges that can be rendered again on their own: cut in the middle of a silent gap, and only
    where no prop moves or changes hands."""
    lines, groups = timeline["lines"], []
    for i, line in enumerate(lines):
        prev = lines[i - 1] if i else None
        if prev is not None:
            cut = (prev["to"] + line["from"]) // 2
            moving = any(("from" in p or "enter" in p) and prev["from"] + SETTLE > cut for p in prev.get("props", []))
            if line["from"] > prev["to"] and state(prev, cast) == state(line, cast) and not moving:
                groups[-1]["to"] = cut - 1
                groups.append({"lines": [], "from": cut})
        else:
            groups.append({"lines": [], "from": 0})
        groups[-1]["lines"].append(line["id"])
    groups[-1]["to"] = timeline["durationInFrames"] - 1
    for g in groups:
        g["id"] = "+".join(g["lines"])
    return groups


def keep_cuts(segs, before):
    """A re-run may join segments but never splits one: the same frames encoded as a shorter segment give
    other bytes, so a new cut would look like a change. Cuts are remembered by line, not by frame."""
    if not before:
        return segs
    starts = {s["lines"][0] for s in before["segments"]}
    kept = segs[:1]
    for s in segs[1:]:
        if s["lines"][0] in starts:
            kept.append(s)
        else:
            lines = kept[-1]["lines"] + s["lines"]
            kept[-1] = {"lines": lines, "from": kept[-1]["from"], "to": s["to"], "id": "+".join(lines)}
    return kept


def hashes(video):
    out = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video), "-map", "0:v:0", "-f", "framemd5", "-"],
                                  text=True)
    return [row.split(",")[-1].strip() for row in out.splitlines() if row and not row.startswith("#")]


def render_range(props_path, seg, out):
    npm = shutil.which("npm.cmd" if os.name == "nt" else "npm")
    if not npm:
        raise ValueError("npm not found.")
    subprocess.run([npm, "run", "render:story", "--", str(out), "--props=" + str(props_path),
                    f"--frames={seg['from']}-{seg['to']}", "--muted"], cwd=ROOT, check=True)


def splice(files, audio, out, seconds):
    """Join the segments without re-encoding and lay the whole narration over them once."""
    listing = out.with_suffix(".txt")
    listing.write_text("".join(f"file '{Path(f).resolve().as_posix()}'\n" for f in files), encoding="utf-8")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(listing), "-i", str(audio),
                    "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-af", "apad", "-c:a", "aac", "-b:a", "320k",
                    "-ar", "48000", "-t", f"{seconds:.4f}", "-movflags", "+faststart", str(out)], check=True)


def steps(video, cuts):
    """How much the picture changes across each cut: mean pixel difference of frames c-1 and c (0 to 255)."""
    if not cuts:
        return {}
    import numpy as np
    want = sorted({f for c in cuts for f in (c - 1, c)})
    pick = "+".join(f"eq(n\\,{f})" for f in want)
    raw = subprocess.check_output(["ffmpeg", "-v", "error", "-i", str(video), "-vf", f"select='{pick}',scale=270:-2,format=gray",
                                   "-fps_mode", "passthrough", "-f", "rawvideo", "-"])
    frames = np.frombuffer(raw, np.uint8).reshape(len(want), -1).astype(float)
    at = dict(zip(want, frames))
    return {str(c): round(float(np.abs(at[c] - at[c - 1]).mean()), 2) for c in cuts}


def props_of(timeline):
    """For each prop picture: how many copies the story puts in every frame."""
    lines = timeline["lines"]
    now, expected = 0, {}
    for f in range(timeline["durationInFrames"]):
        while now + 1 < len(lines) and f >= lines[now + 1]["from"]:
            now += 1
        for p in lines[now].get("props", []):
            counts = expected.setdefault(p["src"], [0] * timeline["durationInFrames"])
            coming = "enter" in p and f - lines[now]["from"] < SETTLE  # off screen or in flight: by eye
            counts[f] = None if coming or counts[f] is None else counts[f] + 1
    return expected


def prop_checks(video, timeline, segs, cast):
    """Q1 size, Q2 one copy, Q3 no teleport, over the whole video, locked parts too. Returns the rows and
    whether some of it could not be measured and has to be judged by eye as well."""
    found, notes, by_eye = {c: {} for c in AUTO}, [], False
    for line in timeline["lines"]:
        for _, _, holds in state(line, cast)[1]:
            if not any(holds in p.get("objects", []) for p in line.get("props", [])):
                notes.append(f"{holds}: held in line {line['id']} but not in its objects, check by eye")
                by_eye = True
    for src, expected in props_of(timeline).items():
        colour = check_prop.colour_of(ROOT / "public" / src)
        if colour is None:
            notes.append(f"{src}: too pale to find by colour, check by eye")
            by_eye = True
            continue
        if None in expected:
            notes.append(f"{src}: its entrance is not measured, check by eye")
            by_eye = True
        for what, frames in check_prop.problems(check_prop.find(video, colour), expected).items():
            check = "Q1" if what.startswith("size") else "Q3" if what.startswith("jump") else "Q2"
            found[check][f"{src} {what}"] = frames
    out = []
    for check, faults in found.items():
        hit = [s for s in segs if any(s["from"] <= f <= s["to"] for frames in faults.values() for f in frames)]
        evidence = [f"{what}: {len(fr)} frames, {fr[0]} to {fr[-1]}" for what, fr in faults.items()]
        out.append({"check": check, "status": "FAIL" if faults else "PASS", "segments": [s["id"] for s in hit],
                    "evidence": "; ".join(evidence + notes) or "whole video"})
    return out, by_eye


def ids_for(report):
    """The checks this report needs by eye: Q1 to Q3 too when the video could not be measured."""
    return manual_ids() + (list(AUTO) if report.get("by_eye") else [])


def judge(seg, old, frames):
    """A segment of this run against the run before -> (status, why, manual verdicts)."""
    if old is None:
        return "new", "first render of these frames", {}
    if frames == old["hashes"]:
        return "locked" if not failed(old) else "unchanged", f"{len(frames)} frame hashes identical", old["manual"]
    diff = sum(a != b for a, b in zip(frames, old["hashes"])) + abs(len(frames) - len(old["hashes"]))
    if failed(old):  # the FAIL stays until that check is passed again
        return "re-rendered", f"had a FAIL; {diff} frames changed", {k: v for k, v in old["manual"].items()
                                                                    if v["status"] == "FAIL"}
    return "unlocked", f"had no FAIL, but {diff} of {len(frames)} frames changed", {}


def known(seg, before):
    """What the last run knew about a segment's frames and lines, also when a fix moved the cuts. A FAIL on
    any of those lines stays; a PASS stays only if all of them had it."""
    shared = [s for s in before["segments"] if set(s["lines"]) & set(seg["lines"])] if before else []
    if not shared:
        return None
    manual = {}
    for check in {k for s in shared for k in s["manual"]}:
        got = [s["manual"].get(check) for s in shared]
        bad = [v for v in got if v and v["status"] == "FAIL"]
        if bad or all(got):
            manual[check] = bad[0] if bad else got[0]
    return {"hashes": before["hashes"][seg["from"]:seg["to"] + 1], "manual": manual,
            "auto_fail": [a for s in shared for a in s.get("auto_fail", [])]}


def failed(seg):
    return bool(seg.get("auto_fail")) or any(v["status"] == "FAIL" for v in seg["manual"].values())


def build(folder, props_path, runs):
    """Render one QC run of the episode and write its report. Returns the report."""
    with only_writer(folder):
        return run_once(folder, props_path, runs)


def run_once(folder, props_path, runs):
    folder, props_path = Path(folder), Path(props_path)
    props = read(props_path)
    timeline = props["timeline"]
    fps, total = timeline.get("fps", 30), timeline["durationInFrames"]
    record = folder / "qc" / "report.json"
    before = read(record) if record.is_file() else None
    number = before["run"] + 1 if before else 1
    work = Path(runs) / f"r{number}"
    work.mkdir(parents=True, exist_ok=True)
    files = {(s["from"], s["to"]): s["file"] for s in before["segments"]} if before else {}
    segs, unlocks = keep_cuts(segments(timeline, props["cast"]), before), []
    for seg in segs:
        old = known(seg, before)
        # every segment is rendered again, so a fix that reaches a passed line cannot go unnoticed
        # shortcut: about a minute for a Short; a long episode will want to skip segments with unchanged inputs
        fresh = work / f"{seg['from']:05d}.mp4"
        render_range(props_path, seg, fresh)
        frames = hashes(fresh)
        seg["status"], seg["why"], seg["manual"] = judge(seg, old, frames)
        kept = files.get((seg["from"], seg["to"]))
        if kept and Path(kept).is_file() and old and frames == old["hashes"]:
            fresh.unlink()
            fresh = Path(kept)
        seg["file"], seg["hashes"] = str(fresh), frames
        if seg["status"] == "unlocked":
            unlocks.append({"run": number, "segment": seg["id"], "why": seg["why"]})
    video = work / "video.mp4"
    narration = ROOT / "public" / timeline["audio"]
    splice([s["file"] for s in segs], narration, video, total / fps)
    if before and before.get("audio_sha256") != sha(narration):  # same frames, other sound: listen again
        for seg in segs:
            if seg["manual"].get("A5", {}).get("status") == "PASS":
                seg["manual"] = {k: v for k, v in seg["manual"].items() if k != "A5"}

    final = hashes(video)
    cuts = [s["from"] for s in segs[1:]]
    across = steps(video, cuts)
    auto, by_eye = prop_checks(video, timeline, segs, props["cast"])
    same = [s for s in segs if s["status"] in ("locked", "unchanged")]
    broken = [s["id"] for s in segs if final[s["from"]:s["to"] + 1] != s["hashes"]]
    auto.append({"check": "SPLICE", "status": "FAIL" if broken or len(final) != total else "PASS", "segments": broken,
                 "evidence": f"{len(final)} of {total} frames; {sum(len(s['hashes']) for s in same)} kept frames identical"
                             f" to the run before in {len(same)} segments"})
    jumps, seen = [], []
    for c in cuts:
        near = ""
        if before:
            near_new = sum(a != b for a, b in zip(final[c - NEAR:c + NEAR], before["hashes"][c - NEAR:c + NEAR]))
            near = f", {near_new} of {2 * NEAR} frames near it changed"
        # a silent gap with nothing moving: the two sides are nearly the same picture
        if across[str(c)] > 3.0:
            jumps.append(c)
        seen.append(f"cut {c}: step {across[str(c)]}{near}")
    auto.append({"check": "SEAM", "status": "FAIL" if jumps else "PASS",
                 "segments": [s["id"] for s in segs if s["from"] in jumps or s["to"] + 1 in jumps],
                 "evidence": "; ".join(seen) or "one segment, no cut"})
    for seg in segs:
        seg["auto_fail"] = [a["check"] for a in auto if seg["id"] in a["segments"]]
    report = {"run": number, "video": str(video), "video_sha256": sha(video), "props_sha256": sha(props_path),
              "script_sha256": props.get("script_sha256", ""), "audio_sha256": sha(narration), "by_eye": by_eye,
              "frames": total, "segments": segs, "auto": auto, "across": across, "hashes": final,
              "unlocks": (before["unlocks"] if before else []) + unlocks}
    save(folder, report)
    return report


def segment_of(report, line):
    for seg in report["segments"]:
        if line == seg["id"] or line in seg["lines"]:
            return seg
    raise ValueError(f"No line or segment {line!r}; segments: {', '.join(s['id'] for s in report['segments'])}")


def frame_list(text, seg):
    """The frame numbers of "431,450,498-506", all of them inside the segment."""
    try:
        spans = [[int(n) for n in part.split("-")] for part in text.split(",")]
        ok = all(len(p) in (1, 2) and seg["from"] <= p[0] <= p[-1] <= seg["to"] for p in spans)
    except (ValueError, AttributeError):
        ok = False
    if not ok:
        raise ValueError(f"Give the frame numbers looked at, inside {seg['from']}-{seg['to']} for {seg['id']}, "
                         "such as 431,450,498-506.")
    return text


def mark(folder, line, check, status, frames, note):
    """Record one check looked at on one segment. There is no way to pass several at once."""
    status = status.upper()
    if status not in ("PASS", "FAIL"):
        raise ValueError("Status must be pass or fail.")
    record = Path(folder) / "qc" / "report.json"
    if not record.is_file():
        raise ValueError("No QC report yet: render or run \"studio.py qc <name>\" first.")
    report = read(record)
    seg = segment_of(report, line)
    if check not in ids_for(report) and check not in seg["manual"]:
        raise ValueError(f"Not a manual check: {check!r}. One id at a time (automatic: {', '.join(AUTO)}).")
    frames = frame_list(frames, seg)
    if len((note or "").split()) < 3:
        raise ValueError("Give a short note: what the frames show (at least three words).")
    seg["manual"][check] = {"status": status, "frames": frames, "note": note.strip(),
                            "evidence": f"frames {frames}: {note.strip()}", "run": report["run"]}
    save(folder, report)
    return report


def mark_one(folder, *verdict):
    with only_writer(folder):
        return mark(folder, *verdict)


def checked(verdict):
    """A verdict counts only with its evidence; a PASS without frames is as good as none."""
    return bool(verdict) and (verdict["status"] == "FAIL" or bool(verdict.get("frames") and verdict.get("note")))


def open_items(report):
    """Everything that is not PASS, one line each."""
    items = [f"{a['check']} FAIL [{', '.join(a['segments'])}]: {a['evidence']}" for a in report["auto"]
             if a["status"] != "PASS"]
    ran = {a["check"] for a in report["auto"]}
    items += [f"{c} was not run" for c in EVERY_RUN if c not in ran]
    for seg in report["segments"]:
        items += [f"{i} FAIL [{seg['id']}]: {v['evidence']}" for i, v in seg["manual"].items() if v["status"] == "FAIL"]
        todo = [i for i in ids_for(report) if not checked(seg["manual"].get(i))]
        if todo:
            items.append(f"not checked [{seg['id']}]: {', '.join(todo)}")
    return items


def save(folder, report):
    qc = Path(folder) / "qc"
    qc.mkdir(exist_ok=True)
    write(qc / "report.json", report)
    items = open_items(report)
    rows = [f"| {a['check']} | {a['status']} | {', '.join(a['segments']) or '-'} | {a['evidence']} |" for a in report["auto"]]
    for i in ids_for(report):
        got = [(s["id"], s["manual"].get(i) if checked(s["manual"].get(i)) else None) for s in report["segments"]]
        bad = [(n, v) for n, v in got if v and v["status"] == "FAIL"]
        todo = [n for n, v in got if not v]
        status = "FAIL" if bad else "TODO" if todo else "PASS"
        where = ", ".join(n for n, _ in bad) if bad else ", ".join(todo) or "-"
        notes = "; ".join(dict.fromkeys(v["evidence"] for _, v in (bad or got) if v)) or "-"
        rows.append(f"| {i}{' (by eye)' if i in AUTO else ''} | {status} | {where} | {notes} |")
    text = [f"# QC run {report['run']}: {'FAIL' if items else 'PASS'}", "", f"Video: {report['video']}", "",
            "| Segment | Frames | Status | Why |", "|---|---|---|---|"]
    text += [f"| {s['id']} | {s['from']}-{s['to']} | {s['status']} | {s['why']} |" for s in report["segments"]]
    text += ["", "| Check | Result | Segments | Evidence |", "|---|---|---|---|"] + rows
    text += ["", "## Forced unlocks"] + [f"- run {u['run']}: {u['segment']}: {u['why']}" for u in report["unlocks"]] \
        if report["unlocks"] else []
    (qc / "report.md").write_text("\n".join(text) + "\n", encoding="utf-8")


def gate(folder):
    """The passing video's path. Raises ValueError with every open item otherwise."""
    record = Path(folder) / "qc" / "report.json"
    if not record.is_file():
        raise ValueError("No QC report: render the episode first.")
    report = read(record)
    video, props = Path(report["video"]), Path(folder) / "props.json"
    if not video.is_file() or sha(video) != report["video_sha256"]:
        raise ValueError("The video is not the one that was checked: run QC again.")
    if props.is_file() and sha(props) != report["props_sha256"]:
        raise ValueError("The episode changed after the last QC run: run \"studio.py qc <name>\" again.")
    if report.get("script_sha256", "") != script_sha(folder):
        raise ValueError("The script changed after the last QC run: approve it, then run \"studio.py qc <name>\".")
    items = open_items(report)
    if items:
        raise ValueError("QC gate: FAIL\n  " + "\n  ".join(items))
    return video


def approve_video(folder, watched):
    video = gate(folder)
    if not watched:
        raise ValueError(f"Watch all of {video} with sound, then run again with --watched.")
    write(Path(folder) / "qc" / "approved.json", {"video_sha256": sha(video)})
    return video


def approved_video(folder):
    video = gate(folder)
    try:
        ok = read(Path(folder) / "qc" / "approved.json")["video_sha256"] == sha(video)
    except (OSError, ValueError, KeyError):
        ok = False
    if not ok:
        raise ValueError("This video is not approved yet: run \"studio.py approve-video <name> --watched\".")
    return video


def check_file(video, episodes):
    """This exact file may leave the computer: a QC report names its hash (the checked video, or a phone copy
    made from it) and every report that does is all PASS. Returns the episode folders."""
    video = Path(video)
    if not video.is_file():
        raise ValueError(f"No such file: {video}")
    mine, found = sha(video), []
    for record in sorted(Path(episodes).glob("*/qc/report.json")):
        report = read(record)
        if mine == report["video_sha256"] or mine in report.get("copies", []):
            found.append(record.parent.parent)
    if not found:
        raise ValueError(f"No QC report is for this exact file (an older run, or never checked): {video}")
    for folder in found:
        gate(folder)
    return found


def check_upload(video, episodes):
    """check_file, and the owner approved the video it is or was made from."""
    folders = check_file(video, episodes)
    for folder in folders:
        approved_video(folder)
    return folders


def phone_copy(folder, out):
    """A copy under 9.5 MB of a video that passed the gate."""
    video = gate(folder)
    out = Path(out)
    out.parent.mkdir(parents=True, exist_ok=True)
    seconds = read(Path(folder) / "qc" / "report.json")["frames"] / 30
    rate = int(min(4_000_000, 9_000_000 * 8 / seconds - 96_000))
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-c:v", "libx264", "-preset", "slow", "-b:v", str(rate),
                    "-maxrate", str(rate), "-bufsize", str(rate * 2), "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "96k",
                    "-movflags", "+faststart", str(out)], check=True)
    if out.stat().st_size > 9_500_000:
        raise ValueError(f"The phone copy is over 9.5 MB: {out}")
    report = read(Path(folder) / "qc" / "report.json")
    report["copies"] = sorted({*report.get("copies", []), sha(out)})
    save(folder, report)
    return out
