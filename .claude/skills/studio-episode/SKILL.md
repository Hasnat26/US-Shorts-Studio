---
name: studio-episode
description: "Turn an idea into a checked episode script for this repo's studio (script.json + metadata.json), ready to render. Use for /studio-episode, \"make an episode about...\", \"write the next Short for the studio\", or after /yt-script or /yt-shorts when the user wants it rendered."
argument-hint: "[episode-name] [idea]"
---

# /studio-episode

You write ONE draft file and let the studio check it. The studio's checker is the judge, not you.

## Python

Use `.venv-voice\Scripts\python.exe` on Windows, `python3` elsewhere. Call it `PY` below.
Run every command from the repository root.

## Steps

1. Run `PY scripts/studio.py channel`. Note the channel id and whether it is made for kids.
2. Read the channel's `voice.md` (`~/.claude/youtube/voice.md`). If the user asked for hooks, you may
   use /yt-script or /yt-shorts first. If the channel is made for kids, its profile rules beat any
   hook rule about stakes, money, fear or "you".
3. Read `studio.local.json` only for the `cast` keys. Those are the only allowed speakers.
4. Write `src/private/drafts/<episode-name>.json` with exactly this shape:

```json
{
  "title": "Short title",
  "description": "Two plain lines about what the viewer gets.",
  "lines": [
    ["hook", "SPEAKER_ID", "Spoken words.", "*word*", 0.5],
    ["end", "SPEAKER_ID", "Spoken words.", "Caption", 0]
  ]
}
```

   The video shows the spoken words as they are said. The fourth item only marks the key word, in
   *stars* and spelled as spoken; it may be "".

   A line may add a sixth item, the speaker's pose, and a seventh, the place it moves to (a name in
   `assets/backgrounds/`, or the `backgrounds` list in `studio.local.json`). Use `null` as the sixth
   item when a line changes place but not pose. Lines without a place stay where the line before was.
   See docs/BACKGROUNDS.md.

   Story first (docs/STORY-FIRST.md): add `"shows"`, one shot per line id, listing everything the line
   says is there. Use at most 3 settings, one for a Short under 30 seconds unless the story moves.
   Never reword a line to avoid missing art.

   Plan first (docs/PRE-PRODUCTION.md): write the scene card and per-line staging notes in
   `src/private/drafts/<episode-name>-staging.md`. Keep them out of the draft JSON: the studio checks that
   file and turns it into the episode script.

5. Run `PY scripts/studio.py import <episode-name> src/private/drafts/<episode-name>.json`. If the idea came from
   `PY scripts/studio.py topic`, add `--keyword "<the keyword>"`.
6. If it prints `INVALID`, fix ONLY the listed problems in the draft file and run step 5 again.
   Stop after 3 failed tries and show the user the last problems.
7. When it prints `OK saved ...`, run `PY scripts/studio.py shots <episode-name>` and show the user
   the scene card, story, staging notes, shot list and asset table. Stop until they approve.
8. After approval, run `PY scripts/studio.py approve <episode-name>`, make the `new` art, add it to `assets/library.json`, then run
   `PY scripts/studio.py render <episode-name>`.

## Rules

- `<episode-name>`: lowercase letters, digits and hyphens, for example `red-apple`.
- Never invent a fact, number or quote. Never copy another channel's story, song or character.
- Render only in step 8, once the user has approved in step 7; do not stop to ask again before rendering. Never upload.
