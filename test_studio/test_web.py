"""Tests for the local web API (scripts/studio_web.py). No LLM, voice or renderer is needed."""
import http.client
import importlib.util
import json
import socket
from pathlib import Path
import sys
import tempfile
import threading
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
spec = importlib.util.spec_from_file_location("studio_web", ROOT / "scripts/studio_web.py")
web = importlib.util.module_from_spec(spec)
spec.loader.exec_module(web)
studio = web.studio

DRAFT = {"title": "Brush Your Teeth", "description": "Pip shows why we brush.",
         "lines": [["hook", "pip", "Hello friends!", "Hello!", 0.5],
                   ["middle", "pip", "We brush our teeth morning and night.", "Brush twice!", 0.5],
                   ["end", "pip", "Bye bye!", "Bye!", 0.5]]}


def wait(app, timeout=5):
    end = time.time() + timeout
    while app.job and app.job.state == "running":
        if time.time() > end:
            raise AssertionError("job did not finish")
        time.sleep(0.02)
    return app.job.public()


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.cfg_path = self.tmp / "studio.test.json"
        self.cfg_path.write_text(json.dumps({
            "llm": {"base_url": "http://127.0.0.1:9/v1", "model": "auto"},
            "background": "demo/bg.png",
            "cast": {"pip": {"voice": "af_sky", "cx": 540, "bottom": 1560, "width": 520,
                             "rig": {"file": "demo/blob.png"}}}}), encoding="utf-8")
        self.out = self.tmp / "out"
        for p in (mock.patch.object(studio, "EPISODES", self.tmp / "episodes"),
                  mock.patch.object(web, "OUT", self.out)):
            p.start()
            self.addCleanup(p.stop)
        self.drive = self.tmp / "drive"
        self.planner = mock.Mock(return_value=json.loads(json.dumps(DRAFT)))
        gate = mock.patch.object(web.qc, "check_file")  # the fake renderer writes no QC report
        self.gate = gate.start()
        self.addCleanup(gate.stop)
        self.app = web.StudioApp(self.cfg_path, str(self.drive), render_runner=self.fake_render,
                                 planner=self.planner)

    def fake_render(self, name, job):
        self.out.mkdir(exist_ok=True)
        web.StudioApp.read_progress(job, "Rendered 50/100")
        (self.out / f"studio-{name}.mp4").write_bytes(b"fake mp4 bytes")

    def planned(self, topic="Why we brush our teeth"):
        job = self.app.plan(topic)
        done = wait(self.app)
        self.assertEqual(done["state"], "done", done)
        return job["name"]


