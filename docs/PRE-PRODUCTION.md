# Pre-production: plan the scene before any art or render

This page adds planning steps to [STORY-FIRST.md](STORY-FIRST.md). It changes no code: the studio
still checks only `lines` and `"shows"`. The notes below live in a staging file beside the draft,
`src/private/drafts/<name>-staging.md` (git-ignored), and are shown at approval A together with the
lines, the shot list and the asset table.

**Source.** The ideas are adapted from Higgsfield's public AI film workshop (104 slides and six
prompt skills, December 2026). Nothing is copied from them, and the skills carry no licence, so none
of their text is used here. Their paid tools (image and video models, credits, batching) are not part
of this studio: our videos are rendered on the laptop from painted 2D rigs. Labels used:

- **FACT**: checked in the workshop material or in this repository.
- **UNVERIFIED**: the workshop's own claim, not tested by us.

## 1. Scene card (one per video)

Write it before the lines. Five short lines:

- **Beat:** what has changed by the last line and stays changed ("Pip learns that roots drink water").
  If a line can be removed and nothing after it breaks, it is not carrying the beat.
- **Whose story:** the one character it is about.
- **The moment not to miss:** one line, usually the lesson.
- **What the child should feel:** calm, curious, proud. Never scared (ages 3 to 6).
- **End state:** what is true in the last frame (who is where, which pose, which props).

## 2. Size: one place by default

For a Short under 30 seconds, plan **one setting** unless the story needs a move. Three settings stay
the hard limit (STORY-FIRST step 1).

- FACT: the workshop's default scene is 30 seconds, 3 shots, 1 character, 1 location.
- Why it suits us too: every extra setting is another background to reuse, grade or paint, and
  another cut where props and positions can drift.

## 3. Staging notes per line

Every line in `"shows"` already lists setting, weather, time and objects. The staging file adds, for
each line id:

| Field | What goes in it |
|---|---|
| Action | the **one** thing that happens, and the speaker's pose (one pose per line) |
| On screen | who is visible and where they stand (left, middle, right of the frame) |
| Objects | each thing by count and owner: "1 watering can, beside Pip, right side" |
| First frame | what carries over from the line before: positions, poses, wet or dry, props |
| Last frame | what the next line must start from |

Rules:

- **One action per line.** Two things happening is two lines.
- **Nobody jumps.** A character never appears somewhere the line before did not put them.
- **Props keep their place and count** across lines unless a line moves them. A thing that is
  already painted in the background is not added again as a prop, or there will be two.
- **Holding things.** FACT: no rig can put a prop in a paw. A held object needs a pose painted with
  that object in the character's hand, marked `"holds"` in `rig.json` (docs/POSE-RIG.md, "Holding
  poses"). Pip has `holding-red-ball` (left paw); any other object needs new art (for example
  `holding-watering-can`). Until it exists, the object stands beside the character. Name the hand (left or right) in the
  art request so later poses match. Never reword a line to dodge the missing pose: show it at
  approval A as new art, like any other `new` item.
- **The listener reacts.** In a line where one character speaks, the others have a pose that fits
  (looking, waving, surprised), not only the default.
- **Sad poses do not speak.** FACT (PIPELINE.md): talking mouths are cut from happy face shapes.

## 4. Assets: approved and versioned

FACT: the workshop's rule is "no approved assets, no generation". Ours is already in code:
`render` refuses while any asset table item is `new`. Two habits make it hold over time:

- **Version names.** New art files are named `<kind>_<name>_v<N>`: `bg_riverbank-rain_v2.jpeg`,
  `prop_watering-can_v1.png`, `char_pip_v3/` for a whole sheet set. A new attempt is a new number; a
  file is never painted over. `assets/library.json` and `rig.json` point at the approved version only.
- **One sheet per state.** A state that changes how a character looks (wet, muddy, sleepy, a scarf)
  is its own pose sheet and its own version, never a note in a prompt. Make only the states the story
  needs.

## 5. Prompts for new art (ChatGPT first, CLAUDE.md step 5)

Attach the approved style reference (an existing background for places, the character's approved
sheet for poses) to every request.

**Turnaround reference for a new character or state.** Three panels only: the face close up at a
three-quarter angle, the full body from the front, the full body from the back.

- FACT (slide 51): the workshop uses three panels instead of crowded sheets, for more pixels per
  view, and cuts the two full-body views at the neck so the close-up is the only face to follow. That
  neck cut suits a reference sheet only; our pose sheets still need the whole character.
- Our change: plain light paper, not the workshop's dark grey, because `sheet_cut.py` finds figures
  on light paper and the cast style is warm cream paper (CHARACTER_BIBLE).
- The same reasoning applies to pose sheets: fewer figures per image means more detail per figure.
  Ask for three poses per sheet rather than six when detail matters.

**Edit an approved image ("same image, but ...").** One change per request, written in this order:

```
Same image, but: <the one change>.
Target: <exactly which thing, and where in the picture>.
Keep exactly: <everything else that matters: characters, props, ground line, colours, paper texture>.
Match: the watercolour style, light direction and line weight of the original.
Only change: <the one change again>. Everything else stays identical.
```

Use it for states (Pip with wet fur), removing a thing, or moving a prop. Save the result as the next
version; the original stays.

## 6. Show it, then build

Approval A covers the scene card, the staging notes, the lines, the shot list and the asset table.
Changing a plan costs nothing; changing a render costs a new episode name and a new watch.

- UNVERIFIED (slide 23): the workshop says about 70 percent of a generated video's quality comes
  from the location image.
  Not tested here; treat it as a reason to get the background right, not as a number.

After the render, check it with [RENDER-CHECK.md](RENDER-CHECK.md).
