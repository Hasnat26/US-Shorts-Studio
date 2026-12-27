# Independent studio workflow

The studio runs from a terminal without ChatGPT or Claude. The optional planner uses the OpenAI-compatible chat completions interface. The local Kokoro voice generator writes audio and a lip-sync timeline; Remotion renders the vertical MP4. The included demo characters are placeholders; the channel's cast art is in [`characters/`](../characters/).

## Windows setup

Install Node.js 18+, Python 3.12, Git, ffmpeg and a working local Chromium/Remotion browser. In the repository root, use PowerShell.

```powershell
npm.cmd ci
py -3.12 -m venv .venv-voice
.\.venv-voice\Scripts\python.exe -m pip install -r requirements-voice.txt --extra-index-url https://download.pytorch.org/whl/cpu
Copy-Item config/studio.example.json studio.local.json
```

Edit `studio.local.json`. Set `llm.model` to the actual model ID served by your local OpenAI-compatible endpoint. The example assumes an Ollama-compatible server at `http://127.0.0.1:11434/v1`; install and start your chosen server separately. A local model requires disk space and RAM. The first Kokoro run may download model weights and requires an appropriate speech phonemizer on your platform. Review Remotion's licensing before commercial use.

For a remote free provider, set its HTTPS base URL, model ID and `allow_remote: true`. Set `STUDIO_LLM_API_KEY` in the current shell if required. To prefer certain models, add `"models": [...]` to `llm`: they are tried in order, then `model` (for example the router's `auto`). Never commit keys. Free quotas, retention and paid fallback depend on your provider; verify its free-only settings. The planner sends the topic, the character IDs and their pose names, the setting and prop names from `assets/library.json` (no pictures; background names when it lists no settings), and the profile's audience, language, story rules and length limits.

## Using FreeLLMAPI (free models)

To plan with a local FreeLLMAPI router, start from `config/studio.freellmapi.example.json` instead:

```powershell
Copy-Item config/studio.freellmapi.example.json studio.local.json
.\.venv-voice\Scripts\python.exe scripts/studio.py ping
```

A planned reply must include a shot list (`"shows"`) and 3 to 5 plain tags, saved in `metadata.json`; otherwise the problems go back to the model. Tags alone never fail a plan: after the retries the story is saved without them, with a warning.

`ping` sends one tiny request and prints which model answered. The planner checks every reply and
sends the exact problems back to the model up to two times (`--retries`). See
[Architecture](ARCHITECTURE.md) for the full pipeline.

## Channel profiles

A channel profile sets the audience, the story rules, stricter length limits and whether uploads are
declared made for kids. Copy `config/channels/example-kids/` or `config/channels/example-explainer/`
to `src/private/channels/<your-id>/`, edit both files, and set `channel_profile` in
`studio.local.json` to its `profile.json`. Then make its `voice.md` the one the YouTube skills read:

```powershell
.\.venv-voice\Scripts\python.exe scripts/studio.py channel --activate
```

Without `channel_profile`, the studio behaves as before: made for kids, ages 3 to 6, 3 to 8 lines.

## Checking drafts written by an agent or by hand

```powershell
.\.venv-voice\Scripts\python.exe scripts/studio.py import red-apple src/private/drafts/red-apple.json
.\.venv-voice\Scripts\python.exe scripts/studio.py validate red-apple
.\.venv-voice\Scripts\python.exe scripts/studio.py meta red-apple src/private/drafts/red-apple-meta.json
```

Each prints `OK ...`, or `INVALID` and one line per problem. The `studio-episode` and `studio-package`
skills run these for you.

## Own cast and assets

Keep original PNG cut-outs and backgrounds under `public/private/` (ignored by Git). [Pose-swap rigs](POSE-RIG.md) live under `assets/`, `src/private/` or `characters/` instead. In `studio.local.json`, set `background` to a path relative to `public/`, and replace the demo `cast` entries with your character IDs, Kokoro voice IDs, rig dimensions and face coordinates. Placement is in 1080 × 1920 scene pixels. The `rig.file` path is relative to `public/`. Use the existing demo values as a coordinate example. Back up private files separately. The public GitHub repo does not contain the channel's original artwork.

## Plan, review and render

The same steps are available on a local page, with a desktop icon: see [Studio web page](STUDIO-WEB.md).

```powershell
.\.venv-voice\Scripts\python.exe scripts/studio.py plan red-apple "A little fox learns to identify a red apple"
# Or leave the topic out to take the next one from data/keyword-bank.json (`studio.py topic` shows it)
# Review and edit src/private/episodes/studio-red-apple/script.json and metadata.json
.\.venv-voice\Scripts\python.exe scripts/studio.py render red-apple
```

The render writes `out/studio-red-apple.mp4` and will not overwrite an existing file. `--config <file>` before the command uses another settings file, and `recast` copies an episode to one character. With the example demo background, the CLI first runs `npm run art` if needed. Review the whole video, spelling, lesson accuracy, voice, captions and framing before upload. Each episode should have a distinct story and useful lesson. Do not copy other channels' scripts, music, designs or recordings.

## One command

```powershell
.\make-video.ps1 "sharing toys"          # story from your configured LLM
.\make-video.ps1 "sharing toys" -Paste   # story copied from any chatbot
```

It shows the lines and shot list and asks before rendering, then opens the video and thumbnail and asks before uploading as **public**. It uses `studio.trio.local.json` if present, else `studio.local.json`; `-Config` picks another. If PowerShell refuses to run it: `powershell -ExecutionPolicy Bypass -File .\make-video.ps1 "sharing toys"`.

## YouTube upload (optional, one-time setup)

1. In Google Cloud Console create a project and enable **YouTube Data API v3**.
2. Set up the OAuth consent screen (External), add yourself as a user, then publish the app to **In production**. In "Testing" the sign-in expires after 7 days.
3. Create an OAuth client of type **Desktop app**, download its JSON to `.studio-secrets/client.json`. Never commit or share it.
4. Put your channel ID (YouTube Studio > Settings > Channel > Advanced) in `youtube.channel_id` in your settings file.
5. Install the libraries:

```powershell
.\.venv-voice\Scripts\python.exe -m pip install -r requirements-youtube.txt
```

The first upload opens a browser to sign in; pick the right channel. To upload one reviewed episode by hand:

```powershell
.\.venv-voice\Scripts\python.exe scripts/youtube_private_upload.py red-apple --confirm-upload   # private; add --privacy public
```

It sets title, description, tags, made for kids, altered content = no and the thumbnail (after YouTube finishes processing). If the thumbnail is refused the video stays. Each episode uploads once (`upload-receipt.json`). Custom Shorts thumbnails may need a phone-verified channel. To upload through YouTube Studio instead, see [PIPELINE.md](PIPELINE.md).

See [YouTube upload authorization](https://developers.google.com/youtube/data/guides/authentication), [upload guide](https://developers.google.com/youtube/v3/guides/uploading_a_video), and [kids content quality guidance](https://support.google.com/youtube/answer/10774223).

## Checks and limits

```powershell
python -m unittest discover -s test_studio -v
npm.cmd run typecheck
```

The image tests are skipped unless `requirements-art.txt` is installed in the Python that runs them.

The initial renderer uses one background and fixed character positions per episode. More elaborate scene changes and original cast design require additional assets and scene work. Live provider, full voice generation and Google OAuth/upload require your machine and credentials. No paid API is required by the code.