class WebApiTests(Base):
    def test_auto_name(self):
        from datetime import datetime
        now = datetime(2026, 12, 25, 13, 10)
        self.assertEqual(web.auto_name("Pip teaches: why we BRUSH teeth!", now), "pip-teaches-why-we-1225-1310")
        self.assertEqual(web.auto_name("দাঁত ব্রাশ", now), "video-1225-1310")
        taken = {"video-1225-1310"}
        self.assertEqual(web.auto_name("দাঁত", now, taken.__contains__), "video-1225-1310-2")
        self.assertTrue(studio.SLUG.fullmatch(web.auto_name("x" * 200, now)))

    def test_plan_saves_episode_unapproved(self):
        name = self.planned()
        self.planner.assert_called_once()
        self.assertEqual(self.planner.call_args.args[1], "Why we brush our teeth")
        ep = self.app.episode(name)
        self.assertEqual(ep["title"], "Brush Your Teeth")
        self.assertEqual([r["text"] for r in ep["lines"]][0], "Hello friends!")
        self.assertFalse(ep["approved"])
        self.assertEqual(ep["errors"], [])

    def test_plan_rejects_empty_topic_and_bad_name(self):
        with self.assertRaises(web.ApiError):
            self.app.plan("   ")
        with self.assertRaises(web.ApiError):
            self.app.plan("fine topic", "../etc")

    def test_render_needs_approval(self):
        name = self.planned()
        with self.assertRaises(web.ApiError) as e:
            self.app.render(name)
        self.assertEqual(e.exception.status, 409)

    def test_invalid_lines_are_saved_but_not_approved(self):
        name = self.planned()
        ep = self.app.episode(name)
        ep["lines"][0]["speaker"] = "nobody"
        ep["lines"][1]["caption"] = "x" * 80
        saved = self.app.save(name, {**ep, "approve": True})
        self.assertFalse(saved["approved"])
        self.assertTrue(any("nobody" in e for e in saved["errors"]))
        self.assertTrue(any("caption" in e for e in saved["errors"]))

    def test_edit_after_approval_withdraws_it(self):
        name = self.planned()
        ep = self.app.save(name, {**self.app.episode(name), "approve": True})
        self.assertTrue(ep["approved"])
        ep["lines"][0]["text"] = "Hi there!"
        self.assertFalse(self.app.save(name, {**ep, "approve": False})["approved"])
        # editing the file by hand also withdraws approval
        self.app.save(name, {**ep, "approve": True})
        script = studio.EPISODES / f"studio-{name}" / "script.json"
        script.write_text(script.read_text(encoding="utf-8").replace("Bye bye", "Bye now"), encoding="utf-8")
        self.assertFalse(self.app.approved(name))

    def test_rows_to_lines_fills_ids_and_captions(self):
        lines = self.app.rows_to_lines([{"speaker": "pip", "text": "Short line", "caption": "", "pause": "1"},
                                        {"id": "line-1", "speaker": "pip", "text": "Two", "pause": 0}])
        self.assertEqual(lines[0], ["line-1", "pip", "Short line", "Short line", 1.0])
        self.assertNotEqual(lines[1][0], "line-1")
        long = self.app.rows_to_lines([{"speaker": "pip", "text": "y" * 60, "caption": ""}])
        self.assertEqual(long[0][3], "")  # too long to copy; the validator reports it

    def test_pose_kept_only_for_pose_speakers(self):
        self.app.poses = {"pip": ["happy", "sad"]}
        lines = self.app.rows_to_lines([{"speaker": "pip", "text": "Hi", "pose": "sad"}])
        self.assertEqual(lines[0][5], "sad")
        self.app.poses = {}
        self.assertEqual(len(self.app.rows_to_lines([{"speaker": "pip", "text": "Hi", "pose": "sad"}])[0]), 5)

    def test_a_video_that_did_not_pass_the_gate_is_not_copied(self):
        self.gate.side_effect = ValueError("open")
        self.assertIsNone(self.app.copy_to_output("anything"))
        self.assertFalse(self.drive.exists() and any(self.drive.iterdir()))

    def test_render_and_copy_to_output_folder(self):
        name = self.planned()
        self.app.save(name, {**self.app.episode(name), "approve": True})
        self.app.render(name)
        job = wait(self.app)
        self.assertEqual(job["state"], "done", job)
        self.assertTrue(job["result"]["video"].startswith(f"/videos/studio-{name}.mp4"))
        self.assertTrue((self.drive / f"studio-{name}.mp4").is_file())
        text = (self.drive / f"studio-{name}.txt").read_text(encoding="utf-8")
        self.assertIn("Brush Your Teeth", text)
        self.assertIn("Pip shows why we brush.", text)
        # a second render keeps the first video instead of failing
        self.app.render(name)
        self.assertEqual(wait(self.app)["state"], "done")
        self.assertEqual(len(list((self.out / "old").glob("*.mp4"))), 1)

    def test_one_job_at_a_time(self):
        gate = threading.Event()
        self.app.planner = lambda *a: (gate.wait(5), json.loads(json.dumps(DRAFT)))[1]
        self.app.plan("first topic")
        with self.assertRaises(web.ApiError) as e:
            self.app.plan("second topic")
        self.assertEqual(e.exception.status, 409)
        gate.set()
        self.assertEqual(wait(self.app)["state"], "done")

    def test_planner_failure_is_reported(self):
        self.app.planner = mock.Mock(side_effect=web.urllib.error.URLError("refused"))
        self.app.plan("a topic")
        job = wait(self.app)
        self.assertEqual(job["state"], "failed")
        self.assertIn("Is it running", job["error"])

    def test_progress_parsing(self):
        job = web.Job("render", "x")
        web.StudioApp.read_progress(job, "Rendered 300/600, time remaining 4s")
        self.assertEqual(job.percent, 55)
        web.StudioApp.read_progress(job, "Encoded 600/600")
        self.assertEqual(job.percent, 98)

    def test_episode_list(self):
        name = self.planned()
        self.assertEqual(self.app.episodes()[0]["name"], name)


class OnScreenTests(Base):
    """Issue #14: the page can set who is on screen in a 16:9 line, and the speaker is always on."""

    def setUp(self):
        super().setUp()
        self.app.cfg = {**self.app.cfg, "cast": {"pip": {}, "mimi": {}, "tito": {}}}
        self.shows = {"hook": {"setting": "forest"}, "end": {"setting": "forest", "on": ["pip", "mimi"]}}
        self.lines = [["hook", "mimi", "Hi!", "Hi!", 0.5], ["end", "pip", "Bye!", "Bye!", 0.5]]

    def test_ticked_names_are_saved_and_the_speaker_is_added(self):
        self.app.apply_on(self.shows, [{"on": ["tito"]}, {"on": ["pip", "tito", "tito"]}], self.lines)
        self.assertEqual(self.shows["hook"]["on"], ["mimi", "tito"])
        self.assertEqual(self.shows["end"]["on"], ["pip", "tito"])

    def test_unknown_names_are_dropped_and_nothing_ticked_removes_on(self):
        self.app.apply_on(self.shows, [{"on": ["nobody"]}, {"on": []}], self.lines)
        self.assertEqual(self.shows["hook"], {"setting": "forest"})
        self.assertNotIn("on", self.shows["end"])

    def test_a_row_without_on_leaves_the_shot_alone(self):
        self.app.apply_on(self.shows, [{}, {}], self.lines)
        self.assertEqual(self.shows["end"]["on"], ["pip", "mimi"])

    def test_the_page_is_told_whether_the_frame_is_wide(self):
        self.assertIs(self.app.info()["wide"], False)


