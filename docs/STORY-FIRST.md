# Story first

Every video is made in this order, so nothing is narrated that is not on screen.

1. **Story.** At most 3 settings per Short; prefer settings that already exist. For ages 3 to 6 weather
   such as a storm stays gentle, never scary.
2. **Shot list.** `"shows"` in the draft, one shot per line id:

       "shows": {"hook": {"setting": "riverbank", "weather": "clear", "time": "day", "objects": ["blue bird"]}}

   `weather`: clear, cloudy, rain, storm. `time`: day, night. `objects`: every object or creature the
   line says is there. `"absent": ["rain"]` marks a word the line only denies ("No rain today").
3. **Asset table.** `python scripts/studio.py shots <name>` marks each item:
   - `reuse`: it is in the library.
   - `variant`: graded in code from a clear painting (night, cloudy, rain, storm with lightning).
   - `new`: needs new art.
4. **Approval.** Show the story, shot list and table, and wait. Never reword a line to avoid missing art.
5. **Art.** Paint in the same watercolour storybook style, with an existing background attached as the
   style reference, and keep the ground line where characters stand at the same height. Add each item to
   the library.
6. **Render.** It refuses while any item is `new`, or when there is no shot list.

## The library: `assets/library.json`

Kept beside the art (git-ignored). Files are relative to `assets/`.

    {"backgrounds": [{"name": "riverbank", "file": "backgrounds/riverbank.jpeg", "setting": "riverbank",
                      "weather": "clear", "time": "day", "objects": ["bridge", "flower"]}],
     "props": [{"name": "red-ball", "file": "props/red-ball.png", "objects": ["red ball"],
                "cx": 700, "bottom": 1400, "width": 160, "float": false}]}

A prop is drawn behind the characters, centred on `cx`, standing on `bottom`; `float` makes it bob.
