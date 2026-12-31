---
name: studio-make
description: "Run the whole video process from one line: story, approval, render, thumbnail and packaging, approval, private YouTube upload, publish on request. Use for /studio-make, \"make a video about sharing toys\", \"make a Short about ...\", or any request for a finished video from a topic. For only a script use studio-episode; for only a title and tags use studio-package."
argument-hint: "<topic>"
---

# /studio-make

One line from the owner, one finished private upload. There are two hard stops for approval (A and B)
and a third yes before anything goes public. `docs/PIPELINE.md` has the details of every stage.

## Rules for the whole run

- **Stop and tell the owner** when new art is needed or when any step fails. Say which step, show the
  message, and wait. Do not work around it, drop the object, or reword a line to make it pass.
  (The studio-episode and studio-package skills may fix an `INVALID` draft up to 3 times; that is not a
  failure until the third try fails.)
- A yes covers only what was on screen when it was given. If anything changes afterwards, show it again.
- Never run `approve`, upload, or publish without that yes in this chat.
- Never overwrite or delete an episode, video or thumbnail. Pick a new episode name instead.
- Reply in simple English and give full file paths.

## Setup

`PY` is `.venv-voice\Scripts\python.exe`. Run from the repository root.

Every `studio.py` command needs the same config, placed before the command:
`PY scripts/studio.py --config <CONFIG> <command> ...`. Do not use the default `studio.local.json`
(demo characters only). This also applies to the commands inside studio-episode and studio-package.

| Video | CONFIG | Cast |
|---|---|---|
| Short, 9:16 (default) | `studio.trio.local.json` | pip, mimi, tito |
| Long, 16:9 (only if asked) | `studio.pilot.local.json` | mimi, pip, bruno, tito |

For another cast, read the `cast` keys of the other `studio.*.local.json` files and pick one.

## 1. Story, shot list, asset table

Before planning, read all of `docs/RENDER-CHECK.md`, including "Learned from our renders", and plan so
that none of those faults can happen. When the owner's review finds a new fault, write it in
`src/private/LESSONS-LEARNED.md` first, then add its Q line to RENDER-CHECK, in the same session.

1. Follow the **studio-episode** skill, steps 1 to 7, with CLAUDE.md "Story first": at most 3 settings,
   prefer existing ones, gentle for ages 3 to 6. Allowed speakers are CONFIG's cast.
   If the topic matches an entry in `data/keyword-bank.json`, pass `--keyword` to `import`.
   Before the lines, write the scene card and the staging notes (one action, who is where, each object
   by count and owner, first and last frame) in `src/private/drafts/<name>-staging.md`, as in
   `docs/PRE-PRODUCTION.md`. A held object needs a pose painted with it: that is new art.
2. Show the scene card, every line, the staging notes, the shot list and the asset table from
   `studio.py shots <name>`, and the CONFIG used.
3. **STOP (approval A).** If any item is `new`, say which and stop there too. Do not make art unless the
   owner asks; if they do, follow CLAUDE.md step 5, then show the table again.

## 2. Approve, render, check

1. `studio.py approve <name>`, then `studio.py render <name>`. The video is `out\studio-<name>.mp4`, and
   the render is QC run 1 (`qc\report.md` in the episode folder; read "The QC gate" in RENDER-CHECK).
   After a re-run the video to check and watch is the one `studio.py qc` prints (`out\qc\...\video.mp4`),
   not `out\studio-<name>.mp4`, which stays the first render.
2. Pull frames from the start, middle and end, taking the times from the episode's `timeline.json`
   (`from` / `fps`), and **look at them**: characters, props, captions, spelling, framing.
   - Short: `PY scripts/check_frames.py out/studio-<name>.mp4 out/check/<name> <sec> <sec> <sec>`
   - 16:9: `ffmpeg -ss <sec> -i out\studio-<name>.mp4 -frames:v 1 out\check\<name>\t<sec>.png`
     (`check_frames.py` marks Shorts zones, which are wrong for 16:9)
   Go through `docs/RENDER-CHECK.md` (18 symptoms and the Q table) and note each one you find by number and time.
3. Record what you looked at with `studio.py qc-mark <name> <line> <check> pass|fail --frames ... --note ...`,
   one line and one check at a time. Never mark a check you did not make, and never write a loop that marks
   many with the same note; leave sound checks to the owner and say they are open.
4. Anything FAIL: stop and tell, with the symptom numbers. Fix only those, one change per render (approve
   again if the script or shot list changed), then `studio.py qc <name>`. Check again the failed items and
   every segment the report shows as re-rendered or unlocked.
5. No phone copy (`studio.py phone <name>`), approval or upload while `studio.py gate <name>` lists anything.

## 3. Thumbnail, title, description, tags

1. Follow the **studio-package** skill to write the meta draft and run `studio.py meta`. Put the
   thumbnail words (at most 3) in `thumbnail.text`; they must be true of the picture. Skip that skill's
   upload command.
2. `studio.py thumbnail <name>` writes `out\studio-<name>-thumbnail.jpg`
   (`--options 3` if the owner wants a choice). Open it and look at it.
3. Show the thumbnail, title, description, tags, and the full paths of the video, the thumbnail and
   `metadata.json`.
4. Open the video of the latest QC run for the owner (`Invoke-Item <path from the report>`) and ask them to watch the
   **whole** MP4: voice, captions, spelling, framing, lesson. Your frame check does not replace this.
5. **STOP (approval B).** It counts only after the owner confirms they watched the whole video. Then record
   their sound verdicts with `qc-mark` and run `studio.py approve-video <name> --watched`. A plain
   "yes" or "upload it" without that: ask whether they watched it, and wait. A new render needs a new
   watch.

## 4. Upload as Private

Use the `claude-in-chrome` skill. The owner's Chrome is already signed in.

1. Open YouTube Studio. **Check that the channel name in the left sidebar is Pip's Sunny Forest.** It may
   open on a personal channel: switch and check again. Cannot confirm it: stop.
2. Look in **Content**, under both Videos and Shorts, drafts included, for the same title or video. Found
   one: stop and tell.
3. Run `python scripts/upload_precheck.py <file>` on the exact file to be uploaded (the video that
   `studio.py gate <name>` prints). Only if it says **OK to upload**: open **Create > Upload videos**, ask the
   owner to drag in that file (full path), and wait for them to say it is in. Otherwise stop and tell. No 9.5 MB copy (skip
   PIPELINE stage 5), and do not attach the video yourself.
4. Fill title and description exactly as approved. Audience: **Yes, it's made for kids**. Add the tags
   under **Show more**. Set the thumbnail file. If Studio or the upload tool will not take the
   thumbnail (this can happen for Shorts), stop and tell.
5. YouTube's **AI use / altered content** question: answer **No** for our clearly animated cartoon
   videos. If anything in the video looks realistic (could pass for a real person, place or event), do not
   answer: stop and ask the owner.
6. Visibility: **Private**. Save.
7. Reopen the video's details and confirm channel, title, description, tags, thumbnail, made for kids,
   the AI use answer and Private all saved. A description has been lost silently before. Wait for YouTube's checks and
   report them.
8. Give the owner the video link and stop.

In the title field, type a space after a hashtag such as `#Shorts`, or autocomplete rewrites it.

## 5. Publish

Only when the owner says to make it public. Check the channel again, set **Public**, reopen to confirm,
and report the link. Then offer the remaining PIPELINE steps: the upload log line and the Drive backup.
