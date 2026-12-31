# Render check

Run this after every render, before approval B (studio-make step 2). Pull frames with
`check_frames.py` (Shorts) or ffmpeg (16:9), and watch the whole MP4 once with sound. The owner's own
full watch at approval B is still required; this check does not replace it.

**Source.** The 18 symptoms are the workshop list from Higgsfield's AI film workshop (slide 82,
December 2026), written for generated video. Below, each one is mapped to what it looks like in our
2D rig renders. Where a symptom cannot happen here, it says so. The mapping is ours.

Write down every symptom you find by its number (for example "A6 at 0:12, Mimi") before fixing anything.

## Image

| # | Workshop symptom | In our renders, look for |
|---|---|---|
| I1 | Oversharpening and halos | light or dark fringes around cut-out characters and props (raise `--seal` or re-cut, see POSE-RIG.md) |
| I2 | Flat light from nowhere | a character or prop lit from another side than the background, or a prop with no shadow (issue #15) |
| I3 | Waxy skin, no catchlight | eyes that look dead: the blink patch stuck, or eyes patch off the face (check `calibration.png`) |
| I4 | Mush in fine detail | soft or blocky fur and paper texture: art scaled up too far, or an over-compressed upload copy |
| I5 | Everything in focus | not a defect for flat storybook art; check only that captions stay readable over busy art |
| I6 | A plastic, game-render look | art that drifts from watercolour on warm cream paper (CHARACTER_BIBLE): glossy, 3D, hard outlines |

## Acting

| # | Workshop symptom | In our renders, look for |
|---|---|---|
| A1 | An emotion played as a caricature | a pose bigger than the line: jumping on a calm line, surprised on a plain fact |
| A2 | Tears on demand | a sad pose with no reason in the story; sadness stays mild for ages 3 to 6 |
| A3 | Blinking on repeat | blinks at a fixed, machine-like beat, or two characters blinking together |
| A4 | A listener frozen like a statue | a character who is on screen and not speaking stays in the same still pose for many lines |
| A5 | Sighs and breaths nobody wrote | sounds that are not in the script: clicks, breaths or noise in the voice, weather sound on a clear line |
| A6 | The wrong mouth speaking | lips moving on a character who is not the speaker, a sad pose talking, or the mouth patch off the face |

## Physics

| # | Workshop symptom | In our renders, look for |
|---|---|---|
| P1 | Bodies that morph or melt | a pose swap that jumps in place or height, or a cut with a torn edge |
| P2 | A hit with the wrong reaction | a reaction pose that comes before its cause, or none after it |
| P3 | Things changing size | a character or prop bigger or smaller between lines (the Tito size bug, fixed in PR #9) |
| P4 | Movement in the wrong direction | a glide from the wrong side, or a character facing away from the one they talk to |
| P5 | Objects passing through each other | props or characters overlapping, a prop drawn over a face, feet off the ground line |
| P6 | A wound gone by the next shot | a state that changes without a line: wet fur dry, a prop gone or doubled between lines |

## Learned from our renders

One general check per fault we have had, where the tables above do not already cover it. Write these down
by number like the others. A new fault from the owner's review is logged privately first, then becomes a
line here, in the same session.

| # | Check | Look for |
|---|---|---|
| Q1 | A held object keeps its size (P3, measured) | the object in a hand or paw differs by more than 10% from the same object set down. Run `scripts/check_prop.py`; tested by `test_held_copy_more_than_a_tenth_smaller_fails` |
| Q2 | Exactly one copy of each story object, in every frame (P6, counted) | one in the hand and one on the ground, two drawn under two names, or none. Run `scripts/check_prop.py`; tested by `test_two_names_for_one_prop_draw_it_once` and `test_missing_and_doubled_copies_fail` |
| Q3 | An object never teleports | it jumps between ground and hand, one side of the body and another, or one spot and another, with no visible move |
| Q4 | A hand-over ends with the receiver | the object stops short, lands at the feet when the story says they take it, or leaves a giver who does not move to give it |
| Q5 | Every copy of a character's art is the same | a pose or mood mouth set present in one copy of a rig and not the other; compare before rendering, and before copying one over the other |
| Q6 | Only the story's characters are on screen | an extra character, drawn because the settings' cast is not the episode's cast |
| Q7 | A place changes with a clean cut | two backgrounds visible at once |
| Q8 | The thumbnail shows the story once | the story object twice, or the character or object hidden by the other or by the words |
| Q9 | Everyone stays in frame while the camera moves | a character or prop cut at an edge or pushed into a covered zone during a push-in |

`scripts/check_prop.py VIDEO.mp4 PROP.png` finds the object by colour: it suits a strongly coloured prop, and
a copy that is off size because something covers it is reported
under Q3 as jump / hidden behind a character, so look at the frames it names.

## When something is wrong: four steps

FACT (slide 83): the workshop's order is name what broke, ask why, change the input, one change per run.

1. **Name it** by its number above, with the time and the character.
2. **Ask why.** Find the cause in the input: the line, the shot list, the pose named, the library entry,
   `rig.json`, or the art file. Say it as a guess until the next render confirms it.
3. **Change the input**, never the output: fix the draft, the library or the rig, not the MP4.
4. **One change per render.** Run `studio.py qc <name>` (below) and check the same frames. Two changes at
   once hide which one worked.

## The QC gate

`studio.py render` makes QC run 1. After a fix, `studio.py qc <name>` makes the next run. The report is
`qc/report.md` in the episode folder, with PASS or FAIL per check and the evidence.

- **Segments.** The video is rendered in frame ranges of the same composition, cut only in the silence
  between lines and only where no prop moves or changes hands. Lines tied that way open or stay locked
  together. A re-run may join segments but never splits one.
- **Locked.** A segment whose frames come out identical keeps its old file and its manual verdicts. The
  video is spliced without re-encoding, and the frame hashes prove it. The narration is muxed once over
  the whole video. Each line's voice clip is kept, so unchanged words keep their timing.
- **Forced unlock.** Every segment is rendered again to see whether the fix reached it. A segment with no
  FAIL that changed is unlocked, checked again by eye, and listed in the report with the reason.
- **Automatic, whole video, every run:** Q1 size, Q2 one copy, Q3 no teleport (a move of more than half
  the prop in one frame), the splice proof and the picture step at every cut. A prop too pale to find by
  colour is named in the evidence: check it by eye.
- **By eye:** every other line of the tables above, per segment, **one line and one check at a time**:
  `studio.py qc-mark <name> <line> <check> pass|fail --frames 431,450-460 --note "what they show"`.
  There is no "all". A PASS without frame numbers inside that segment and a note is refused. Never mark
  what was not looked at; a sound check needs ears or a measurement that settles it.
- **Stays until passed.** A recorded FAIL stays on a re-rendered segment until that check is passed
  again. A prop that enters during a line, or is too pale, adds Q1 to Q3 to the checks made by eye.
  Changed audio reopens A5.
- **Blocks.** Any FAIL or unchecked item blocks `studio.py approve-video`, `studio.py phone` and the
  upload. Before any upload, the browser one included, run `python scripts/upload_precheck.py <file>` on
  the exact file: a report must name its hash, with every check PASS and the owner's approval. `studio.py gate <name>` lists what is open. `approve` (the story, before rendering) is not
  blocked, or a fix could never be rendered.
- **Before approval.** Watch the whole video of the latest run (the report names it) once with sound, then
  `studio.py approve-video <name> --watched`.

## When to stop and re-plan

- The same symptom comes back after a fix: the guessed cause was wrong. Look again at step 2.
- A fix fails twice the same way: stop adding fixes. Change the plan: another pose, another place on
  screen, or split the line into two.
- Never reword a line to hide a symptom (STORY-FIRST step 4). Show the owner and ask.
