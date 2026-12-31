# Pipeline: from story to a public Short

This is the path that produced the first two public Shorts on the *Pip's Sunny Forest* channel
(26 December 2026). It is written so that Claude Code on the owner's laptop can repeat it. The owner
does no hands-on step: Claude Code does every step, and stops at the three approval points marked
**APPROVAL**.

Labels used below:

- **In repo**: the code or file is in this repository and the text matches it.
- **Local only**: it exists on the owner's laptop and is not in Git. It was reported from that laptop
  and could not be checked from the repository.

## Stages at a glance

| # | Stage | Tool | Owner's part |
|---|---|---|---|
| 1 | Start the studio | `run-studio.ps1` (local only) | none |
| 2 | Plan or import the script | `studio.py plan` / `import`, then `approve` | **APPROVAL 1a:** script and shot list |
| 3 | Render | `studio.py render` | **APPROVAL 1b:** finished video |
| 4 | Package title, description, tags | `studio-package` skill, `studio.py meta` | **APPROVAL 2:** metadata |
| 4b | Thumbnail | `studio.py thumbnail` | look at it |
| 5 | Make an upload copy under 9.5 MB | ffmpeg | none |
| 6 | Upload in YouTube Studio | `claude --chrome` | **APPROVAL 3:** set to Public |
| 7 | Back up | Google Drive (private) | none |

