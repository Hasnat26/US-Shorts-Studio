# Backgrounds per line

A video can move between places: each script line may name the background it switches to. Lines
without one stay where the line before was, and the first line starts on the settings file's
`background`. When the place changes, the picture cuts to the new painting (a crossfade showed both at once),
as the line starts. Every painting also drifts slowly (a breathing zoom and a small sideways
sway), so a still image feels alive while the characters stay where they are. No blur or
watercolour filter is added: the paintings and characters are shown as they are.

## The library

Put one image per place in `assets/backgrounds/` (git-ignored, like all private art):

```
assets/backgrounds/forest-clearing.png
assets/backgrounds/pips-house.png
assets/backgrounds/riverbank.png
assets/backgrounds/owl-tree.png
assets/backgrounds/garden.png
```

- The file name is the background's name: lowercase letters, digits and hyphens, up to 48.
- `.png`, `.jpg`, `.jpeg` or `.webp`.
- 1080 x 1920 (portrait 9:16, the Shorts size). Other sizes are cropped to fill the frame, so keep
  the same proportions.
- Keep the lower third simple and open. Characters stand there at their `cx` / `bottom` from the
  settings file, which do not change between places, so every background needs open ground there.
- Leave a margin of a few percent at the edges free of anything important: the slow drift zooms in
  by 5 to 11 percent.

By default every image in the folder is available. To choose and order them, list the names in the
settings file instead:

```json
"background": "forest-clearing",
"backgrounds": ["forest-clearing", "pips-house", "riverbank", "owl-tree", "garden"]
```

`background` may be a library name (as above) or a path inside `public/`, such as the demo's
`demo/bg.png`.

## In a script

A line may carry a seventh item, the background. The sixth item is the pose; use `null` there when
the line changes the place but not the pose (and always for characters without a pose rig):

```json
["hook", "pip", "Good morning, friends!", "Good *morning*!", 0.5, "waving", "pips-house"],
["walk", "mimi", "Let's go to the garden!", "To the *garden*!", 0.5, null, "garden"],
["look", "tito", "So many flowers!", "So many *flowers*!", 0.5]
```

Five- and six-item lines stay valid. `validate` and `import` reject a background name that is not in
the library, and `plan` tells the model which places exist and asks it to choose one per scene.
`studio.py render` stops before voicing if a named background has no image file.

In the studio page, each line has a place menu: **same place** keeps the line before's background;
on the first line it reads **start place** and means the settings file's `background`.

## Render

`studio.py render` copies the backgrounds the episode uses into `public/bg/` (git-ignored) and gives
every line of the timeline its background (`bg`). `src/components/Backdrop.tsx` draws the cut
and the drift; `Story` accepts `backgroundMotion: false` in its props to keep the paintings still.

## Making the paintings

Make each place from the same written prompt, changing only the place, so the set looks like one
world. Check every image before using it: no text or letters, no characters, the horizon and ground
in the same place as the others, and the lower third open.
