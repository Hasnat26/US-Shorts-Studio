"""The QC gate: where a video may be cut, what a re-render unlocks, and what an open check blocks."""
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import qc  # noqa: E402

try:
    import make_episode_audio as audio
    import numpy as np
except ImportError:
    audio = None

CAST = {"pip": {"rig": {"poses": {"holding": {"holds": "ball"}, "standing": {}}}}, "mimi": {"rig": {"poses": {}}}}
BALL = {"src": "props/ball.png", "cx": 400, "bottom": 1400}


def line(lid, start, end, **more):
    return {"id": lid, "from": start, "to": end, "speaker": "mimi", "props": [BALL], **more}


def cut(*lines):
    return [(g["id"], g["from"], g["to"]) for g in qc.segments({"lines": list(lines), "durationInFrames": 100}, CAST)]


class SegmentTests(unittest.TestCase):
    def test_cuts_fall_in_the_middle_of_the_silence(self):
        self.assertEqual(cut(line("a", 4, 20), line("b", 30, 50), line("c", 60, 90)),
                         [("a", 0, 24), ("b", 25, 54), ("c", 55, 99)])

    def test_lines_that_overlap_are_not_cut_apart(self):
        self.assertEqual(cut(line("a", 4, 30), line("b", 28, 50)), [("a+b", 0, 99)])

    def test_a_hand_over_ties_the_two_lines(self):
        held = line("a", 4, 20, rest={"pip": "holding"})
        given = line("b", 30, 50, props=[{**BALL, "cx": 500, "from": {"cx": 400, "bottom": 1300}}])
        self.assertEqual(cut(held, given), [("a+b", 0, 99)])

    def test_a_prop_that_moves_or_leaves_the_hand_ties_the_lines(self):
        self.assertEqual(cut(line("a", 4, 20), line("b", 30, 50, props=[{**BALL, "cx": 600}])), [("a+b", 0, 99)])
        self.assertEqual(cut(line("a", 4, 20, rest={"pip": "holding"}), line("b", 30, 50)), [("a+b", 0, 99)])


def seg(hashes, **manual):
    return {"id": "a", "hashes": hashes, "manual": {k: {"status": v, "evidence": "seen"} for k, v in manual.items()}}


class JudgeTests(unittest.TestCase):
    def test_identical_frames_keep_their_verdicts(self):
        status, _, manual = qc.judge(seg([]), seg(["x", "y"], P5="PASS"), ["x", "y"])
        self.assertEqual((status, manual["P5"]["status"]), ("locked", "PASS"))

    def test_a_passed_segment_that_changed_is_a_recorded_unlock_to_check_again(self):
        status, why, manual = qc.judge(seg([]), seg(["x", "y"], P5="PASS"), ["x", "z"])
        self.assertEqual((status, manual), ("unlocked", {}))
        self.assertIn("1 of 2 frames", why)

    def test_a_failed_segment_that_changed_keeps_the_fail_until_it_is_passed(self):
        status, _, manual = qc.judge(seg([]), seg(["x"], P5="FAIL", P1="PASS"), ["z"])
        self.assertEqual((status, list(manual), manual["P5"]["status"]), ("re-rendered", ["P5"], "FAIL"))


class MovedCutTests(unittest.TestCase):
    def test_a_fail_survives_when_a_fix_moves_the_cuts(self):
        joined = {**seg([], Q4="FAIL", P5="PASS"), "lines": ["yes", "thanks"]}
        before = {"segments": [joined], "hashes": ["x", "y", "z"]}
        now = qc.known({"lines": ["yes"], "from": 0, "to": 1}, before)
        self.assertEqual((now["hashes"], now["manual"]["Q4"]["status"]), (["x", "y"], "FAIL"))

    def test_a_pass_needs_every_joined_line_to_have_passed(self):
        before = {"segments": [{**seg([], P5="PASS"), "lines": ["a"]}, {**seg([]), "lines": ["b"]}], "hashes": ["x", "y"]}
        self.assertEqual(qc.known({"lines": ["a", "b"], "from": 0, "to": 1}, before)["manual"], {})


class KeptCutTests(unittest.TestCase):
    def test_a_rerun_joins_but_never_splits(self):
        new = [{"lines": [n], "from": i * 10, "to": i * 10 + 9, "id": n} for i, n in enumerate("abc")]
        before = {"segments": [{"lines": ["a", "b"]}, {"lines": ["c"]}]}
        self.assertEqual([(s["id"], s["from"], s["to"]) for s in qc.keep_cuts(new, before)],
                         [("a+b", 0, 19), ("c", 20, 29)])