class WebHttpTests(Base):
    """The same app behind the real HTTP server, checking the localhost guards."""

    def setUp(self):
        super().setUp()
        quiet = mock.patch.object(web.Handler, "log_message", lambda *a: None)
        quiet.start()
        self.addCleanup(quiet.stop)
        self.server = web.make_server(self.app, 0)
        self.port = self.server.server_address[1]
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def request(self, method, path, body=None, headers=None):
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        h = {"Host": f"127.0.0.1:{self.port}"}
        if body is not None:
            h["Content-Type"] = "application/json"
        h.update(headers or {})
        conn.request(method, path, None if body is None else json.dumps(body), h)
        res = conn.getresponse()
        data = res.read()
        conn.close()
        return res.status, data, res

    def test_page_and_info(self):
        status, data, res = self.request("GET", "/")
        self.assertEqual(status, 200)
        self.assertIn(b"Make script", data)
        self.assertIn("default-src 'self'", res.getheader("Content-Security-Policy"))
        status, data, _ = self.request("GET", "/api/info")
        self.assertEqual(json.loads(data)["cast"][0]["id"], "pip")
        self.assertNotIn(b"Bearer", data)

    def test_bound_to_loopback(self):
        self.assertEqual(self.server.server_address[0], "127.0.0.1")

    def test_foreign_host_refused(self):
        status, _, _ = self.request("GET", "/api/info", headers={"Host": "evil.example:80"})
        self.assertEqual(status, 403)

    def test_foreign_origin_and_form_posts_refused(self):
        status, _, _ = self.request("POST", "/api/plan", {"topic": "x"}, {"Origin": "https://evil.example"})
        self.assertEqual(status, 403)
        status, _, _ = self.request("POST", "/api/plan", None, {"Content-Type": "text/plain", "Content-Length": "2"})
        self.assertEqual(status, 403)
        self.planner.assert_not_called()

    def test_refusal_waits_for_the_request_body(self):
        # answering and closing with the body unread resets the connection on Windows (WinError 10053)
        with socket.create_connection(("127.0.0.1", self.port), timeout=5) as sock:
            sock.sendall(f"POST /api/plan HTTP/1.1\r\nHost: 127.0.0.1:{self.port}\r\n"
                         "Origin: https://evil.example\r\nContent-Length: 5\r\n\r\n".encode())
            sock.settimeout(0.3)
            with self.assertRaises(TimeoutError):
                sock.recv(100)
            sock.settimeout(5)
            sock.sendall(b"hello")
            self.assertIn(b" 403 ", sock.recv(100))

    def test_full_flow_over_http(self):
        origin = {"Origin": f"http://127.0.0.1:{self.port}"}
        status, data, _ = self.request("POST", "/api/plan", {"topic": "Why we brush our teeth"}, origin)
        self.assertEqual(status, 202)
        name = json.loads(data)["job"]["name"]
        wait(self.app)
        status, data, _ = self.request("POST", f"/api/episodes/{name}/render", {}, origin)
        self.assertEqual(status, 409)
        ep = json.loads(self.request("GET", f"/api/episodes/{name}")[1])
        status, data, _ = self.request("PUT", f"/api/episodes/{name}", {**ep, "approve": True}, origin)
        self.assertTrue(json.loads(data)["approved"])
        status, _, _ = self.request("POST", f"/api/episodes/{name}/render", {}, origin)
        self.assertEqual(status, 202)
        wait(self.app)
        status, data, res = self.request("GET", f"/videos/studio-{name}.mp4", headers={"Range": "bytes=0-3"})
        self.assertEqual((status, data, res.getheader("Content-Range")), (206, b"fake", "bytes 0-3/14"))

    def test_video_names_checked(self):
        for bad in ("/videos/..%2Fstudio.test.json", "/videos/other.mp4", "/static/../scripts/studio.py"):
            self.assertEqual(self.request("GET", bad)[0], 404, bad)


if __name__ == "__main__":
    unittest.main()
