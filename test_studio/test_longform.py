"""Long-form 16:9 episodes: length, frame size, wide art, who is on screen and where they stand."""
import json
from pathlib import Path
import tempfile
import unittest
from unittest import mock

import test_story
from test_story import CAST, LIB, draft, shot, story, studio

LONG = "config/channels/example-kids-long/profile.json"
SHORT = "config/channels/example-kids/profile.json"


def lines(n):
    return {"title": "T", "description": "D",
            "lines": [[f"l{i}", "ducky", "Hello.", "Hello", 1] for i in range(n)]}


class LengthAndFrameTests(unittest.TestCase):
    def test_35_lines_pass_long_form_and_still_fail_a_short(self):
        long = studio.load_profile({"channel_profile": LONG})
        short = studio.load_profile({"channel_profile": SHORT})
        self.assertEqual(studio.episode_errors(lines(35), CAST, long["format"]), [])
        self.assertTrue(studio.episode_errors(lines(35), CAST, short["format"]))

    def test_the_profile_picks_the_frame(self):
        self.assertEqual(studio.load_profile({"channel_profile": LONG})["frame"], "16x9")
        self.assertEqual(studio.load_profile({"channel_profile": SHORT})["frame"], "9x16")
        self.assertEqual(studio.load_profile({})["frame"], "9x16")


class WideArtTests(unittest.TestCase):
    DATA = draft(("Look.", shot(objects=["red ball", "bridge"])))

    def test_art_without_a_wide_version_is_new_in_16x9(self):
        absent = story.missing(self.DATA, CAST, story.for_frame(LIB, "16x9"))
        self.assertEqual(len(absent), 2, absent)  # painting and ball; the bridge is on the painting
        self.assertIn("background", absent[0])
        self.assertIn("red ball", absent[1])

    def test_wide_art_replaces_the_file_and_the_position(self):
        lib = {"backgrounds": [{**LIB["backgrounds"][0], "wide": "backgrounds/riverbank-wide.png"}],
               "props": [{**LIB["props"][0], "wide": {"cx": 900, "bottom": 920, "width": 120}}]}
        wide = story.for_frame(lib, "16x9")
        self.assertEqual(story.missing(self.DATA, CAST, wide), [])
        self.assertEqual(wide["backgrounds"][0]["file"], "backgrounds/riverbank-wide.png")
        self.assertEqual(wide["props"][0]["cx"], 900)

    def test_shorts_use_the_library_as_it_is(self):
        self.assertEqual(story.for_frame(LIB, "9x16"), LIB)


class OnScreenTests(unittest.TestCase):
    def errors(self, on):
        return " ".join(story.shows_errors(draft(("Hi.", shot(on=on))), CAST, LIB))

    def test_the_speaker_must_be_on_screen(self):
        self.assertEqual(self.errors(["ducky", "mimi"]), "")
        self.assertIn("speaks", self.errors(["mimi"]))

    def test_on_lists_known_cast_members(self):
        self.assertIn("on is", self.errors(["ducky", "shark"]))
        self.assertIn("on is", self.errors([]))
        self.assertIn("on is", self.errors("ducky"))

    def test_at_most_four(self):
        cast = dict.fromkeys(("ducky", "a", "b", "c", "d"), {})
        data = draft(("Hi.", shot(on=list(cast))))
        self.assertIn("on is", " ".join(story.shows_errors(data, cast, LIB)))

    def test_each_line_carries_who_is_on_screen(self):
        data = draft(("Hi.", shot(on=["ducky"])))
        line = story.add_shots({"lines": [{"id": "l0"}]}, data["shows"], CAST, LIB, {"riverbank": "r"})["lines"][0]
        self.assertEqual(line["on"], ["ducky"])


RIG = {"default_pose": "standing", "poses": {
    "standing": {"w": 500, "h": 700, "face": [250, 200, 1]},
    "pointing": {"w": 900, "h": 700, "face": [250, 200, 1]}}}