def pass_all(folder, report, frames="0-9"):
    for check in qc.ids_for(report):
        qc.mark(folder, "a", check, "pass", frames, "nothing wrong seen")


class GateTests(unittest.TestCase):
    def setUp(self):
        self.episodes = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.episodes)
        self.folder = self.episodes / "studio-x"
        self.folder.mkdir()
        self.video = self.folder / "v.mp4"
        self.video.write_bytes(b"video")
        auto = [{"check": c, "status": "PASS", "segments": [], "evidence": "whole video"} for c in qc.EVERY_RUN]
        self.report = {"run": 1, "video": str(self.video), "video_sha256": qc.sha(self.video), "props_sha256": "",
                       "unlocks": [], "auto": auto,
                       "segments": [{"id": "a", "lines": ["a"], "from": 0, "to": 9, "status": "new", "why": "",
                                     "manual": {}}]}
        qc.save(self.folder, self.report)

    def passed(self):
        pass_all(self.folder, self.report)
        return qc.read(self.folder / "qc" / "report.json")

    def test_an_unchecked_item_blocks_approval_phone_copy_and_upload(self):
        for act in (qc.gate, qc.approved_video, lambda f: qc.approve_video(f, True),
                    lambda f: qc.phone_copy(f, f / "phone.mp4"),
                    lambda f: qc.check_upload(self.video, self.episodes)):
            with self.assertRaisesRegex(ValueError, "not checked"):
                act(self.folder)

    def test_all_pass_opens_the_gate_and_upload_still_needs_approval(self):
        self.passed()
        self.assertEqual(qc.gate(self.folder).name, "v.mp4")
        self.assertEqual(qc.check_file(self.video, self.episodes), [self.folder])
        with self.assertRaisesRegex(ValueError, "not approved"):
            qc.check_upload(self.video, self.episodes)
        with self.assertRaisesRegex(ValueError, "Watch all"):
            qc.approve_video(self.folder, False)
        qc.approve_video(self.folder, True)
        self.assertEqual(qc.check_upload(self.video, self.episodes), [self.folder])

    def test_a_file_no_report_names_is_refused(self):
        self.passed()
        other = self.folder / "older.mp4"
        other.write_bytes(b"an earlier run")
        with self.assertRaisesRegex(ValueError, "exact file"):
            qc.check_file(other, self.episodes)

    def test_a_recorded_copy_is_accepted_while_its_report_passes(self):
        report = self.passed()
        copy = self.folder / "phone.mp4"
        copy.write_bytes(b"copy")
        report["copies"] = [qc.sha(copy)]
        qc.save(self.folder, report)
        self.assertEqual(qc.check_file(copy, self.episodes), [self.folder])
        qc.mark(self.folder, "a", "P5", "fail", "3", "ball over the face")
        with self.assertRaisesRegex(ValueError, "P5 FAIL"):
            qc.check_file(copy, self.episodes)

    def test_nothing_marks_several_at_once(self):
        for line, check in (("all", "P5"), ("a", "all"), ("a", "P5,P6"), ("a,b", "P5"), ("*", "P5")):
            with self.assertRaises(ValueError, msg=(line, check)):
                qc.mark(self.folder, line, check, "pass", "3", "nothing wrong seen")

    def test_a_verdict_needs_frames_inside_the_segment_and_a_note(self):
        for frames, note in (("", "nothing wrong seen"), ("all", "nothing wrong seen"), ("5-20", "nothing wrong seen"),
                             ("3", ""), ("3", "ok")):
            with self.assertRaises(ValueError, msg=(frames, note)):
                qc.mark(self.folder, "a", "P5", "pass", frames, note)

    def test_an_old_pass_without_evidence_and_a_missing_automatic_check_block(self):
        report = self.passed()
        del report["segments"][0]["manual"]["P5"]["frames"]
        report["auto"] = [a for a in report["auto"] if a["check"] != "SEAM"]
        items = " ".join(qc.open_items(report))
        self.assertIn("SEAM was not run", items)
        self.assertIn("not checked [a]: P5", items)

    def test_a_script_edit_after_the_run_blocks(self):
        self.passed()
        (self.folder / "script.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "script changed"):
            qc.gate(self.folder)

    def test_what_could_not_be_measured_must_be_seen(self):
        self.report["by_eye"] = True
        qc.save(self.folder, self.report)
        self.assertIn("Q2", qc.open_items(self.report)[0])
        pass_all(self.folder, self.report)
        self.assertEqual(qc.gate(self.folder).name, "v.mp4")

    def test_another_file_at_the_video_path_blocks(self):
        self.video.write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "not the one"):
            qc.gate(self.folder)


