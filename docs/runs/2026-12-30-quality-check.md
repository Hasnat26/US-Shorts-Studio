# Quality check run, 30 December 2026

One run on the ThinkPad that does everything the quality plan needs tonight. Claude Code does every
step; the owner only answers the one approval question and watches the videos. Nothing is merged and
no code is changed. Read this whole file first: the steps check out older commits, where this file does
not exist.

The plan: "Pip's Sunny Forest: quality plan" (locked 30 December 2026). Each render adds one change, so
the videos can be watched in order and each difference has one cause.

## Steps

1. In `D:\US-Shorts-Studio` run `git fetch`, then `git checkout 8c40507`. Run `npm run typecheck`,
   `npm run test:layout` and `python -m unittest discover -s test_studio`. Show the last lines of each.
2. Find the Ducky Short uploaded on 2026-12-26 (YouTube Short `xyN_M10MlIM`) in `src\private\episodes\`
   (it is probably `studio-ducky-blue-bird`). Show its folder name and its lines.
3. Copy that episode, unchanged, four times: `baseline-ducky-0`, `baseline-ducky-1-sound`,
   `baseline-ducky-2-blink`, `baseline-ducky-3-shadow`. Do not reword any line. Run `validate` and `shots`
   on each (a `NOTE hook` line is only advice).
4. Stop and ask the owner one question: may approve be run on these four copies of the story he already
   approved? Run `approve` on them only on his yes.
5. Make `studio.sound.local.json`: an exact copy of the settings file the original episode used, plus one
   key at the top level: `"sound": {"effects": true, "music": true, "music_volume": 0.05}`.
6. Render, each at its own commit:
   - `git checkout 2e99011`, render `baseline-ducky-0` with the original settings file (today's main, no change)
   - `git checkout fafcdb4`, render `baseline-ducky-1-sound` with `--config studio.sound.local.json` (adds sound effects and music)
   - `git checkout 26b807b`, render `baseline-ducky-2-blink` with `--config studio.sound.local.json` (adds uneven blinks)
   - `git checkout 0e61d3f`, render `baseline-ducky-3-shadow` with `--config studio.sound.local.json` (adds shadows under props).
     If the episode has a prop in the sky, such as a rainbow, first set `"shadow": false` on it in
     `assets\library.json`, and say so.
7. For each render make `out\baseline\<episode>\`: 10 frames with `scripts\check_frames.py` (start, middle
   and end of the first, middle and last lines, plus 1.0 s; the same times for all four), its `sheet.png`, and
   `baseline.md` with the commit, the settings file, the MP4 length and the RENDER-CHECK.md table (I1-I6,
   A1-A6, P1-P6): each symptom seen, by number, time and character, or "not seen". For
   `baseline-ducky-1-sound` also write the loudest moment of the voice and of the whole mix
   (ffmpeg `volumedetect`) and whether any sound plays that the picture does not explain (A5).
8. Kokoro timing test (plan item 3.1): with `.\.venv-voice\Scripts\python.exe`, in a small script outside the
   repo, voice "Look, my seed grew into a little green plant!" with Pip's voice. Report the kokoro and misaki
   versions, whether each result has tokens with start and end times (for example `start_ts`, `end_ts`)
   and phonemes, and the first 10 tokens with their times. Delete the script and its audio.
9. `git checkout claude/project-thread-tii12s`. If a 16:9 episode exists (for example the long-form pilot),
   open the studio web page on it and check that every line shows a tick box per character, with the speaker
   ticked and greyed. Save nothing there.
10. Copy the four `out\baseline\` folders and the four MP4s to the owner's Google Drive folder
    "US-Shorts-Studio backups".
11. Reply in simple English: where the four MP4s are, so the owner can watch ducky-0 to ducky-3 in order on
    his phone; what changed in each; any symptom found; the Kokoro yes or no with the 10 tokens; and the web
    page check. Fix nothing.
