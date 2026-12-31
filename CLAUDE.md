# Project rules

- Gemini in the user's Chrome: use the account named in CLAUDE.local.md (private, not in the repo). Check the account picker at the top right before generating.

## Story first (every video, see docs/STORY-FIRST.md)

1. Write the story: at most 3 settings, prefer existing ones; weather stays gentle for ages 3-6.
   Scene card and staging notes first (docs/PRE-PRODUCTION.md).
2. Shot list ("shows") for every line: setting, weather, time, every object or creature named.
3. Asset table (`studio.py shots <name>`): reuse, variant (graded in code) or new.
4. Stop for the user's approval of story, shot list and table. Never rewrite a line to avoid missing art.
5. Make new art in the user's Chrome, ChatGPT first. Attach an existing background as the style reference and keep the ground line at the same height. Add it to assets/library.json.
6. Render only then, and check it against docs/RENDER-CHECK.md (one change per re-render).
7. A new fault from the owner's review goes into src/private/LESSONS-LEARNED.md first, then becomes a Q line in docs/RENDER-CHECK.md, in the same session.