class RunTests(unittest.TestCase):
    """The run itself, with the renderer and ffmpeg stubbed."""

    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        (self.folder / "script.json").write_text("{}", encoding="utf-8")
        self.props = self.folder / "props.json"
        self.line = {"id": "a", "from": 0, "to": 9, "speaker": "mimi", "props": []}
        qc.write(self.props, {"cast": CAST, "script_sha256": "as prepared",
                              "timeline": {"durationInFrames": 10, "audio": "n.wav", "lines": [self.line]}})
        render = lambda props, seg, out: Path(out).write_bytes(b"seg")
        patches = {"render_range": render, "hashes": lambda v: ["h"] * 10, "steps": lambda v, c: {},
                   "splice": lambda files, audio, out, seconds: out.write_bytes(b"video"),
                   "sha": lambda p: Path(p).name}
        for name, fake in patches.items():
            patch = mock.patch.object(qc, name, fake)
            patch.start()
            self.addCleanup(patch.stop)

    def run_qc(self):
        return qc.build(self.folder, self.props, self.folder / "runs")

    def test_the_report_names_the_script_the_episode_was_prepared_from(self):
        self.assertEqual(self.run_qc()["script_sha256"], "as prepared")

    def test_a_mark_waits_for_a_run_and_the_lock_is_released(self):
        self.run_qc()
        with qc.only_writer(self.folder):
            with self.assertRaisesRegex(ValueError, "busy"):
                qc.mark_one(self.folder, "a", "P5", "fail", "3", "ball over face")
            with self.assertRaisesRegex(ValueError, "busy"):
                self.run_qc()
        qc.mark_one(self.folder, "a", "P5", "fail", "3", "ball over face")
        self.assertEqual(self.run_qc()["segments"][0]["manual"]["P5"]["status"], "FAIL")

    def test_a_held_object_no_line_lists_is_left_to_the_eye(self):
        self.line.update(rest={"pip": "holding"})
        qc.write(self.props, {"cast": CAST, "timeline": {"durationInFrames": 10, "audio": "n.wav", "lines": [self.line]}})
        self.assertTrue(self.run_qc()["by_eye"])

    def test_a_recorded_fail_can_be_passed_when_its_check_is_automatic_again(self):
        report = self.run_qc()
        report["segments"][0]["manual"]["Q2"] = {"status": "FAIL", "evidence": "two balls"}
        qc.save(self.folder, report)
        report = qc.mark_one(self.folder, "a", "Q2", "pass", "3", "one ball now")
        self.assertEqual(report["segments"][0]["manual"]["Q2"]["status"], "PASS")


@unittest.skipUnless(shutil.which("ffmpeg"), "needs ffmpeg")
class SpliceTests(unittest.TestCase):
    def test_spliced_frames_are_the_segments_frames(self):
        with tempfile.TemporaryDirectory() as d:
            d = Path(d)
            run = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)
            for n, src in ((1, "testsrc"), (2, "testsrc2")):
                run("-f", "lavfi", "-i", f"{src}=size=160x120:rate=30:duration=1", "-pix_fmt", "yuv420p", str(d / f"{n}.mp4"))
            run("-f", "lavfi", "-i", "sine=duration=1.5", str(d / "a.wav"))
            qc.splice([d / "1.mp4", d / "2.mp4"], d / "a.wav", d / "out.mp4", 2.0)
            self.assertEqual(qc.hashes(d / "out.mp4"), qc.hashes(d / "1.mp4") + qc.hashes(d / "2.mp4"))


@unittest.skipIf(audio is None, "needs numpy and soundfile")
class KeptVoiceTests(unittest.TestCase):
    def test_a_line_is_voiced_once_until_its_words_change(self):
        said = []

        def render(text, who, say=None):
            said.append(text)
            return np.full(4, len(said), dtype=np.float32), [[0.0, 0.1, "a"]]

        with tempfile.TemporaryDirectory() as d, mock.patch.object(audio, "render", render):
            first, again = audio.kept(d, "Hi.", "pip"), audio.kept(d, "Hi.", "pip")
            audio.kept(d, "Bye.", "pip")
        self.assertEqual(said, ["Hi.", "Bye."])
        self.assertEqual((first[0].tolist(), first[1]), (again[0].tolist(), again[1]))


class CheckListTests(unittest.TestCase):
    def test_every_table_row_of_the_render_check_is_judged(self):
        ids = qc.manual_ids()
        self.assertIn("P5", ids)
        self.assertIn("Q4", ids)
        self.assertNotIn("Q3", ids)


if __name__ == "__main__":
    unittest.main()
