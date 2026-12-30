# Studio web page

A small page on your own computer for making one Short without terminal commands or JSON:

1. Write what the video should teach and press **Make script**.
2. Read the lines. Change any word, speaker, pose, place (background), on-screen words or pause right there.
   In a 16:9 episode each line also has a tick box per character for who is on screen; the speaker is always ticked.
3. Tick the safety check and press **Render video**. The page shows progress, then plays the video
   with its title and description ready to copy.

Nothing renders until the lines have been shown and saved with approval. If a line or the title
changes after that, the approval is withdrawn and the next Render saves and checks it again. The
page and the planner use the same channel profile and limits as `scripts/studio.py`.

## Start it

The studio must already work from the terminal (see [Independent studio workflow](STUDIO-WORKFLOW.md)):
`studio.py ping` answers and `studio.py render` makes a video.

Make a desktop icon once, from the repository folder in PowerShell. Use your own settings file and,
if your LLM router needs a key, the file that holds it:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\make-studio-shortcut.ps1 -Config studio.local.json -KeyFile C:\path\to\llm.key
```

Optional settings, passed the same way:

| Setting | What it does |
| --- | --- |
| `-LlmAppId` | Windows app ID of a router to start when its port is closed, e.g. a FreeLLMAPI Store app (`Get-StartApps` lists IDs). |
| `-LlmPort` | The router's port, default `31415`. |
| `-Port` | The page's port, default `8765`. |
| `-OutputDir` | A folder that receives a copy of every finished video, e.g. a Google Drive for desktop folder. |

Double-click **US Shorts Studio** on the desktop. The page opens in its own window (Microsoft Edge
app mode; the default browser if Edge is missing) at `http://127.0.0.1:8765/`. The server runs in a
minimised PowerShell window on the taskbar, **US Shorts Studio server - close to stop**. Closing the
page leaves the server running, and the icon then just opens the page again. Run `scripts\make-studio-shortcut.ps1`
again with other settings to replace the icon. To start without an icon:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts\studio-web.ps1 -Config studio.local.json
```

The output folder can also be set in the settings file:

```json
"web": {"output_dir": "G:\\My Drive\\Shorts"}
```

For each video it receives `studio-<name>.mp4`, `studio-<name>.txt` (title, description and tags as
plain text, to paste into YouTube on a phone) and `studio-<name>.json` (the metadata). No Google
API or sign-in is used; Google Drive for desktop syncs the folder.

## What stays on the computer

- The server listens on `127.0.0.1` only and refuses requests whose `Host` is not `127.0.0.1` or
  `localhost` with its port, so other devices and web pages cannot use it.
- Changes need `Content-Type: application/json` and, when the browser sends an `Origin`, this
  page's own origin. A page on another site cannot post to the studio.
- The LLM key is read by the launcher into that PowerShell window's environment. It is never
  written to a file, printed, sent to the page or passed to the render step.
- Episodes stay in `src/private/episodes/` and videos in `out/`, both ignored by Git. A re-render
  moves the earlier video to `out/old/` instead of deleting it.

## JSON API

Other local tools (for example an assistant skill) can drive the same steps. All bodies are JSON.
Long steps run as one background job at a time; poll `GET /api/job`.

| Method and path | Body | Answer |
| --- | --- | --- |
| `GET /api/info` | | cast with pose names, background names, default background, audience, line limits, output folder, `wide` (16:9), current job |
| `POST /api/plan` | `{"topic": "...", "name": "optional-slug"}` | `202 {"job": ...}`; when done, `job.result` is the episode |
| `GET /api/job` | | `{"job": {"kind", "name", "state": "running/done/failed", "stage", "percent", "error", "notes", "result", "log"}}` |
| `GET /api/episodes` | | recent episodes `{name, title, video}` |
| `GET /api/episodes/<name>` | | `{name, title, description, lines, approved, errors, video}` |
| `PUT /api/episodes/<name>` | `{title, description, lines, approve}` | the saved episode, with `errors`; `approved` is true only when `approve` was true and there are no errors |
| `POST /api/episodes/<name>/render` | `{}` | `202 {"job": ...}`; `409` unless the current lines are approved |
| `GET /videos/studio-<name>.mp4` | | the video (supports `Range`) |

Each line is `{"id", "speaker", "text", "caption", "pause", "pose"?, "background"?, "on"?}`; `on` (16:9,
`wide` in `/api/info`) is who is drawn during the line and is saved to that line's shot, with the speaker
added and unknown names dropped; an empty list removes it. `background`
is a name from the library in [Backgrounds per line](BACKGROUNDS.md). An empty caption becomes the
spoken text when it fits the caption limit. The video shows the spoken text either way; the caption
only marks key words with `*stars*`. A caller must show every line to the person before it
sends `"approve": true`; the approval is tied to the saved `script.json` (lines and shot list).

## Limits

- One job at a time. The page runs where the renderer runs; it is not meant to be opened from a
  phone or another computer.
- The cast and poses come from the settings file chosen at start. Restart the studio after
  changing it.
- Remotion, Kokoro and ffmpeg must be installed as for `studio.py render`. The page shows their
  last messages under **Details** when a render stops.
