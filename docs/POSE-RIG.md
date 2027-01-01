# Pose-swap characters

A pose-swap character is a set of painted full-body PNGs, one per pose, plus small patches cut from a
face sheet: six mouth shapes and one pair of closed eyes. While a character speaks, the mouth patch
changes every frame with the voice; every few seconds the closed-eye patch blinks. Each script line
can name a pose, and the character pops into it when the line starts. The images are drawn as they
are, with no blur or watercolour filter on top, so the art stays crisp.

Real, public art to learn from: the [Pip's Sunny Forest characters](../characters/) (CC BY 4.0). Pip's
pose sheets, cut PNGs and finished `rig.json` are in `characters/pip/`, and a cast entry can point
straight at `characters/pip/cut/rig.json`.

Your own art can stay private: `assets/`, `src/private/` and `public/*` are git-ignored and the
pre-commit guard blocks `assets/characters/`.

## What to draw

| Sheet | What is on it | Cut into |
|---|---|---|
| Pose sheet(s) | the character full body, one figure per pose, on plain light paper | `standing.png`, `waving.png`, ... |
| Face sheet | the head only, same size, one per mouth shape: rest, ah, ee, oh, oo, m | `head-rest.png` ... `head-m.png` |
| Blink head | the head with both eyes closed (any size) | `head-blink.png` |

Poses should keep a closed or quiet mouth: the mouth patches only cover it while the character talks.

## Steps

Install the image tools once into the voice venv:

```powershell
.\.venv-voice\Scripts\python.exe -m pip install -r requirements-art.txt
```

1. Cut each sheet. Figures are found automatically in reading order (top row first, left to right).
   Give one name per figure; `-` skips one. `--check` writes a sheet that shows every cut on light,
   dark and checkerboard backgrounds.

   ```powershell
   $py = ".\.venv-voice\Scripts\python.exe"
   $art = "assets\characters\poses\hero"
   & $py scripts\sheet_cut.py $art\pose-sheet.jpg $art\cut --names standing,waving,jumping,surprised,sad,- --check
   & $py scripts\sheet_cut.py $art\face-sheet.jpg $art\cut --names head-rest,head-ah,head-ee,head-oh,head-oo,head-m --check
   & $py scripts\sheet_cut.py $art\blink.jpg $art\cut --names head-blink --match-height $art\cut\head-rest.png
   ```

   If a sheet is split wrongly, try `--grid ROWSxCOLS`. If light fur is eaten at the edges, lower
   `--tol` (default 8) or raise `--seal` (default 3).

2. Build the rig. This cuts the mouth and eye patches, finds the face in every pose and writes
   `rig.json` and `calibration.png`. The first pose is the default unless you pass `--default`.

   ```powershell
   & $py scripts\face_rig.py build $art\cut --poses standing,waving,jumping,surprised,sad --lift jumping=0.07 --shake surprised
   ```

3. Check `calibration.png`. Each pose is shown three ways: as drawn, talking with eyes closed, and with
   red boxes where the patches go. If a patch sits off the face, edit that pose in `rig.json`:
   `face` is `[x, y, scale]` (move x/y in pose pixels, scale makes the patches bigger), `rot` tilts
   them, `mouth_offset` / `eyes_offset` move one patch only. Add `"manual": true` so the next build
   keeps your numbers, then redraw the sheet:

   ```powershell
   & $py scripts\face_rig.py preview $art\cut
   ```

4. Point the cast at the rig, which must be a `rig.json` under `characters/`, `assets/` or `src/private/`
   (see `config/studio.pose-rig.example.json`):

   ```json
   "hero": {"voice": "af_sky", "speed": 1.1, "pitch": 2, "cx": 540, "bottom": 1560, "width": 520,
            "rig": {"pose_rig": "assets/characters/poses/hero/cut/rig.json"}}
   ```

   `width` is the on-screen width of the default pose. Other poses are scaled so the body stays the
   same height (each pose's `"body": [top, bottom]` in `rig.json`; correct it where wings or legs stick out)
   and lined up on the face. `bottom` is where the soles go: the lowest solid pixel of each PNG is put on
   that line, so empty rows under the feet do not matter (a perched character keeps the PNG's edge on its branch). `studio.py render` copies the PNGs into `public/cast/<id>/`.

## Poses in a script

A script line may have a sixth item, the pose:

```json
["hook", "hero", "Look at this apple!", "Look at this *apple*!", 0.4, "pointing"]
```

Without one, the speaker goes back to the default pose. `validate` and `import` reject a pose the rig
does not have, and `plan` tells the model which poses exist. To try a rig on an existing episode:

```powershell
& $py scripts\studio.py --config studio.hero.local.json recast old-episode hero-test hero --cycle-poses
```

A seventh item names the background the line switches to (see [Backgrounds per line](BACKGROUNDS.md));
use `null` as the sixth item when such a line keeps the default pose.

`--config` reads another settings file (any `studio.*.local.json` is git-ignored), so the demo cast in
`studio.local.json` stays as it is.

## Holding poses

A rig cannot put a prop in a paw, so a held object is painted into its own pose (`holding-red-ball`, Pip's left paw). Give that pose `"holds": "red ball"` in `rig.json`, using a prop's object name from `assets/library.json`; `build` keeps it. While the pose is on screen, the separate prop for that object is not drawn, and the asset table shows it as `held in paw`. When the character goes back to another pose (an `idle_default` character does so in the pause after its line), the prop is drawn again.

To keep a character holding while others speak, give the line's shot `"rest": {"pip": "holding-red-ball"}`: the pose it shows on that line and the pause after it when it is not speaking (on the first line, also before it starts). For a hand-over, give the first shot without the paw `"from": {"red ball by mimi": [cx, bottom]}`: the prop travels from there to its place in 1.2 s, in front of the characters. A catcher whose rest pose holds that prop takes the pose only when the prop arrives; until then the pose named by its `"catch"` in `rig.json` (a raised wing) is shown.

## Cutout parts (test)

A pose may list `"parts"`: extra PNG layers drawn over its body, such as one arm. Each has `file`,
`at` (top-left in pose pixels), `pivot` (turning point in part pixels), `swing` (smallest and largest
angle, -45 to 45, outward positive) and `"when": "speaking"`. While the character speaks a line with
that pose, the part swings from 0 to the top of its swing and back about every 2 seconds, and rests at
0 otherwise. Mouth and eye patches stay on top. Pip's `standing-arm` is the one trial pose
(`standing-noarm.png` plus `arm-right.png`).

## Sad mouths and a perch

A pose with another mood can talk with its own mouths. Draw a second face sheet of the same head
(`head-sad-rest.png` ... `head-sad-m.png`) and name the poses that use it:

```powershell
& $py scripts\face_rig.py build $art\cut --poses standing,waving,sad --mood sad=sad
```

If a mouth patch comes out too big or in the wrong place, set its box in `rig.json` (`mouth`, or
`mouths.sad`), add `"manual": true` to it and run `build` again.

If a pose has eyes much wider than the face sheet's (surprised), a rim can show round the closed-eye
patch: put `"blink": false` on that pose and it keeps its eyes open.

A character that sits on something can have it as a still picture behind it. Add to `rig.json`, in
the default pose's pixels (`build` keeps it): `"perch": {"file": "branch.png", "cx": 260, "cy": 610, "w": 700, "h": 120}`.
A perched character does not bob.

## Flapping wings (or any loop)

A pose can loop through two or more frames for as long as the character holds it, speaking or not.
Paint the frames as extra figures (for a bird: wings up and wings down, same body, head and size,
mouth closed), cut them like poses, and name them in `--flap`:

```powershell
& $py scripts\sheet_cut.py $art\flap-sheet.jpeg $art\cut --names flap-up,flap-down --check
& $py scripts\face_rig.py build $art\cut --poses flying,waving --flap flying=flap-up,flap-down
```

`rig.json` then has `"flap": ["flap-up", "flap-down"]` on `flying`; the frames are stored as poses
too, but a script cannot pick them. While the character is not speaking and holds that pose, the
renderer shows the frames in turn, 6 a second by default (three wing beats). On the character's own
lines it shows the still pose with the talking mouth, so the beak or mouth stays straight. Set `"flap_fps"` on the pose in `rig.json`, or on the character in the settings
file, to change it.

The head stays pinned. `build` takes the flapping pose's own painted head (for example
`flying.png`) and finds it in every frame, then stores that frame's face place, size and tilt; the renderer lines each frame up on it and
turns a tilted frame back. The build prints how far each head moved, and `calibration.png` ends with
a row that lays the pose and its frames over each other as the renderer will: one sharp head means it is pinned.
If a head is still off, edit that frame's `face` / `rot` in `rig.json`, add `"manual": true`, and
run `preview`.

Only the pose that has `flap` loops; other poses stay still. For a character that should fly
whenever it is not acting, set `"idle_default": true` on it in the settings file: between its own
lines (while others speak, and before and after) it shows its default pose, which flaps if that
pose has `flap`. On its own lines it takes the pose the script gives it.

```json
"mimi": {"voice": "af_nova", "cx": 470, "bottom": 1320, "width": 250, "idle_default": true, "flap_fps": 6,
         "rig": {"pose_rig": "assets/characters/poses/mimi/cut/rig.json"}}
```

## Facing each other

Each pose in `rig.json` may say `"faces": "left"` or `"faces": "right"`: the way its painted body and face
look. Leave it out for a front pose; `build` keeps it. A listener turns to whoever is speaking, and a
speaker turns to who spoke just before it (else the nearest on screen). The direction holds through pauses
until a speaker stands on the other side. A pose painted the other way is mirrored about the middle of its
paint, so the body stays where it is (a perched one about its feet); the shadow follows the feet. Front
poses are never mirrored. Do not mark a character whose art would look wrong mirrored (text, a one-sided
marking).

## How the face moves

- **Mouth:** Kokoro gives the start and end of every word and its sounds; each word's sounds are spread
  over its own time, so an m, b or p closes the mouth when it is heard and ah, ee, oh, oo follow the
  vowels (`face_rig.visemes_from_phones`). Quiet frames and gaps between words rest. Each shape holds at
  least two frames. A voice with no timing falls back to loudness plus the letters of the line. Between
  lines the pose's own painted mouth shows.
- **Blink:** the closed-eye patch at uneven, seeded gaps of 2 to 5 seconds, sometimes twice quickly, never in step with another character (`src/lib/blink.ts`).
- **Pose change:** a short stretch (pop) at the feet; a pose with `"shake": true` also shakes the camera.
- **Camera:** each line eases to a new framing on the speaker (wide, close, medium in turn).
- **Idle:** a flying character bobs; a standing one breathes from its feet.
- **Lift:** a pose with `"lift"` (a jump) hops up once when it begins, then lands.
- **Shadow:** a soft contact shadow on the ground line, lighter and smaller under a flyer. A perched
  character has none.

**Known limit:** the talking mouths come from one face sheet, usually a happy one, so a sad or worried
pose shows that happy mouth while it speaks unless the mood has its own face sheet (see
[Sad mouths and a perch](#sad-mouths-and-a-perch)).

Patch placement, used by both `face_rig.py` and `src/lib/poseRig.ts`:
`centre = face_xy + R(rot) * (patch_centre - ref) * scale + offset`, `size = patch_size * scale`.