class StandingPlaceTests(unittest.TestCase):
    RIGS = {"ducky": RIG, "bruno": RIG}

    def errors(self, ducky=(500, 900), bruno=(1300, 900), pose=None, frame="16x9"):
        data = draft(("Hi.", shot()))
        if pose:
            data["lines"][0].append(pose)
        cast = {k: {"cx": cx, "bottom": bottom, "width": 300}
                for k, (cx, bottom) in (("ducky", ducky), ("bruno", bruno))}
        return " ".join(studio.frame_errors(data, cast, self.RIGS, frame))

    def test_well_spaced_characters_pass(self):
        self.assertEqual(self.errors(), "")

    def test_neighbours_may_not_overlap(self):
        self.assertIn("overlap", self.errors(bruno=(700, 900)))

    def test_the_pose_a_line_uses_counts(self):
        self.assertIn("overlap", self.errors(bruno=(880, 900), pose="pointing"))
        self.assertEqual(self.errors(bruno=(880, 900)), "")

    def test_nobody_leaves_the_frame(self):
        self.assertIn("outside", self.errors(bruno=(1850, 900)))

    def test_standing_characters_share_the_ground_line(self):
        self.assertIn("ground", self.errors(bruno=(1300, 960)))

    def test_shorts_are_not_checked(self):
        self.assertEqual(self.errors(bruno=(500, 1420), frame="9x16"), "")


FLAP_RIG = {"default_pose": "flying", "poses": {
    "flying": {"w": 500, "h": 500, "face": [250, 200, 1], "flap": ["wide"]},
    "wide": {"w": 900, "h": 500, "face": [450, 200, 1]}}}


class ShownPictureTests(unittest.TestCase):
    """Every picture Story.tsx can show during a line is checked, not only the line's own pose."""

    def errors(self, rigs, cx, speaker="ducky", pose=None, idle=True):
        data = draft(("Hi.", shot(on=sorted({speaker, "bruno"}))))
        data["lines"][0][1] = speaker
        if pose:
            data["lines"][0].append(pose)
        cast = {k: {"cx": x, "bottom": 900, "width": 300, "idle_default": idle} for k, x in cx.items()}
        return " ".join(studio.frame_errors(data, cast, rigs, "16x9"))

    def test_classic_rigs_are_refused_in_16x9(self):
        self.assertIn("pose rig", self.errors({"ducky": RIG}, {"ducky": 500, "bruno": 1300}))

    def test_a_listener_is_checked_with_its_flap_frames(self):
        rigs = {"ducky": RIG, "bruno": FLAP_RIG}
        self.assertIn("outside", self.errors(rigs, {"ducky": 800, "bruno": 250}))

    def test_the_speaker_is_checked_back_in_its_default_pose_in_the_pause(self):
        rigs = {"ducky": {**RIG, "default_pose": "pointing"}, "bruno": RIG}
        self.assertIn("outside", self.errors(rigs, {"ducky": 200, "bruno": 1300}, pose="standing"))

    def test_a_tilted_flap_frame_is_checked_as_it_is_drawn(self):
        # issue #13: framePlace turns a flap frame by the pose's rot minus the frame's; the box must grow with it
        tilted = {"default_pose": "flying", "poses": {
            "flying": {"w": 500, "h": 500, "face": [250, 200, 1], "rot": 0, "flap": ["up"]},
            "up": {"w": 500, "h": 500, "face": [250, 200, 1], "rot": -30}}}
        flat = {**tilted, "poses": {**tilted["poses"], "up": {**tilted["poses"]["up"], "rot": 0}}}
        c = {"cx": 960, "bottom": 600, "width": 300}
        a, b = studio._box(tilted, "flying", c, "up"), studio._box(flat, "flying", c, "up")
        self.assertLess(a[0], b[0])
        self.assertGreater(a[2], b[2])
        self.assertGreater(a[3], b[3])

    def test_a_perch_branch_counts_as_part_of_the_character(self):
        # issue #13: the owl's branch is wider than the owl; a neighbour may not cross it
        owl = {"default_pose": "standing", "perch": {"file": "branch.png", "cx": 250, "cy": 690, "w": 1500, "h": 120},
               "poses": {"standing": {"w": 500, "h": 700, "face": [250, 200, 1]}}}
        rigs = {"ducky": owl, "bruno": RIG}
        self.assertEqual(self.errors({"ducky": RIG, "bruno": RIG}, {"ducky": 700, "bruno": 1250}), "")
        self.assertIn("overlap", self.errors(rigs, {"ducky": 700, "bruno": 1250}))

    def test_the_camera_push_keeps_a_margin(self):
        self.assertIn("outside", self.errors({"ducky": RIG, "bruno": RIG}, {"ducky": 160, "bruno": 1300}))