Every render is checked against [RENDER-CHECK.md](RENDER-CHECK.md), including its
[Learned from our renders](RENDER-CHECK.md#learned-from-our-renders) table. The
[QC gate](RENDER-CHECK.md#the-qc-gate) blocks approval, the phone copy and the upload until every check
passes; `studio.py phone <name>` makes the copy under 9.5 MB.

## 1. Start the studio

Machine: the owner's personal laptop, repository at `D:\US-Shorts-Studio`. Never on the office laptop.

`run-studio.ps1` (**local only**, git-excluded) is the launcher. As reported from the laptop, it:

1. starts FreeLLMAPI (a Microsoft Store app serving `http://127.0.0.1:31415/v1`) if that port is closed;
2. sets `STUDIO_LLM_API_KEY` for the current shell from a key file outside this repository;
3. runs `.venv-voice\Scripts\python.exe scripts/studio.py <args>`.

```powershell
cd D:\US-Shorts-Studio
.\run-studio.ps1 ping        # one tiny request; prints which model answered
```

Only `plan` and `ping` call the LLM. `import`, `validate`, `meta` and `render` need no model, so a
FreeLLMAPI outage does not stop a render. Never write the key, or the key file's contents, into the
repository, a log or a chat.

## 2. Script

Settings come from `studio.local.json`, or a named file with `--config` (any `studio.*.local.json`
is git-ignored). The three-character videos used `studio.trio.local.json` (**local only**): Pip, Mimi
and Tito placed in one 1080 × 1920 scene on the `forest-clearing` background.

Two ways to get a script (**in repo**):

```powershell
# a) the free LLM writes it, and the validator sends problems back up to --retries times
.\run-studio.ps1 plan handwash-1 "Why we wash our hands before we eat"

# b) Claude Code writes a draft with the studio-episode skill, then the validator checks it
.\run-studio.ps1 import handwash-1 src/private/drafts/handwash-1.json
.\run-studio.ps1 validate handwash-1
```

Either way the episode lands in `src/private/episodes/studio-<name>/script.json` and `metadata.json`
(git-ignored). The validator checks shape and limits, not truth or safety.

**APPROVAL 1a.** Show the owner every line and the shot list before rendering
(`studio.py shots <name>`). Only after a yes, record it:

```powershell
.\run-studio.ps1 approve handwash-1
```

`render` refuses without this record (`review.json` in the episode folder). Any change to `script.json`,
which holds the lines and the shot list, voids it, so show it again and re-approve. Title, description
and tags are covered by APPROVAL 2 and do not void it. A `recast` copy needs its own approval.
The local web page's approve button writes the same record, but the page shows the lines only, so read
`shots` first. Never run `approve` without the owner's yes.

Audience is ages 3 to 6. Story rules
from the main chat: nothing frightening; a line about a knife says a grown-up does the cutting; the
watercolour storybook style in [`characters/CHARACTER_BIBLE.md`](../characters/CHARACTER_BIBLE.md)
stays locked (motion can be borrowed from other channels, style cannot).

## 3. Render

```powershell
.\run-studio.ps1 render handwash-1
.\run-studio.ps1 --config studio.trio.local.json render trio-walk2
```

`render` (**in repo**) voices the lines with Kokoro on the CPU, writes the lip-sync timeline and renders
with Remotion to `out/studio-<name>.mp4`. It refuses to overwrite an existing output, so a re-render
needs a new episode name.

Characters are pose-swap rigs (see [POSE-RIG.md](POSE-RIG.md)): pose, face and blink sheets cut into
`assets/characters/poses/<name>/cut/` plus a `rig.json`. Pip's rig is public in
`characters/pip/cut/`. Mimi's and Tito's rigs are **local only** under `assets/` for now. Grandma Owl,
Ducky and Bruno have no rig yet. Talking mouths are cut from happy face shapes, so a sad pose should
not speak.

Check the frames and safe zone (**in repo**):

```powershell
.\.venv-voice\Scripts\python.exe scripts/check_frames.py out/studio-handwash-1.mp4 out/check 0.5 5 15
```

**APPROVAL 1b.** The owner watches the whole MP4: voice, captions, spelling, framing, lesson.

## 4. Package

Claude Code runs the `studio-package` skill (**in repo**), which writes
`src/private/drafts/<name>-meta.json` and merges it after the check:

```powershell
.\run-studio.ps1 meta handwash-1 src/private/drafts/handwash-1-meta.json
```

`meta` checks: title at most 100 characters, at most 15 tags of up to 30 characters each, and no `<` or
`>` in the description. The `studio-package` skill is stricter and `meta` does not check these two:
title at most 60 characters, and no "subscribe", "like" or "comment" asks on a made-for-kids channel.

**APPROVAL 2.** Show the owner the final title, description and tags. Upload only after a yes.

### Thumbnail

```powershell
.\run-studio.ps1 thumbnail pilot-seed --words "My Strawberry!" --options 3
```

`thumbnail` (**in repo**, `scripts/thumbnail.py`) reads a rendered episode's `props.json` and the art it
staged in `public/`; it renders nothing again and does not read the MP4. It composes a new picture from
the full-size art, so nothing is soft: the character with the most lines, large and in a happy, energetic pose (jumping first),
next to the prop the words (else the title) name, on that scene's background. It is not a frame of the
video, so check that it still tells the truth about the story.

At most 3 words, on one line or two balanced lines, stay in the safe area and off the character's face.
They are `--words`, else `thumbnail.text` from `meta`, else the first three words of the title. Sizes are
1280 x 720 for 16:9 and 1080 x 1920 for a Short, under 2 MB. The result is
`out/studio-<name>-thumbnail.jpg`; `--options 3` writes three `-option-N.jpg` files and
`out/<name>-thumbnail-options.jpg` with them side by side. It never overwrites a file. It needs Pillow.

## 5. Upload copy under 9.5 MB

The browser upload tool used by Claude in Chrome takes files up to 10 MB. The renders were larger,
so each was re-encoded to a copy under 9.5 MB: same 1080 × 1920 and frame rate, H.264 two-pass,
AAC 96 kbit/s, `+faststart`, saved as `out/upload/<name>-yt.mp4`. On 26 December the video bitrate
was 2700k (25.7 s) and 3000k (23.0 s), preset `slow`. This command computes it, aiming at about 9 MB:

```powershell
$in   = "out\studio-handwash-1.mp4"
$out  = "out\upload\studio-handwash-1-yt.mp4"
New-Item -ItemType Directory -Force out\upload | Out-Null
$dur  = [double](ffprobe -v error -show_entries format=duration -of csv=p=0 $in)
$kbps = [int](9 * 1024 * 8 / $dur - 96)          # video bitrate for about 9 MB in total
ffmpeg -y -i $in -c:v libx264 -preset slow -b:v "${kbps}k" -pix_fmt yuv420p -pass 1 -passlogfile out\upload\pass -an -f mp4 NUL
ffmpeg -y -i $in -c:v libx264 -preset slow -b:v "${kbps}k" -pix_fmt yuv420p -pass 2 -passlogfile out\upload\pass -c:a aac -b:a 96k -movflags +faststart $out
"{0:N2} MB" -f ((Get-Item $out).Length / 1MB)    # must print less than 9.5
```

This is a workaround. It costs picture quality on longer videos (a 60-second Short gets about
1.1 Mbit/s). It goes away with the API route in [Later options](#later-options).

## 6. Upload in YouTube Studio

Claude Code is started with Claude in Chrome and does the upload in the owner's Chrome, where the
owner is already signed in:

```powershell
cd D:\US-Shorts-Studio
claude --chrome
```

Steps Claude Code follows:

1. Open YouTube Studio and **check the channel name in the left sidebar** (under "Your channel"). The owner's Chrome also has
   a personal channel; switch to *Pip's Sunny Forest* before anything else.
2. Open **Content** and look under both **Videos** and **Shorts** for the same title, to avoid a duplicate.
3. Upload `out/upload/<name>-yt.mp4`. Enter title, description and tags from `metadata.json`.
4. Audience: **Yes, it's made for kids**.
5. After saving, reopen the details and confirm each field stuck. On 26 December the plants video
   was published with an empty description, which was added right afterwards; check before publishing.
6. Wait until YouTube's checks finish.
7. **APPROVAL 3.** Ask the owner before setting visibility to **Public**, then publish.
8. Copy the Shorts link into the upload log below.

## 7. Back up

Finished videos and their backups go to the owner's private Google Drive. Never commit an MP4: the
pre-commit guard blocks `*.mp4`, and `out/` is git-ignored.

## What is on main

| Feature | Where | Status on 26 Dec 2026 |
|---|---|---|
| CLI: `plan`, `import`, `validate`, `meta`, `render`, `recast`, `ping`, `channel` | `scripts/studio.py` | main |
| Pose-swap rigs, Pip's public rig, CC BY 4.0 cast art | `scripts/face_rig.py`, `characters/` | main (PR #3, #4) |
| Channel profiles, bridge skills, vendored YouTube skills | `config/channels/`, `.claude/skills/` | main (PR #1, #2) |
| Private-only API upload | `scripts/youtube_private_upload.py` | main, not used yet |
| Local web page at `127.0.0.1:8765` | `scripts/studio_web.py`, `web/` | main (PR #5, through PR #7) |
| A background per script line (7th item) with a clean cut; library in `assets/backgrounds/` | `src/components/Backdrop.tsx` | main (PR #7) |
| Wing-flap frames, `idle_default`, `flap_fps`; plan replies up to 4096 tokens | `scripts/studio.py`, `src/lib/poseRig.ts` | main (PR #7) |
| One body height per character across poses, defringed cutouts, safe-area camera | `scripts/face_rig.py`, `src/studio/Story.tsx` | main (PR #9) |

## Known limits and workarounds

| Limit | What happens | Workaround now |
|---|---|---|
| Browser upload tool, 10 MB per file | larger MP4s can't be attached | stage 5 copy under 9.5 MB |
| YouTube Data API from an unaudited Google Cloud project | Google's API documentation says such uploads are locked to private until the project passes an audit (not tested here) | upload in YouTube Studio instead |
| API setup not done | `.studio-secrets/client.json` and `token.json` don't exist; `youtube.channel_id` in `studio.local.json` is still the placeholder | the upload script refuses to run, which is safe |
| Wrong channel | Chrome is signed in to more than one channel | stage 6, step 1 |
| Made for kids | comments are off and some features are limited by YouTube; the `yt-comment` skill must not run | set the audience on every upload |
| Free LLM quality | `auto` routes to different models; stories can be weak | validator plus APPROVAL 1a |
| Field didn't save | a description was lost once | stage 6, step 5 |

## Later options

- **YouTube API audit.** Request the audit for the Google Cloud project, then set up
  `.studio-secrets/client.json` and the real channel ID. `youtube_private_upload.py --confirm-upload`
  would then upload the full-size render (no 10 MB copy), check the channel ID and write a receipt.
  It uploads private only; publishing would stay a step in Studio.

## Upload log

| Date | Episode output | Title | Link |
|---|---|---|---|
| 2026-12-26 | `studio-handwash-1` (1080 × 1920, 25.7 s) | Wash Your Hands Before You Eat! | https://youtube.com/shorts/nTgex2bJYLs |
| 2026-12-26 | `studio-trio-walk2` (1080 × 1920, 23.0 s) | How Do Plants Drink Water? | https://youtube.com/shorts/ROgVwkcjRnA |

Both are Public and set as made for kids, uploaded by Claude Code through YouTube Studio. The links
come from the upload run on the laptop.

Open item: a stray draft may have been left on the owner's personal channel during the first upload;
check Content there and delete it only on the owner's word.

## Checklist for the next video

- [ ] On the personal laptop, `run-studio.ps1 ping` answers (needed for `plan` only)
- [ ] New episode name; script planned or imported, `validate` prints `OK`
- [ ] **APPROVAL 1a**: owner approved the script and shot list; `approve` run
- [ ] Rendered with the right `--config`; frame check looked at
- [ ] **APPROVAL 1b**: owner watched the MP4
- [ ] `meta` prints `OK`; **APPROVAL 2**: owner approved title, description, tags
- [ ] Upload copy under 9.5 MB in `out/upload/`
- [ ] Studio shows *Pip's Sunny Forest*; no duplicate in Content
- [ ] Made for kids set; every field rechecked after saving; checks finished
- [ ] **APPROVAL 3**: owner said publish; set to Public
- [ ] Link added to the upload log; MP4 backed up to the private Drive
- [ ] After 24 to 48 hours: views and retention checked in Studio
