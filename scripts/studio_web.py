"""Local web page and JSON API for the studio: topic -> script -> review -> render -> video.

Listens on 127.0.0.1 only. The page and any local agent (for example an assistant skill) use the
same JSON API, documented in docs/STUDIO-WEB.md. Nothing renders until the lines have been saved
with "approve": true, which the page does only after showing every line to the person.

Run:  .venv-voice\\Scripts\\python.exe scripts/studio_web.py --config studio.local.json
"""
import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit
import webbrowser

sys.path.insert(0, str(Path(__file__).resolve().parent))
import qc  # noqa: E402
import studio  # noqa: E402

ROOT = studio.ROOT
WEB = ROOT / "web"
OUT = ROOT / "out"
STATIC = {"app.js": "text/javascript; charset=utf-8", "style.css": "text/css; charset=utf-8"}
VIDEO_NAME = re.compile(r"studio-[a-z0-9][a-z0-9-]{0,47}\.mp4\Z")
MAX_BODY = 256 * 1024
MAX_TOPIC = 500
PROGRESS = re.compile(r"\b(Rendered|Encoded)\s+(\d+)\s*/\s*(\d+)")


class ApiError(Exception):
    def __init__(self, message, status=400, errors=None):
        super().__init__(message)
        self.status = status
        self.errors = errors or []


def check_name(name):
    if not isinstance(name, str) or not studio.SLUG.fullmatch(name):
        raise ApiError("Episode name must be 1-48 lowercase letters, digits or hyphens.")
    return name


def auto_name(topic, now=None, taken=lambda n: False):
    """A readable, unique episode name from the topic, e.g. brush-teeth-1225-1310."""
    words = re.findall(r"[a-z0-9]+", topic.lower())
    stem = "-".join(words[:4])[:28].strip("-") or "video"
    base = f"{stem}-{(now or datetime.now()).strftime('%m%d-%H%M')}"
    name, n = base, 2
    while taken(name):
        name, n = f"{base}-{n}", n + 1
    return name


class Job:
    def __init__(self, kind, name):
        self.kind, self.name = kind, name
        self.id = f"{kind}-{name}-{int(time.time() * 1000)}"
        self.state, self.stage, self.percent = "running", "Starting", 0
        self.error, self.result, self.notes, self.log = None, None, [], []

    def add_log(self, line):
        line = line.strip()
        if line:
            self.log = (self.log + [line[:300]])[-200:]

    def public(self):
        return {"id": self.id, "kind": self.kind, "name": self.name, "state": self.state,
                "stage": self.stage, "percent": self.percent, "error": self.error,
                "notes": self.notes, "result": self.result, "log": self.log[-40:]}