class ProfileInPipelineTests(unittest.TestCase):
    setUp, render = test_story.PipelineTests.setUp, test_story.PipelineTests.render  # borrowed, so its tests do not run twice

    def test_a_short_may_not_render_as_long_as_a_long_form_episode(self):
        with self.assertRaisesRegex(ValueError, "lines must be"):
            self.render(draft(*[("Hi.", shot())] * 35))

    def test_recast_puts_the_new_speaker_on_screen(self):
        data = draft(*[("Hi.", shot(on=["ducky", "mimi"]))] * 3)
        studio.save_episode("bird", data)
        with mock.patch.object(studio, "ROOT", self.root):
            studio.recast({"cast": CAST}, "bird", "bird2", "bruno")
        saved = studio.read_json(studio.EPISODES / "studio-bird2/script.json")
        self.assertEqual(saved["shows"]["l0"]["on"], ["bruno", "mimi"])
        self.assertEqual(story.shows_errors(saved, CAST, LIB), [])

    def test_the_planner_is_told_about_the_long_form(self):
        long = studio.load_profile({"channel_profile": LONG})
        prompt = studio.plan_prompt({"cast": CAST}, long)
        self.assertIn("landscape", prompt)
        self.assertIn('"on"', prompt)
        self.assertNotIn("Short", prompt)
        with mock.patch.object(studio, "chat", return_value=('{}', "m")) as chat, \
                mock.patch.object(studio, "save_raw_reply"), self.assertRaises(ValueError):
            studio.plan({"cast": CAST, "llm": {}}, "x", long, retries=0)
        self.assertGreaterEqual(chat.call_args.kwargs["max_tokens"], 8000)


class GlideWidthTests(unittest.TestCase):
    def test_a_wide_prop_keeps_its_flying_size_in_proportion(self):
        lib = {"backgrounds": [], "props": [{"name": "bird", "width": 200, "flying_width": 300,
                                             "wide": {"cx": 1, "bottom": 2, "width": 100}}]}
        self.assertEqual(story.for_frame(lib, "16x9")["props"][0]["flying_width"], 150)


class ShortCapTests(unittest.TestCase):
    def load(self, **profile):
        with tempfile.NamedTemporaryFile("w", suffix=".json", dir=studio.ROOT, delete=False) as f:
            json.dump({"id": "x", "made_for_kids": True, "category_id": "27", **profile}, f)
        try:
            return studio.load_profile({"channel_profile": Path(f.name).name})
        finally:
            Path(f.name).unlink()

    def test_a_short_profile_cannot_ask_for_more_than_16_lines(self):
        with self.assertRaisesRegex(ValueError, "16"):
            self.load(format={"max_lines": 17})
        self.assertEqual(self.load(format={"max_lines": 16})["format"]["max_lines"], 16)
        self.assertEqual(self.load(frame="16x9", format={"max_lines": 40})["format"]["max_lines"], 40)


class BottomAndCastTests(unittest.TestCase):
    def errors(self, cast, rigs, on):
        return " ".join(studio.frame_errors(draft(("Hi.", shot(on=on))), cast, rigs, "16x9"))

    def test_the_camera_push_cuts_the_bottom_edge_too(self):
        def flying(bottom):  # a flying character has no ground line to hold it up
            return self.errors({"ducky": {"cx": 500, "bottom": bottom, "width": 300}}, {"ducky": FLAP_RIG}, ["ducky"])
        self.assertIn("outside", flying(1075))
        self.assertEqual(flying(1071), "")

    def test_someone_never_on_screen_needs_no_ground_line(self):
        cast = {"ducky": {"cx": 500, "bottom": 900, "width": 300}, "bruno": {"cx": 1300, "bottom": 1420, "width": 300}}
        self.assertEqual(self.errors(cast, {"ducky": RIG, "bruno": RIG}, ["ducky"]), "")


if __name__ == "__main__":
    unittest.main()
