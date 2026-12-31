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


class GateTests(unittest.TestCase):
    def setUp(self):
        self.folder = Path(tempfile.mkdtemp())
        self.addCleanup(shutil.rmtree, self.folder)
        video = self.folder / "v.mp4"
        video.write_bytes(b"video")
        self.report = {"run": 1, "video": str(video), "video_sha256": qc.sha(video), "props_sha256": "", "unlocks": [],
                       "auto": [{"check": "Q3", "status": "PASS", "segments": [], "evidence": "whole video"}],
                       "segments": [{"id": "a", "lines": ["a"], "from": 0, "to": 9, "status": "new", "why": "",
                                     "manual": {}}]}
        qc.save(self.folder, self.report)

    def test_an_unchecked_item_blocks_approval_and_the_phone_copy(self):
        for act in (qc.gate, qc.approved_video, lambda f: qc.approve_video(f, True),
                    lambda f: qc.phone_copy(f, f / "phone.mp4")):
            with self.assertRaisesRegex(ValueError, "not checked"):
                act(self.folder)

    def test_all_pass_opens_the_gate_and_approval_needs_the_watch(self):
        qc.mark(self.folder, "all", "all", "pass", "watched frames 0 to 9")
        self.assertEqual(qc.gate(self.folder).name, "v.mp4")
        with self.assertRaisesRegex(ValueError, "Watch all"):
            qc.approve_video(self.folder, False)
        with self.assertRaisesRegex(ValueError, "not approved"):
            qc.approved_video(self.folder)
        qc.approve_video(self.folder, True)
        self.assertEqual(qc.approved_video(self.folder).name, "v.mp4")

    def test_all_pass_does_not_wipe_a_fail(self):
        qc.mark(self.folder, "a", "P5", "fail", "ball over face at frame 3")
        qc.mark(self.folder, "all", "all", "pass", "looked")
        with self.assertRaisesRegex(ValueError, "P5 FAIL"):
            qc.gate(self.folder)

    def test_a_script_edit_after_the_run_blocks(self):
        qc.mark(self.folder, "all", "all", "pass", "looked")
        (self.folder / "script.json").write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "script changed"):
            qc.gate(self.folder)

    def test_what_could_not_be_measured_must_be_seen(self):
        self.report["by_eye"] = True
        qc.save(self.folder, self.report)
        self.assertIn("Q2", qc.open_items(self.report)[0])
        qc.mark(self.folder, "all", "all", "pass", "looked")
        self.assertEqual(qc.gate(self.folder).name, "v.mp4")

    def test_another_file_at_the_video_path_blocks(self):
        (self.folder / "v.mp4").write_bytes(b"other")
        with self.assertRaisesRegex(ValueError, "not the one"):
            qc.gate(self.folder)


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
