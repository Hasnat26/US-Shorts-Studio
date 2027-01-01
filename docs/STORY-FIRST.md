# Story first

Every video is made in this order, so nothing is narrated that is not on screen.

1. **Story.** At most 3 settings per Short; prefer settings that already exist, and plan one setting
   for a Short under 30 seconds unless the story needs a move. For ages 3 to 6 weather such as a storm
   stays gentle, never scary. Write the scene card and the staging notes first:
   [PRE-PRODUCTION.md](PRE-PRODUCTION.md).
   **The first line is the hook:** at most 8 words (about 3 seconds), a question or an exclamation, and
   something the child can see happens or appears in it: an object, a creature, a glide or a pose. The
   planner is told this. `validate` and `shots` print a `NOTE hook:` line when the first line misses
   it; the note is advice for approval A and never stops validate, approve or render.
2. **Shot list.** `"shows"` in the draft, one shot per line id:

       "shows": {"hook": {"setting": "riverbank", "weather": "clear", "time": "day", "objects": ["blue bird"]}}

   `weather`: clear, cloudy, rain, storm. `time`: day, night. `objects`: every object or creature the
   line says is there. `"enter": {"blue bird": "glide-right"}` flies a listed prop in from the upper
   right (1.5 s); its library entry needs a second picture, `"flying"` (and `"flying_width"`).
   `"absent": ["rain"]` marks a word the line only denies ("No rain today").
   `"mentions"` lists every visible thing the line names; each must be said by the line and shown by the
   shot. The planner must write it, a hand-written draft may leave it out. A library background may carry
   `"place": "indoor"` or `"outdoor"`; an outdoor shot cannot hold indoor things such as a bed.
3. **Asset table.** `python scripts/studio.py shots <name>` marks each item:
   - `reuse`: it is in the library.
   - `variant`: graded in code from a clear painting (night, cloudy, rain, storm with lightning).
   - `new`: needs new art.
4. **Approval.** Show the story, shot list and table, and wait. Never reword a line to avoid missing art.
5. **Art.** Paint in the same watercolour storybook style, with an existing background attached as the
   style reference, and keep the ground line where characters stand at the same height. Add each item to
   the library. Name new files with a version (`bg_riverbank-rain_v2.jpeg`) and never paint over one;
   prompts for turnarounds and "same image, but ..." edits are in PRE-PRODUCTION.md.
6. **Render.** It refuses while any item is `new`, or when there is no shot list. Then check the frames
   with [RENDER-CHECK.md](RENDER-CHECK.md), one fix per render.

## Long-form 16:9

A channel profile with `"frame": "16x9"` (see `config/channels/example-kids-long/`) renders 1920x1080.

- A shot may list `"on"`: the 1 to 4 characters drawn during that line. The speaker must be one of them.
- A library background needs `"wide": "<landscape file>"` and a prop needs `"wide": {"cx", "bottom", "width"}`
  in the 1920x1080 frame. Without them the item is `new`.
- Standing characters use `"bottom": 900`. The render refuses when a pose a line shows overlaps a
  neighbour, leaves the frame or misses that ground line.
- Tests: `python -m unittest discover -s test_studio` and `npm run test:layout`.

## Voice direction

A shot may carry `"say"`, which directs how its line is voiced:

    "shows": {"hook": {"setting": "garden", "weather": "clear", "time": "day", "objects": [],
                       "say": {"speed": 1.1, "stress": ["my"]}}}

- `speed` multiplies the speaker's own speed from the cast: 0.8 to 1.2, 1.0 when missing. Below 1 for a
  gentle or calm line, above 1 for an excited one.
- `stress` lists words of the spoken text. Each gets misaki's markup `[word](+2)` for the voice only;
  the text and the captions do not change. It lifts a weak word ("my", "not"). A word that already
  carries stress, such as most nouns and verbs, sounds the same.
- A line without `"say"` is voiced as before. Changing `say` needs a new approval.

## Listener nods

A listener who looks at the speaker (or is painted front) gives one nod near the end of each line of
1.2 s or more (0.6 s long, a 14 px dip and a 2.5 degree lean, feet kept on the ground). A sad or flapping pose does not nod, nor does one turning around then. To keep everyone
still on one line, give its shot `"listen": "still"`. Changing it needs a new approval.

## Wind-up and settle

A pose change gets a tiny dip just before and a soft settle after; a hop settles into its landing. The
feet stay on the ground. There is none while flapping, nodding or turning around. To switch it off for a
line, give its shot `"move": "plain"`. Changing it needs a new approval.

## Scene light

At night and under cloud, rain or storm, characters, props and their shadows take the background's colour:
soft blue at night (weaker than on the painting, so eyes and mouths stay readable), grey under cloud and
rain, darker in a storm. They brighten with the storm's soft flash. Clear day shots are not touched. The
values are in `src/lib/light.ts`.

## Weather sounds

Lines with `rain` or `storm` get a soft rain under them, and each storm starts with one distant rumble.
Both are generated by `scripts/story.py` from seeded noise: no recordings are used, so no third-party
licence applies (the code is under this repository's MIT licence). Kept quiet for ages 3 to 6.

## Sound effects and music

On by default (effects, and music at 0.05). A settings file can turn either part off or change the
music's level:

    "sound": {"effects": false, "music": true, "music_volume": 0.04}

- **Effects** follow what is on screen: a soft pop when a character changes pose, a rising "boing" when
  the new pose has a `lift` (a jump), and a whoosh and a soft landing when a prop glides in.
- **Music** is a quiet 12-second loop (80 beats a minute; C, A minor, F, G; a plucked melody on the
  five-note scale), different for each episode name and the same on every render of it. It fades in
  and out and drops to about a third while anyone speaks. `music_volume` is at most 0.08.

All of it is made in `scripts/sound.py` from sine tones, plucked strings and seeded noise: no
recordings, so no third-party licence applies. Check it with RENDER-CHECK A5: no sound that the story
does not explain, and the voice always clear on a phone speaker.

## The library: `assets/library.json`

Kept beside the art (git-ignored). Files are relative to `assets/`.

    {"backgrounds": [{"name": "riverbank", "file": "backgrounds/riverbank.jpeg", "setting": "riverbank",
                      "place": "outdoor", "weather": "clear", "time": "day", "objects": ["bridge", "flower"]}],
     "props": [{"name": "red-ball", "file": "props/red-ball.png", "objects": ["red ball"],
                "cx": 700, "bottom": 1400, "width": 160, "float": false}]}

A prop is drawn behind the characters, centred on `cx`, standing on `bottom`; `float` makes it bob.
A prop that stands on the ground gets a soft contact shadow on its `bottom` line; a `float` prop gets none,
and so does one with `"shadow": false` (a rainbow or anything else in the sky).