class StudioApp:
    """The API core. HTTP-free so tests and other callers can use it directly."""

    def __init__(self, config_path=None, output_dir=None, render_runner=None, planner=None):
        self.config_path = config_path
        self.cfg = studio.load_config(config_path)
        self.profile = studio.load_profile(self.cfg)
        self.poses = studio.cast_poses(self.cfg["cast"])
        self.backgrounds = studio.list_backgrounds(self.cfg)
        web = self.cfg.get("web") if isinstance(self.cfg.get("web"), dict) else {}
        self.output_dir = output_dir or web.get("output_dir") or ""
        self.render_runner = render_runner or self.run_render
        self.planner = planner or studio.plan
        self.lock = threading.Lock()
        self.job = None

    # ---------- info and jobs

    def info(self):
        return {"cast": [{"id": k, "poses": self.poses.get(k, [])} for k in self.cfg["cast"]],
                "backgrounds": self.backgrounds, "default_background": self.cfg.get("background", ""),
                "audience": self.profile["audience"], "language": self.profile["language"],
                "format": self.profile["format"], "output_dir": self.output_dir,
                "wide": self.profile.get("frame") == "16x9",
                "job": self.job.public() if self.job else None}

    def job_status(self):
        return self.job.public() if self.job else None

    def start_job(self, kind, name, work):
        with self.lock:
            if self.job and self.job.state == "running":
                raise ApiError("Wait until the current " + self.job.kind + " has finished.", 409)
            job = self.job = Job(kind, name)
        threading.Thread(target=self._run_job, args=(job, work), daemon=True).start()
        return job.public()

    def _run_job(self, job, work):
        try:
            job.result = work(job)
            job.state, job.stage, job.percent = "done", "Done", 100
        except Exception as e:  # reported to the page; the server keeps running
            job.state, job.error = "failed", friendly_error(e)
            if not job.log or job.log[-1] != job.error:
                job.add_log(job.error)
            if not isinstance(e, (ValueError, ApiError, OSError, urllib.error.URLError)):
                traceback.print_exc()

    def busy_with(self, name):
        return self.job and self.job.state == "running" and self.job.name == name

    # ---------- episodes

    def folder(self, name):
        return studio.EPISODES / studio.safe_slug(check_name(name))

    def exists(self, name):
        return self.folder(name).exists()

    def plan(self, topic, name=None):
        if not isinstance(topic, str) or not 1 <= len(topic.strip()) <= MAX_TOPIC:
            raise ApiError(f"Describe the video in 1 to {MAX_TOPIC} characters.")
        topic = topic.strip()
        name = check_name(name) if name else auto_name(topic, taken=self.exists)
        if self.exists(name):
            raise ApiError("An episode with that name already exists.", 409)

        def work(job):
            job.stage, job.percent = "Writing the script", 10
            data = self.planner(self.cfg, topic, self.profile)
            studio.save_episode(name, data)
            return self.episode(name)
        return self.start_job("plan", name, work)

    def episode(self, name):
        folder = self.folder(name)
        if not (folder / "script.json").is_file():
            raise ApiError("No such episode.", 404)
        script = studio.read_json(folder / "script.json")
        meta = studio.read_json(folder / "metadata.json") if (folder / "metadata.json").is_file() else {}
        rows = []
        shows = script.get("shows") or {}
        for line in script.get("lines", []):
            row = {"id": line[0], "speaker": line[1], "text": line[2], "caption": line[3], "pause": line[4]}
            if isinstance(shows.get(line[0]), dict) and "on" in shows[line[0]]:
                row["on"] = shows[line[0]]["on"]
            if studio.line_pose(line):
                row["pose"] = line[5]
            if studio.line_background(line):
                row["background"] = line[6]
            rows.append(row)
        return {"name": name, "title": meta.get("title", ""), "description": meta.get("description", ""),
                "lines": rows, "approved": self.approved(name), "errors": self.errors(name),
                "video": self.video_url(name), "folder": rel(folder)}

    def episodes(self, limit=30):
        if not studio.EPISODES.is_dir():
            return []
        found = []
        for d in studio.EPISODES.iterdir():
            name = d.name[len("studio-"):]
            if d.is_dir() and d.name.startswith("studio-") and studio.SLUG.fullmatch(name) \
                    and (d / "script.json").is_file():
                meta = d / "metadata.json"
                title = studio.read_json(meta).get("title", "") if meta.is_file() else ""
                found.append((d.stat().st_mtime, {"name": name, "title": title, "video": self.video_url(name)}))
        return [e for _, e in sorted(found, key=lambda x: -x[0])[:limit]]

    def rows_to_lines(self, rows):
        if not isinstance(rows, list):
            raise ApiError("lines must be a list.")
        used, lines = set(), []
        max_cap = self.profile["format"]["max_caption_chars"]
        for n, row in enumerate(rows, 1):
            if not isinstance(row, dict):
                raise ApiError(f"Line {n} is not a row.")
            ident = row.get("id")
            if not isinstance(ident, str) or not studio.SLUG.fullmatch(ident) or ident in used:
                ident = f"line-{n}"
                while ident in used:
                    ident += "x"
            used.add(ident)
            text = str(row.get("text", "")).strip()
            caption = str(row.get("caption", "")).strip()
            if not caption and len(text) <= max_cap:
                caption = text
            try:
                pause = float(row.get("pause", 0.5))
            except (TypeError, ValueError):
                pause = -1  # reported by the validator
            line = [ident, row.get("speaker"), text, caption, pause]
            pose = row.get("pose")
            if pose and self.poses.get(row.get("speaker")):
                line.append(pose)
            background = row.get("background")
            if background:  # an unknown name is kept so the validator can report it
                line += [None] * (6 - len(line)) + [background]
            lines.append(line)
        return lines

    def apply_on(self, shows, rows, lines):
        """Who is on screen in each line (a 16:9 shot's "on", issue #14). The speaker is always on; an
        unknown name is dropped; an empty list removes "on", so everyone is drawn."""
        if not isinstance(shows, dict) or not isinstance(rows, list):
            return
        for row, line in zip(rows, lines):
            if not isinstance(row, dict) or "on" not in row or not isinstance(shows.get(line[0]), dict):
                continue
            on = row["on"] if isinstance(row["on"], list) else []
            on = [c for c in dict.fromkeys(on) if c in self.cfg["cast"]]
            if on and line[1] in self.cfg["cast"] and line[1] not in on:
                on.insert(0, line[1])
            if on:
                shows[line[0]]["on"] = on
            else:
                shows[line[0]].pop("on", None)

    def save(self, name, payload):
        """Save the edited title, description and lines. Approve only a valid script."""
        if not isinstance(payload, dict):
            raise ApiError("Send a JSON object.")
        if self.busy_with(name):
            raise ApiError("This episode is being worked on; wait until it finishes.", 409)
        folder = self.folder(name)
        if not (folder / "script.json").is_file():
            raise ApiError("No such episode.", 404)
        lines = self.rows_to_lines(payload.get("lines"))
        meta_path = folder / "metadata.json"
        meta = studio.read_json(meta_path) if meta_path.is_file() else {}
        meta["title"] = str(payload.get("title", "")).strip()
        meta["description"] = str(payload.get("description", "")).strip()
        script = studio.read_json(folder / "script.json")  # keeps the shot list
        self.apply_on(script.get("shows"), payload.get("lines"), lines)
        studio.write_json(folder / "script.json", {**script, "lines": lines})
        studio.write_json(meta_path, meta)
        errors = self.errors(name)
        review = folder / "review.json"
        if payload.get("approve") is True and not errors:
            studio.record_approval(folder)
        elif review.exists():
            review.unlink()
        return self.episode(name)

    def errors(self, name):
        folder = self.folder(name)
        meta = studio.read_json(folder / "metadata.json") if (folder / "metadata.json").is_file() else {}
        data = {**meta, **studio.read_json(folder / "script.json")}
        return studio.episode_errors(data, self.cfg["cast"], self.profile["format"], self.poses, self.backgrounds) \
            + studio.metadata_errors(meta)

    def approved(self, name):
        return studio.approved(self.folder(name))

    # ---------- render and videos

    def video_path(self, name):
        return OUT / (studio.safe_slug(check_name(name)) + ".mp4")

    def video_url(self, name):
        p = self.video_path(name)
        return f"/videos/{p.name}?v={int(p.stat().st_mtime)}" if p.is_file() else None

    def render(self, name):
        if not self.exists(name):
            raise ApiError("No such episode.", 404)
        if not self.approved(name):
            raise ApiError("Review the lines and save them with approval before rendering.", 409)

        def work(job):
            out = self.video_path(name)
            if out.exists():  # keep the earlier render instead of refusing a re-render
                old = OUT / "old"
                old.mkdir(parents=True, exist_ok=True)
                out.replace(old / f"{out.stem}-{datetime.now().strftime('%Y%m%d-%H%M%S')}.mp4")
            self.render_runner(name, job)
            if not out.is_file():
                raise ValueError("The render finished but no video file was written.")
            job.stage, job.percent = "Copying", 99
            copied = self.copy_to_output(name)
            if copied:
                job.notes.append("Copied to " + copied)
            return self.episode(name)
        return self.start_job("render", name, work)

    def run_render(self, name, job):
        """Run `studio.py render` in a child process and turn its output into progress."""
        cmd = [sys.executable, str(ROOT / "scripts/studio.py")]
        if self.config_path:
            cmd += ["--config", str(self.config_path)]
        cmd += ["render", name]
        env = {k: v for k, v in os.environ.items() if k != "STUDIO_LLM_API_KEY"}  # render needs no key
        env.update(PYTHONUNBUFFERED="1", PYTHONIOENCODING="utf-8")
        job.stage, job.percent = "Making the voices", 5
        proc = subprocess.Popen(cmd, cwd=ROOT, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        buf = b""
        while True:
            chunk = proc.stdout.read1(4096) if hasattr(proc.stdout, "read1") else proc.stdout.read(4096)
            if not chunk:
                break
            buf += chunk
            *parts, buf = re.split(rb"[\r\n]", buf)
            for part in parts:
                self.read_progress(job, part.decode("utf-8", "replace"))
        if buf:
            self.read_progress(job, buf.decode("utf-8", "replace"))
        if proc.wait() != 0:
            last = [line for line in job.log if line.startswith("Studio stopped:")]
            raise ValueError(last[-1] if last else "The render stopped. Open the details for the last messages.")

    @staticmethod
    def read_progress(job, line):
        job.add_log(line)
        m = PROGRESS.search(line)
        if m:
            done, total = int(m.group(2)), max(int(m.group(3)), 1)
            if m.group(1) == "Rendered":
                job.stage, job.percent = "Drawing the frames", 20 + int(70 * done / total)
            else:
                job.stage, job.percent = "Saving the video", 90 + int(8 * done / total)
        elif "remotion render" in line or "render:story" in line:
            job.stage, job.percent = "Drawing the frames", max(job.percent, 20)

    def copy_to_output(self, name):
        """Copy the mp4 and a plain-text title/description file to the output folder, if one is set."""
        if not self.output_dir:
            return None
        folder = self.folder(name)
        try:  # an unchecked, failed or stale file does not leave this computer
            qc.check_file(self.video_path(name), folder.parent)
        except ValueError:
            return None
        dest = Path(self.output_dir).expanduser()
        dest.mkdir(parents=True, exist_ok=True)
        video = self.video_path(name)
        meta = studio.read_json(folder / "metadata.json")
        shutil.copyfile(video, dest / video.name)
        text = meta.get("title", "") + "\n\n" + meta.get("description", "") + "\n"
        if meta.get("tags"):
            text += "\nTags: " + ", ".join(meta["tags"]) + "\n"
        (dest / (video.stem + ".txt")).write_text(text, encoding="utf-8")
        studio.write_json(dest / (video.stem + ".json"), meta)
        return str(dest)


def rel(path):
    try:
        return str(path.relative_to(ROOT))
    except ValueError:
        return str(path)


def friendly_error(e):
    if isinstance(e, urllib.error.URLError) and not isinstance(e, urllib.error.HTTPError):
        return "Could not reach the script writer (the LLM at the configured address). Is it running?"
    if isinstance(e, urllib.error.HTTPError):
        return f"The script writer answered with an error ({e.code}). Check its key and limits."
    if isinstance(e, TimeoutError):
        return "The script writer took too long to answer. Try again."
    return str(e) or e.__class__.__name__


# ---------------------------------------------------------------- HTTP layer

class Handler(BaseHTTPRequestHandler):
    app = None        # set by make_server
    origins = set()   # allowed Host values, e.g. {"127.0.0.1:8765", "localhost:8765"}
    server_version = "StudioWeb/1"
    body_read = False  # one instance serves one request (HTTP/1.0)

    def log_message(self, fmt, *args):
        if not self.path.startswith("/api/job"):
            sys.stderr.write("%s %s\n" % (self.command, self.path.split("?")[0]))

    # ----- guards

    def host_ok(self):
        return self.headers.get("Host", "") in self.origins

    def write_ok(self):
        origin = self.headers.get("Origin")
        if origin is not None and urlsplit(origin).netloc not in self.origins:
            return False
        return self.headers.get("Content-Type", "").split(";")[0].strip() == "application/json"

    def body(self):
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = -1
        if not 0 <= size <= MAX_BODY:
            raise ApiError("Request too large.", 413)
        raw = self.rfile.read(size) if size else b"{}"
        self.body_read = True
        try:
            return json.loads(raw.decode("utf-8"))
        except (ValueError, UnicodeDecodeError):
            raise ApiError("Send valid JSON.")

    # ----- responses

    def drain(self):
        """Read a body nobody asked for. Closing with it unread resets the connection on Windows."""
        if self.body_read:
            return
        self.body_read = True
        try:
            left = min(int(self.headers.get("Content-Length", "0")), 4 * MAX_BODY)
            self.connection.settimeout(2)  # a client that sends less than it announced
            while left > 0:
                chunk = self.rfile.read(min(left, 65536))
                if not chunk:
                    break
                left -= len(chunk)
        except (ValueError, OSError):
            pass

    def send(self, status, body, ctype, extra=None):
        self.drain()
        self.send_response(status)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; base-uri 'none'; form-action 'none'")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def json(self, status, data):
        self.send(status, json.dumps(data, ensure_ascii=False).encode("utf-8"),
                  "application/json; charset=utf-8", {"Cache-Control": "no-store"})

    def fail(self, e):
        self.json(e.status, {"error": str(e), "errors": e.errors})

    # ----- routing

    def do_GET(self):
        self.route("GET")

    def do_HEAD(self):
        self.route("GET")

    def do_POST(self):
        self.route("POST")

    def do_PUT(self):
        self.route("PUT")

    def route(self, method):
        if not self.host_ok():
            return self.send(403, b"Forbidden", "text/plain")
        if method != "GET" and not self.write_ok():
            return self.json(403, {"error": "Requests must come from this page and send JSON.", "errors": []})
        path = urlsplit(self.path).path
        parts = [p for p in path.split("/") if p]
        app = self.app
        try:
            if method == "GET" and path == "/":
                return self.send(200, (WEB / "index.html").read_bytes(), "text/html; charset=utf-8",
                                 {"Cache-Control": "no-store"})
            if method == "GET" and len(parts) == 2 and parts[0] == "static" and parts[1] in STATIC:
                return self.send(200, (WEB / parts[1]).read_bytes(), STATIC[parts[1]], {"Cache-Control": "no-store"})
            if method == "GET" and len(parts) == 2 and parts[0] == "videos":
                return self.video(parts[1])
            if parts[:1] != ["api"]:
                raise ApiError("Not found.", 404)
            api = parts[1:]
            if method == "GET" and api == ["info"]:
                return self.json(200, app.info())
            if method == "GET" and api == ["job"]:
                return self.json(200, {"job": app.job_status()})
            if method == "POST" and api == ["plan"]:
                body = self.body()
                return self.json(202, {"job": app.plan(body.get("topic"), body.get("name") or None)})
            if method == "GET" and api == ["episodes"]:
                return self.json(200, {"episodes": app.episodes()})
            if len(api) == 2 and api[0] == "episodes":
                if method == "GET":
                    return self.json(200, app.episode(api[1]))
                if method == "PUT":
                    return self.json(200, app.save(api[1], self.body()))
            if method == "POST" and len(api) == 3 and api[0] == "episodes" and api[2] == "render":
                return self.json(202, {"job": app.render(api[1])})
            raise ApiError("Not found.", 404)
        except ApiError as e:
            self.fail(e)
        except (ValueError, OSError) as e:
            self.fail(ApiError(str(e)))

    def video(self, filename):
        if not VIDEO_NAME.fullmatch(filename):
            raise ApiError("Not found.", 404)
        path = OUT / filename
        if not path.is_file():
            raise ApiError("Not found.", 404)
        size = path.stat().st_size
        start, end, status = 0, size - 1, 200
        m = re.fullmatch(r"bytes=(\d*)-(\d*)", self.headers.get("Range", "").strip())
        if m and (m.group(1) or m.group(2)):
            if m.group(1):
                start = int(m.group(1))
                end = min(int(m.group(2)), size - 1) if m.group(2) else size - 1
            else:
                start = max(size - int(m.group(2)), 0)
            if start > end:
                self.send_response(416)
                self.send_header("Content-Range", f"bytes */{size}")
                self.end_headers()
                return
            status = 206
        length = end - start + 1
        self.send_response(status)
        self.send_header("Content-Type", "video/mp4")
        self.send_header("Accept-Ranges", "bytes")
        self.send_header("Content-Length", str(length))
        self.send_header("X-Content-Type-Options", "nosniff")
        if status == 206:
            self.send_header("Content-Range", f"bytes {start}-{end}/{size}")
        self.end_headers()
        if self.command == "HEAD":
            return
        with open(path, "rb") as f:
            f.seek(start)
            left = length
            while left > 0:
                chunk = f.read(min(1 << 20, left))
                if not chunk:
                    break
                try:
                    self.wfile.write(chunk)
                except (BrokenPipeError, ConnectionResetError):
                    return
                left -= len(chunk)


def edge_path():
    """Microsoft Edge on Windows, if installed (used to open the page as its own app window)."""
    if os.name != "nt":
        return None
    for base in (os.environ.get("ProgramFiles(x86)"), os.environ.get("ProgramFiles"), os.environ.get("LOCALAPPDATA")):
        if base:
            p = Path(base) / "Microsoft/Edge/Application/msedge.exe"
            if p.is_file():
                return p
    return None


def open_page(url, app_window=True):
    """Open the page in its own window (Edge app mode) when possible, else in the default browser."""
    edge = edge_path() if app_window else None
    if edge:
        try:
            subprocess.Popen([str(edge), "--app=" + url, "--window-size=960,1040"])
            return
        except OSError:
            pass
    webbrowser.open(url)


def make_server(app, port=8765):
    """Bind to 127.0.0.1 only. port=0 picks a free port (used by the tests)."""
    handler = type("BoundHandler", (Handler,), {"app": app, "origins": set()})
    server = ThreadingHTTPServer(("127.0.0.1", port), handler)
    real = server.server_address[1]
    handler.origins = {f"127.0.0.1:{real}", f"localhost:{real}"}
    return server


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", help="settings file instead of studio.local.json")
    parser.add_argument("--port", type=int, default=8765)
    parser.add_argument("--output-dir", help="copy finished videos and their text here (e.g. a Google Drive folder)")
    parser.add_argument("--no-browser", action="store_true")
    parser.add_argument("--browser-tab", action="store_true", help="open a tab in the default browser instead of an app window")
    args = parser.parse_args()
    if not 1024 <= args.port <= 65535:
        print("Studio stopped: --port must be 1024-65535.", file=sys.stderr)
        return 1
    url = f"http://127.0.0.1:{args.port}/"
    try:
        app = StudioApp(args.config, args.output_dir)
    except (ValueError, KeyError, TypeError, OSError) as e:
        print("Studio stopped:", e, file=sys.stderr)
        return 1
    try:
        server = make_server(app, args.port)
    except OSError:
        print("The studio page seems to be running already:", url)
        if not args.no_browser:
            open_page(url, not args.browser_tab)
        return 0
    print("Studio page:", url)
    print("Close this window (or press Ctrl+C) to stop it.")
    if app.output_dir:
        print("Finished videos are also copied to:", app.output_dir)
    if not args.no_browser:
        threading.Timer(0.8, open_page, args=(url, not args.browser_tab)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
